"""
Backtesting engine.

Runs a strategy against historical OHLCV data and computes metrics:
  - Total return, Sharpe ratio, max drawdown, win rate, trade count
  - Full equity curve
  - Individual trade log

Assumes:
  - Daily bars (or whatever timeframe stored)
  - Slippage and commission per `services/costs.py` (2 bps slippage, no commission
    by default; set per backtest via params or globally via settings)
  - Single position per symbol, no leverage
  - Buy signal → long, Sell signal → close long
  - Orders filled at next bar's open
"""
import math
from datetime import datetime
from decimal import Decimal
from typing import Any

import numpy as np
import pandas as pd

from app.core.logging import get_logger
from app.core.models import OrderSide
from app.services.costs import CostLedger, CostModel
from app.strategies.base import Signal, SignalType
from app.strategies.registry import get_strategy

logger = get_logger(__name__)


def _utc_naive(x) -> pd.Timestamp:
    """Normalise a datetime/date/Timestamp to a tz-naive UTC Timestamp for comparisons."""
    ts = pd.Timestamp(x)
    return ts.tz_convert("UTC").tz_localize(None) if ts.tzinfo is not None else ts


def _frac(v) -> float:
    """Percent setting (e.g. 25) -> fraction (0.25); falsy -> 0 (rule off)."""
    try:
        return float(v) / 100.0 if v else 0.0
    except (TypeError, ValueError):
        return 0.0


class ExitRules:
    """
    Opt-in exit rules, shared by the single-symbol and multi-symbol engines so a
    strategy exits the same way in both. Read from a strategy's params, using the
    same names as the Strategy columns the live position monitor enforces.

        stop_loss_pct      exit if price falls this % below entry
        take_profit_pct    exit if price rises this % above entry
        trailing_stop_pct  exit if price falls this % below its highest price since entry
        max_hold_days      exit after this many CALENDAR days in the trade

    Stops fill intrabar at the stop level (at the open when the bar gaps through
    it); a max-hold exit fills at the open. All rules are off unless set.
    """

    def __init__(self, strategy_params: dict[str, Any]):
        sp = strategy_params or {}
        self.stop_loss = _frac(sp.get("stop_loss_pct"))
        self.take_profit = _frac(sp.get("take_profit_pct"))
        self.trailing = _frac(sp.get("trailing_stop_pct"))
        self.max_hold_days = int(sp.get("max_hold_days") or 0)
        self.active = bool(self.stop_loss or self.take_profit or self.trailing or self.max_hold_days)

    def stop_level(self, entry: float, peak: float) -> tuple[float, str]:
        """Highest active stop (initial or trailing) and which one it is."""
        init = entry * (1 - self.stop_loss) if self.stop_loss else 0.0
        trail = peak * (1 - self.trailing) if self.trailing else 0.0
        return (trail, "trailing_stop") if trail > init else (init, "stop_loss")

    def take_profit_level(self, entry: float) -> float:
        return entry * (1 + self.take_profit) if self.take_profit else 0.0

    def gap_exit(self, open_px: float, entry: float, peak: float, entry_time, now) -> tuple[float, str] | None:
        """Exit that triggers AT THE OPEN: a gap through the stop/target, or the max-hold deadline."""
        stop, name = self.stop_level(entry, peak)
        tp = self.take_profit_level(entry)
        held_days = (_utc_naive(now) - _utc_naive(entry_time)).days
        if stop and open_px <= stop:
            return open_px, f"{name} (gap)"
        if tp and open_px >= tp:
            return open_px, "take_profit (gap)"
        if self.max_hold_days and held_days >= self.max_hold_days:
            return open_px, f"max_hold_days ({held_days}d)"
        return None

    def intrabar_exit(self, low: float, high: float, entry: float, peak: float) -> tuple[float, str] | None:
        """Stop / target hit during the bar. The stop wins if both could fire."""
        stop, name = self.stop_level(entry, peak)
        tp = self.take_profit_level(entry)
        if stop and low <= stop:
            return stop, name
        if tp and high >= tp:
            return tp, "take_profit"
        return None


