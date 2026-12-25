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

from app.core.logging import get_logger
from app.core.models import OrderSide
from app.services.backtester import _utc_naive
from app.services.costs import CostLedger, CostModel
from app.strategies.cross_sectional import get_xs_strategy

logger = get_logger(__name__)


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
        trades: list[dict[str, Any]] = []
        equity_curve: list[dict[str, Any]] = []
        target: dict[str, float] = {}

        long_short = getattr(self.strategy, "long_short", False)

        def _close_trade(s, qty, entry_price, entry_time, exit_price, exit_time, reason):
            # qty is SIGNED (long > 0, short < 0); pnl works for both sides.
            # Round-trip commission on the entry and exit notionals (slippage is already in the fills).
            pnl = (exit_price - entry_price) * qty - self.costs.fee(entry_price * abs(qty)) - self.costs.fee(exit_price * abs(qty))
            pnl_pct = ((exit_price / entry_price - 1.0) * 100 * (1 if qty >= 0 else -1)) if entry_price else 0.0
            trades.append({
                "symbol": s, "side": OrderSide.BUY.value if qty > 0 else OrderSide.SELL.value,
                "entry_time": entry_time.to_pydatetime() if hasattr(entry_time, "to_pydatetime") else entry_time,
                "exit_time": exit_time.to_pydatetime() if hasattr(exit_time, "to_pydatetime") else exit_time,
                "entry_price": Decimal(str(round(entry_price, 4))),
                "exit_price": Decimal(str(round(exit_price, 4))),
                "qty": Decimal(str(round(abs(qty), 8))),
                "pnl": Decimal(str(round(pnl, 2))),
                "pnl_pct": Decimal(str(round(pnl_pct, 4))),
                "reason": reason,
            })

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
                except Exception as e:
                    logger.error("xs_rebalance_error", error=str(e), bar=i)
                    target = {}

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
                            sell_qty = pos[s] - desired
                            ledger.note_slippage(sell_qty, px)
                            cash += sell_qty * px * (1 - self.slippage) - ledger.pay_fee(sell_qty * px * (1 - self.slippage))
                            if desired == 0 and pos[s] > 0:
                                _close_trade(s, pos[s], entry_px[s], entry_t[s], px * (1 - self.slippage), nt, f"rotated out (w={w:.2f})")
                                entry_px[s], entry_t[s] = 0.0, None
                            pos[s] = desired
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
                        ledger.note_slippage(add, px)
                        cost = add * fill + ledger.pay_fee(add * fill)
                        if pos[s] == 0:
                            entry_px[s], entry_t[s] = fill, nt
                        else:
                            entry_px[s] = (entry_px[s] * pos[s] + fill * add) / (pos[s] + add)
                        cash -= cost
                        pos[s] += add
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
                            desired, fill = 0, px
                        old = pos[s]
                        if desired == old:
                            continue
                        delta = desired - old
                        # Cash: buy at ask, sell/short at bid.
                        ledger.note_slippage(delta, px)
                        if delta > 0:
                            leg = delta * px * (1 + self.slippage)
                            cash -= leg + ledger.pay_fee(leg)
                        else:
                            leg = (-delta) * px * (1 - self.slippage)
                            cash += leg - ledger.pay_fee(leg)
                        if old == 0:
                            entry_px[s], entry_t[s] = fill, nt
                        elif (old > 0) == (desired > 0) and desired != 0:
                            if abs(desired) > abs(old):  # adding to same side
                                entry_px[s] = (entry_px[s] * abs(old) + fill * (abs(desired) - abs(old))) / abs(desired)
                            # trimming same side → keep entry
                        else:  # crossed zero or flipped sign → realize old lot
                            close_px = px * (1 - self.slippage) if old > 0 else px * (1 + self.slippage)
                            _close_trade(s, old, entry_px[s], entry_t[s], close_px, nt, "rotated/flipped")
                            entry_px[s], entry_t[s] = (fill, nt) if desired != 0 else (0.0, None)
                        pos[s] = desired

            # Daily mark-to-market at bar i+1 close (signed-safe).
            eq = cash + sum(pos[s] * float(closes[s].iloc[i + 1]) for s in symbols)
            equity_curve.append({"t": nt.isoformat(), "equity": round(eq, 2)})

        # Liquidate at the final bar (handles longs and shorts).
        last_t = times[-1]
        for s in symbols:
            if pos[s] != 0:
                ref = float(closes[s].iloc[-1])
                px = ref * (1 - self.slippage) if pos[s] > 0 else ref * (1 + self.slippage)  # sell at bid / cover at ask
                ledger.note_slippage(pos[s], ref)
                cash += pos[s] * px - ledger.pay_fee(pos[s] * px)
                _close_trade(s, pos[s], entry_px[s], entry_t[s], px, last_t, "backtest_end_liquidation")
                pos[s] = 0.0

        return self._metrics(cash, equity_curve, trades, ledger)

    def _metrics(self, final_cash, equity_curve, trades, ledger) -> dict[str, Any]:
        final_equity = final_cash
        total_return_pct = (final_equity / self.initial_capital - 1.0) * 100
        sharpe = 0.0
        max_dd_pct = 0.0
        if equity_curve:
            eq = np.array([e["equity"] for e in equity_curve], dtype=float)
            rets = np.diff(eq) / eq[:-1]
            rets = rets[np.isfinite(rets)]
            if len(rets) > 1 and rets.std() > 0:
                sharpe = (rets.mean() / rets.std()) * math.sqrt(252)
            peak = np.maximum.accumulate(eq)
            dd = (eq - peak) / peak
            max_dd_pct = abs(dd.min()) * 100 if len(dd) else 0.0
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
