"""
Portfolio (cross-sectional) backtest engine.

Unlike BacktestEngine (one symbol at a time, all-in/flat), this engine sees the
whole basket simultaneously, asks a CrossSectionalStrategy for target weights on
a rebalance cadence, and simulates rotating capital across multiple holdings.

This is what makes *true* sector rotation / cross-sectional factor strategies
possible. Decisions use data through bar i; fills happen at bar i+1's open with
slippage. total_return / sharpe / max_drawdown are computed exactly from the
daily mark-to-market equity curve; `trades` records completed round trips
(emitted on full exits).
"""
import math
from decimal import Decimal
from typing import Any

import numpy as np
import pandas as pd
from app.services.backtest_metrics import settle_curve, trade_return_pct

from app.core.models import OrderSide
from app.services.backtester import _utc_naive
from app.services.costs import CostLedger, CostModel
from app.strategies.cross_sectional import get_xs_strategy



class PortfolioBacktestEngine:
    def __init__(
        self,
        strategy_type: str,
        params: dict[str, Any],
        initial_capital: Decimal,
        commission_per_trade: float = 0.0,
        slippage_bps: float = 2.0,
        commission_pct: float = 0.0,
    ):
        self.strategy = get_xs_strategy(strategy_type, params)
        self.params = {**self.strategy.default_params, **(params or {})}
        self.initial_capital = float(initial_capital)
        self.costs = CostModel(slippage_bps=slippage_bps, commission_per_trade=commission_per_trade,
                               commission_pct=commission_pct)
        self.slippage = self.costs.slippage
        self.rebalance_days = max(1, int(self.params.get("rebalance_days", 21)))
        self.required_bars = self.strategy.required_bars

    def run(self, data: dict[str, pd.DataFrame], eval_start=None) -> dict[str, Any]:
        """
        data: {symbol: OHLCV DataFrame}, possibly with warm-up bars before `eval_start`
        (the strategy's ranking uses them; trading and metrics start at `eval_start`, and
        the rebalance cadence is counted from there).
        """
        symbols = list(data.keys())
        # Align every symbol onto a common trading calendar (intersection).
        close_cols, open_cols = {}, {}
        for s, df in data.items():
            d = df.copy()
            d["time"] = pd.to_datetime(d["time"])
            d = d.sort_values("time").drop_duplicates("time").set_index("time")
            close_cols[s], open_cols[s] = d["close"], d["open"]
        closes = pd.DataFrame(close_cols).dropna(how="any")
        opens = pd.DataFrame(open_cols).reindex(closes.index)
        times = list(closes.index)
        n = len(times)
        if n < self.required_bars + 2:
            raise ValueError(f"Not enough aligned data: {n} common bars")

        ledger = CostLedger(self.costs)
        cash = self.initial_capital
        pos = {s: 0.0 for s in symbols}
        entry_px = {s: 0.0 for s in symbols}
        entry_t = {s: None for s in symbols}
        entry_fees = dict.fromkeys(symbols, 0.0)
        trades: list[dict[str, Any]] = []
        equity_curve: list[dict[str, Any]] = []
        target: dict[str, float] = {}

        long_short = getattr(self.strategy, "long_short", False)

        def close_trade(symbol, qty, exit_price, exit_time, exit_fee, reason):
            entry_price = entry_px[symbol]
            allocated = entry_fees[symbol] * abs(qty / pos[symbol])
            entry_fees[symbol] -= allocated
            pnl = (exit_price - entry_price) * qty - allocated - exit_fee
            entry_time = entry_t[symbol]
            trades.append({
                "symbol": symbol, "side": OrderSide.BUY.value if qty > 0 else OrderSide.SELL.value,
                "entry_time": entry_time.to_pydatetime() if hasattr(entry_time, "to_pydatetime") else entry_time,
                "exit_time": exit_time.to_pydatetime() if hasattr(exit_time, "to_pydatetime") else exit_time,
                "entry_price": Decimal(str(round(entry_price, 4))),
                "exit_price": Decimal(str(round(exit_price, 4))),
                "qty": Decimal(str(round(abs(qty), 8))),
                "pnl": Decimal(str(round(pnl, 2))),
                "pnl_pct": trade_return_pct(pnl, entry_price * abs(qty)),
                "reason": reason,
            })

        def rebalance(symbol, desired, reference, stamp, reason):
            nonlocal cash
            old = pos[symbol]
            delta = desired - old
            if not delta:
                return
            fill = reference * (1 + self.slippage if delta > 0 else 1 - self.slippage)
            ledger.note_slippage(delta, reference)
            fee = ledger.pay_fee(abs(delta) * fill)
            cash -= delta * fill + fee
            if old * delta < 0:
                closed = math.copysign(min(abs(delta), abs(old)), old)
                exit_fee = fee * abs(closed / delta)
                close_trade(symbol, closed, fill, stamp, exit_fee,
                            'rebalance_trim' if abs(closed) < abs(old) else reason)
                fee -= exit_fee
                delta += closed
                old -= closed
            if delta:
                entry_px[symbol] = (entry_px[symbol] * abs(old) + fill * abs(delta)) / abs(desired)
                if not old:
                    entry_t[symbol] = stamp
                entry_fees[symbol] += fee
            pos[symbol] = desired

        first = self.required_bars
        if eval_start is not None:
            naive = closes.index.tz_convert("UTC").tz_localize(None) if closes.index.tz is not None else closes.index
            idx = int(np.searchsorted(naive.values, _utc_naive(eval_start).to_datetime64()))
            # the decision on bar idx-1 executes at the open of bar idx (the first eval bar)
            first = max(first, idx - 1)
            if first >= n - 1:
                raise ValueError("No bars inside the evaluation window")

        for i in range(first, n - 1):
            t, nt = times[i], times[i + 1]

            # Rebalance decision on cadence, using data through bar i.
            if (i - first) % self.rebalance_days == 0:
                sub = {s: pd.DataFrame({"close": closes[s].iloc[: i + 1].to_numpy()}) for s in symbols}
                try:
                    target = self.strategy.target_weights(sub)
                except Exception as exc:
                    raise ValueError(f'Portfolio ranking failed at {t}: {exc}') from exc

                equity = cash + sum(pos[s] * float(closes[s].iloc[i]) for s in symbols)

                if not long_short:
                    # ── Long-only: sell/trim first, then buy ──────────────
                    for s in symbols:
                        px = float(opens[s].iloc[i + 1])
                        if not np.isfinite(px) or px <= 0:
                            continue
                        w = target.get(s, 0.0)
                        desired = math.floor((w * equity) / (px * (1 + self.slippage))) if w > 0 else 0
                        if desired < pos[s]:
                            rebalance(s, desired, px, nt, f"rotated out (w={w:.2f})")
                    for s in symbols:
                        w = target.get(s, 0.0)
                        if w <= 0:
                            continue
                        px = float(opens[s].iloc[i + 1])
                        if not np.isfinite(px) or px <= 0:
                            continue
                        fill = px * (1 + self.slippage)
                        desired = math.floor((w * equity) / fill)
                        add = desired - pos[s]
                        if add <= 0:
                            continue
                        if add * fill + self.costs.fee(add * fill) > cash:
                            add = self.costs.max_qty(cash, fill)
                        if add <= 0:
                            continue
                        rebalance(s, pos[s] + add, px, nt, 'rebalance')
                else:
                    # ── Long/short: signed target positions ───────────────
                    for s in symbols:
                        px = float(opens[s].iloc[i + 1])
                        if not np.isfinite(px) or px <= 0:
                            continue
                        w = target.get(s, 0.0)
                        if w > 0:
                            fill = px * (1 + self.slippage)
                            desired = math.floor((w * equity) / fill)
                        elif w < 0:
                            fill = px * (1 - self.slippage)
                            desired = -math.floor((abs(w) * equity) / fill)
                        else:
                            desired = 0
                        rebalance(s, desired, px, nt, 'rotated/flipped')

            # Daily mark-to-market at bar i+1 close (signed-safe).
            eq = cash + sum(pos[s] * float(closes[s].iloc[i + 1]) for s in symbols)
            equity_curve.append({"t": nt.isoformat(), "equity": round(eq, 2)})

        # Liquidate at the final bar (handles longs and shorts).
        last_t = times[-1]
        for s in symbols:
            if pos[s] != 0:
                ref = float(closes[s].iloc[-1])
                rebalance(s, 0, ref, last_t, 'backtest_end_liquidation')

        return self._metrics(cash, equity_curve, trades, ledger)

    def _metrics(self, final_cash, equity_curve, trades, ledger) -> dict[str, Any]:
        final_equity = final_cash
        total_return_pct = (final_equity / self.initial_capital - 1.0) * 100
        sharpe, max_dd_pct = settle_curve(equity_curve, self.initial_capital, final_equity)
        winners = [t for t in trades if t["pnl"] and t["pnl"] > 0]
        win_rate_pct = (len(winners) / len(trades) * 100) if trades else 0.0
        return {
            "final_equity": Decimal(str(round(final_equity, 2))),
            "total_return_pct": Decimal(str(round(total_return_pct, 4))),
            "sharpe_ratio": Decimal(str(round(sharpe, 4))),
            "max_drawdown_pct": Decimal(str(round(max_dd_pct, 4))),
            "win_rate_pct": Decimal(str(round(win_rate_pct, 4))),
            "total_trades": len(trades),
            "trades": trades,
            "equity_curve": equity_curve,
            "total_costs": Decimal(str(round(ledger.total, 2))),
        }
