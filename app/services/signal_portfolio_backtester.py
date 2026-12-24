"""
Shared-capital signal portfolio backtester.

The default per-symbol engine backtests each ticker in an isolated 1/N capital
sleeve (all-in / flat per ticker), so idle cash in one sleeve can't fund a
signal in another and the book can't hold a flexible number of positions.

This engine runs a regular per-symbol strategy over a basket on a SHARED cash
pool: each ticker's BUY/SELL signal acts on the common pool, so buying one name
never requires selling another — a BUY just draws from available cash, a SELL
frees cash back for the next signal. Capital is reused to keep more of it
working (maximize utilization), holding up to `max_positions` names at once.

Sizing: each new position targets equity / max_positions dollars — or
`position_size_pct` percent of equity when that param is set (what the live
scheduler does) — capped at 95% of available cash, like the single-symbol
engine. Round trips are real (P/L = (exit-entry) x qty) and reconcile.

Same rules as the single-symbol engine (`services/backtester.py`): the opt-in
exits `stop_loss_pct`, `take_profit_pct`, `trailing_stop_pct` and `max_hold_days`
(per position, via the shared `ExitRules`), signals executed at the next open,
slippage and commission on every fill, and indicator warm-up before `eval_start`.
A one-symbol run through either engine gives the same result.
"""
import math
from decimal import Decimal
from typing import Any

import numpy as np
import pandas as pd

from app.core.logging import get_logger
from app.core.models import OrderSide
from app.services.backtester import ExitRules, _utc_naive
from app.services.costs import CostLedger, CostModel
from app.strategies.base import Signal, SignalType
from app.strategies.registry import get_strategy

logger = get_logger(__name__)