class BacktestEngine:
    """
    Single-symbol, long-only engine.

    Optional exit rules are read from the strategy's params, using the same
    names as the Strategy columns the live position monitor enforces, so a
    backtest and a live run behave alike:

        stop_loss_pct      exit if price falls this % below entry
        take_profit_pct    exit if price rises this % above entry
        trailing_stop_pct  exit if price falls this % below its highest price since entry
        max_hold_days      exit after this many CALENDAR days in the trade

    Stops fill intrabar at the stop level (at the open when the bar gaps through
    it); a max-hold exit fills at the open. All rules are off unless set, so
    strategies that don't use them behave exactly as before.

    `run(..., eval_start=...)` lets the caller pass warm-up bars before the
    evaluation window: signals use them, but trading and metrics start at
    `eval_start` (without it, a 50-bar indicator wastes the first 50 bars).
    """

    def __init__(
        self,
        strategy_type: str,
        params: dict[str, Any],
        initial_capital: Decimal,
        commission_per_trade: float = 0.0,
        slippage_bps: float = 2.0,
        commission_pct: float = 0.0,
    ):
        self.strategy = get_strategy(strategy_type, params)
        self.initial_capital = float(initial_capital)
        self.costs = CostModel(slippage_bps=slippage_bps, commission_per_trade=commission_per_trade,
                               commission_pct=commission_pct)
        self.slippage = self.costs.slippage
        # Opt-in volatility targeting: if params carry `vol_target` (annualized
        # %, e.g. 15), each long is sized so its trailing realized vol ≈ target
        # — a risk-parity-style allocation. Absent → original all-in behavior.
        vt = (params or {}).get("vol_target")
        self.vol_target = float(vt) / 100.0 if vt else None
        self.exits = ExitRules(self.strategy.params)   # params include the strategy's default_params

    def run(self, symbol: str, df: pd.DataFrame, eval_start=None) -> dict[str, Any]:
        """
        Run backtest on a single symbol.
        df: OHLCV dataframe sorted ascending by time (may include warm-up bars
        before `eval_start`).
        """
        if len(df) < self.strategy.required_bars + 1:
            raise ValueError(
                f"Not enough data: need {self.strategy.required_bars + 1} bars, got {len(df)}"
            )

        first = self.strategy.required_bars
        if eval_start is not None:
            times = pd.to_datetime(df["time"], utc=True).dt.tz_localize(None)
            idx = int(np.searchsorted(times.values, _utc_naive(eval_start).to_datetime64()))
            # the signal on bar idx-1 executes at the open of bar idx (the first eval bar)
            first = max(first, idx - 1)
            if first >= len(df) - 1:
                raise ValueError("No bars inside the evaluation window")

        cash = self.initial_capital
        position_qty = 0.0
        position_entry_price = 0.0
        position_entry_time: datetime | None = None
        peak = 0.0                      # highest price since entry (trailing stop)

        entry_fee = 0.0                 # commission paid opening the current position
        ledger = CostLedger(self.costs)

        equity_curve: list[dict[str, Any]] = []
        trades: list[dict[str, Any]] = []

        def _close(fill_base: float, exit_time, reason: str) -> None:
            nonlocal cash, position_qty, position_entry_price, position_entry_time, entry_fee
            fill_price = fill_base * (1 - self.slippage)
            ledger.note_slippage(position_qty, fill_base)
            exit_fee = ledger.pay_fee(position_qty * fill_price)
            cash += position_qty * fill_price - exit_fee
            pnl = (fill_price - position_entry_price) * position_qty - entry_fee - exit_fee
            trades.append({
                "symbol": symbol,
                "side": OrderSide.BUY.value,
                "entry_time": position_entry_time,
                "exit_time": exit_time,
                "entry_price": Decimal(str(round(position_entry_price, 4))),
                "exit_price": Decimal(str(round(fill_price, 4))),
                "qty": Decimal(str(position_qty)),
                "pnl": Decimal(str(round(pnl, 2))),
                "pnl_pct": Decimal(str(round((fill_price / position_entry_price - 1.0) * 100, 4))),
                "reason": reason,
            })
            position_qty = 0.0
            position_entry_price = 0.0
            position_entry_time = None
            entry_fee = 0.0

        # Walk forward bar-by-bar. At each bar, feed strategy data up to
        # the current bar, generate signal, execute at next bar's open.
        for i in range(first, len(df) - 1):
            window = df.iloc[: i + 1].reset_index(drop=True)
            signal: Signal | None = None
            try:
                signal = self.strategy.generate_signal(symbol, window)
            except Exception as e:
                logger.error("backtest_strategy_error", error=str(e), bar=i)

            next_bar = df.iloc[i + 1]
            fill_price_base = float(next_bar["open"])
            nb_high, nb_low = float(next_bar["high"]), float(next_bar["low"])

            # 1) Exits that trigger AT THE OPEN: a gap through the stop / target,
            #    or the max-hold deadline.
            if self.exits.active and position_qty > 0:
                hit = self.exits.gap_exit(fill_price_base, position_entry_price, peak, position_entry_time, next_bar["time"])
                if hit:
                    _close(hit[0], next_bar["time"], hit[1])

            # 2) Execute the strategy's signal at the open (with slippage)
            if signal is not None:
                if signal.signal == SignalType.BUY and position_qty == 0:
                    fill_price = fill_price_base * (1 + self.slippage)
                    frac = 0.95  # default: use 95% of cash
                    if self.vol_target:
                        rets = window["close"].pct_change().dropna()
                        if len(rets) >= 20:
                            rv = float(rets.iloc[-20:].std()) * math.sqrt(252)
                            if rv > 0:
                                frac = min(0.95, max(0.05, self.vol_target / rv))
                    qty = self.costs.max_qty(cash * frac, fill_price)
                    if qty > 0:
                        ledger.note_slippage(qty, fill_price_base)
                        entry_fee = ledger.pay_fee(qty * fill_price)
                        cash -= qty * fill_price + entry_fee
                        position_qty = qty
                        position_entry_price = fill_price
                        position_entry_time = next_bar["time"]
                        peak = fill_price

                elif signal.signal in (SignalType.SELL, SignalType.CLOSE) and position_qty > 0:
                    _close(fill_price_base, next_bar["time"], signal.reason)

            # 3) Intrabar stop / target on the position held during this bar
            #    (including one just opened). Stop wins if both could fire.
            if self.exits.active and position_qty > 0:
                hit = self.exits.intrabar_exit(nb_low, nb_high, position_entry_price, peak)
                if hit:
                    _close(hit[0], next_bar["time"], hit[1])
                else:
                    peak = max(peak, nb_high)

            # Mark-to-market equity at this bar's close
            equity = cash + position_qty * float(df.iloc[i + 1]["close"])
            equity_curve.append({
                "t": df.iloc[i + 1]["time"].isoformat() if hasattr(df.iloc[i + 1]["time"], "isoformat") else str(df.iloc[i + 1]["time"]),
                "equity": round(equity, 2),
            })

        # Force-close any open position at the final bar's close (pays slippage + commission)
        if position_qty > 0:
            _close(float(df.iloc[-1]["close"]), df.iloc[-1]["time"], "backtest_end_liquidation")

        result = self._compute_metrics(cash, equity_curve, trades)
        result["total_costs"] = Decimal(str(round(ledger.total, 2)))
        return result

    def _compute_metrics(
        self,
        final_cash: float,
        equity_curve: list[dict[str, Any]],
        trades: list[dict[str, Any]],
    ) -> dict[str, Any]:
        final_equity = final_cash
        total_return_pct = (final_equity / self.initial_capital - 1.0) * 100

        if equity_curve:
            equities = np.array([e["equity"] for e in equity_curve])
            returns = np.diff(equities) / equities[:-1]
            returns = returns[~np.isnan(returns) & ~np.isinf(returns)]

            if len(returns) > 1 and returns.std() > 0:
                sharpe = (returns.mean() / returns.std()) * math.sqrt(252)
            else:
                sharpe = 0.0

            # Max drawdown
            running_peak = np.maximum.accumulate(equities)
            drawdowns = (equities - running_peak) / running_peak
            max_dd_pct = abs(drawdowns.min()) * 100 if len(drawdowns) else 0.0
        else:
            sharpe = 0.0
            max_dd_pct = 0.0

        winners = [t for t in trades if t["pnl"] and t["pnl"] > 0]
        win_rate_pct = (len(winners) / len(trades) * 100) if trades else 0.0

        return {
            "final_equity": Decimal(str(round(final_equity, 2))),
            "total_return_pct": Decimal(str(round(total_return_pct, 4))),
            "sharpe_ratio": Decimal(str(round(sharpe, 4))),
            "max_drawdown_pct": Decimal(str(round(max_dd_pct, 4))),
            "win_rate_pct": Decimal(str(round(win_rate_pct, 4))),
            "total_trades": len(trades),
            "equity_curve": equity_curve,
            "trades": trades,
        }


def create_engine(
    strategy_type: str,
    params: dict[str, Any],
    initial_capital: Decimal,
) -> BacktestEngine:
    """Build an engine whose costs come from `params` (falling back to settings)."""
    return BacktestEngine(
        strategy_type=strategy_type,
        params=params,
        initial_capital=initial_capital,
        **CostModel.from_params(params).engine_kwargs(),
    )