class SignalPortfolioEngine:
    def __init__(self, strategy_type, params, initial_capital, commission_per_trade=0.0, slippage_bps=2.0,
                 commission_pct=0.0):
        self.strategy = get_strategy(strategy_type, params)
        self.params = params or {}
        self.initial_capital = float(initial_capital)
        self.costs = CostModel(slippage_bps=slippage_bps, commission_per_trade=commission_per_trade,
                               commission_pct=commission_pct)
        self.slippage = self.costs.slippage
        self.required_bars = self.strategy.required_bars
        self.exits = ExitRules(self.strategy.params)   # includes the strategy's default_params

    def run(self, data: dict[str, pd.DataFrame], eval_start=None) -> dict[str, Any]:
        """
        data: {symbol: OHLCV DataFrame}, possibly with warm-up bars before `eval_start`
        (signals use them; trading and metrics start at `eval_start`).
        """
        symbols = list(data.keys())
        # Align all symbols to a common trading calendar (intersection of dates).
        per = {}
        for s, df in data.items():
            d = df.copy()
            d["time"] = pd.to_datetime(d["time"])
            per[s] = d.sort_values("time").drop_duplicates("time").set_index("time")
        common = None
        for s in symbols:
            idx = per[s].index
            common = idx if common is None else common.intersection(idx)
        common = common.sort_values()
        if common is None or len(common) < self.required_bars + 2:
            raise ValueError("Not enough aligned data across symbols")

        closes = pd.DataFrame({s: per[s]["close"].reindex(common) for s in symbols})
        opens = pd.DataFrame({s: per[s]["open"].reindex(common) for s in symbols})
        highs = pd.DataFrame({s: per[s]["high"].reindex(common) for s in symbols})
        lows = pd.DataFrame({s: per[s]["low"].reindex(common) for s in symbols})
        # Full OHLCV windows per symbol (for indicator calc inside generate_signal).
        aligned = {s: per[s].reindex(common).reset_index() for s in symbols}
        for s in symbols:
            aligned[s].rename(columns={"index": "time"}, inplace=True)
            if "time" not in aligned[s].columns:
                aligned[s].insert(0, "time", common)

        times = list(common)
        n = len(times)
        max_pos = max(1, int(self.params.get("max_positions", len(symbols))))
        size_pct = float(self.params.get("position_size_pct") or 0)   # 0 -> equity / max_positions

        first = self.required_bars
        if eval_start is not None:
            naive = common.tz_convert("UTC").tz_localize(None) if common.tz is not None else common
            idx = int(np.searchsorted(naive.values, _utc_naive(eval_start).to_datetime64()))
            # the signal on bar idx-1 executes at the open of bar idx (the first eval bar)
            first = max(first, idx - 1)
            if first >= n - 1:
                raise ValueError("No bars inside the evaluation window")

        cash = self.initial_capital
        pos = {s: 0.0 for s in symbols}
        entry_px = {s: 0.0 for s in symbols}
        entry_t = {s: None for s in symbols}
        entry_fee = {s: 0.0 for s in symbols}
        peak = {s: 0.0 for s in symbols}          # highest price since entry (trailing stop)
        ledger = CostLedger(self.costs)
        trades, equity_curve = [], []

        def close_trade(s, exit_price, exit_time, reason, exit_fee):
            qty = pos[s]
            pnl = (exit_price - entry_px[s]) * qty - entry_fee[s] - exit_fee
            trades.append({
                "symbol": s, "side": OrderSide.BUY.value,
                "entry_time": entry_t[s].to_pydatetime() if hasattr(entry_t[s], "to_pydatetime") else entry_t[s],
                "exit_time": exit_time.to_pydatetime() if hasattr(exit_time, "to_pydatetime") else exit_time,
                "entry_price": Decimal(str(round(entry_px[s], 4))),
                "exit_price": Decimal(str(round(exit_price, 4))),
                "qty": Decimal(str(round(qty, 8))),
                "pnl": Decimal(str(round(pnl, 2))),
                "pnl_pct": Decimal(str(round((exit_price / entry_px[s] - 1.0) * 100, 4))) if entry_px[s] else Decimal("0"),
                "reason": reason,
            })

        def sell(s, base_px, when, reason):
            """Close the whole position in `s` at `base_px` less slippage, paying commission."""
            nonlocal cash
            sell_px = base_px * (1 - self.slippage)
            ledger.note_slippage(pos[s], base_px)
            fee = ledger.pay_fee(pos[s] * sell_px)
            cash += pos[s] * sell_px - fee
            close_trade(s, sell_px, when, reason, fee)
            pos[s] = 0.0; entry_px[s] = 0.0; entry_t[s] = None; entry_fee[s] = 0.0; peak[s] = 0.0

        for i in range(first, n - 1):
            nt = times[i + 1]

            # 1) Exits that trigger AT THE OPEN: a gap through the stop / target, or max-hold.
            if self.exits.active:
                for s in symbols:
                    if pos[s] <= 0:
                        continue
                    hit = self.exits.gap_exit(float(opens[s].iloc[i + 1]), entry_px[s], peak[s], entry_t[s], nt)
                    if hit:
                        sell(s, hit[0], nt, hit[1])

            # 2) SELL/CLOSE signals first -> frees cash for new buys.
            for s in symbols:
                if pos[s] <= 0:
                    continue
                try:
                    sig = self.strategy.generate_signal(s, aligned[s].iloc[: i + 1])
                except Exception as e:
                    logger.error("sigport_error", symbol=s, error=str(e)); sig = None
                if sig is not None and sig.signal in (SignalType.SELL, SignalType.CLOSE):
                    px = float(opens[s].iloc[i + 1])
                    if np.isfinite(px) and px > 0:
                        sell(s, px, nt, sig.reason)

            # 3) BUY signals -> draw from the shared cash pool (no forced selling).
            held = sum(1 for s in symbols if pos[s] > 0)
            for s in symbols:
                if pos[s] > 0 or held >= max_pos or cash <= 1:
                    continue
                try:
                    sig = self.strategy.generate_signal(s, aligned[s].iloc[: i + 1])
                except Exception:
                    sig = None
                if sig is not None and sig.signal == SignalType.BUY:
                    px = float(opens[s].iloc[i + 1])
                    if not (np.isfinite(px) and px > 0):
                        continue
                    equity = cash + sum(pos[k] * float(closes[k].iloc[i]) for k in symbols)
                    target = equity * size_pct / 100.0 if size_pct else equity / max_pos
                    budget = min(target, cash * 0.95)
                    fill = px * (1 + self.slippage)
                    qty = self.costs.max_qty(budget, fill)
                    if qty > 0:
                        ledger.note_slippage(qty, px)
                        entry_fee[s] = ledger.pay_fee(qty * fill)
                        cash -= qty * fill + entry_fee[s]
                        pos[s] = qty; entry_px[s] = fill; entry_t[s] = nt; peak[s] = fill
                        held += 1

            # 4) Intrabar stop / target on positions held during this bar (including ones just
            #    opened). The stop wins if both could fire.
            if self.exits.active:
                for s in symbols:
                    if pos[s] <= 0:
                        continue
                    hit = self.exits.intrabar_exit(float(lows[s].iloc[i + 1]), float(highs[s].iloc[i + 1]),
                                                   entry_px[s], peak[s])
                    if hit:
                        sell(s, hit[0], nt, hit[1])
                    else:
                        peak[s] = max(peak[s], float(highs[s].iloc[i + 1]))

            eq = cash + sum(pos[s] * float(closes[s].iloc[i + 1]) for s in symbols)
            equity_curve.append({"t": nt.isoformat(), "equity": round(eq, 2)})

        # Liquidate remaining at the final bar (pays slippage + commission).
        last_t = times[-1]
        for s in symbols:
            if pos[s] > 0:
                sell(s, float(closes[s].iloc[-1]), last_t, "backtest_end_liquidation")

        total_return_pct = (cash / self.initial_capital - 1.0) * 100
        sharpe = max_dd = 0.0
        if equity_curve:
            eqs = np.array([e["equity"] for e in equity_curve], float)
            rets = np.diff(eqs) / eqs[:-1]; rets = rets[np.isfinite(rets)]
            if len(rets) > 1 and rets.std() > 0:
                sharpe = (rets.mean() / rets.std()) * math.sqrt(252)
            peak = np.maximum.accumulate(eqs)
            max_dd = abs(((eqs - peak) / peak).min()) * 100 if len(eqs) else 0.0
        winners = [t for t in trades if t["pnl"] and t["pnl"] > 0]
        return {
            "final_equity": Decimal(str(round(cash, 2))),
            "total_return_pct": Decimal(str(round(total_return_pct, 4))),
            "sharpe_ratio": Decimal(str(round(sharpe, 4))),
            "max_drawdown_pct": Decimal(str(round(max_dd, 4))),
            "win_rate_pct": Decimal(str(round((len(winners) / len(trades) * 100) if trades else 0.0, 4))),
            "total_trades": len(trades),
            "trades": trades,
            "equity_curve": equity_curve,
            "total_costs": Decimal(str(round(ledger.total, 2))),
        }
