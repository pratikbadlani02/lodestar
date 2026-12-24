"""
Dip Buy — short-term mean reversion on volatile stocks.

Buys when the close drops more than `entry_z` standard deviations below its
`window`-day mean, and closes the position once price has recovered to within
`exit_z` of the mean. The exits that matter live outside the signal:

  * max_hold_days  — close after N calendar days regardless (default 7, ≈5 trading days).
  * rearm_bars     — only buy a dip in its first N bars since price last
                     recovered. This is what makes the max-hold exit work: once
                     a dip has dragged on past N bars the strategy gives up on
                     it instead of re-buying the same falling stock the moment
                     the time-out sells it. (Without it, max-hold just churns.)
  * stop_loss_pct  — wide catastrophic stop (default 25%). Tight stops (8–15%)
                     roughly halved returns because a dip-buyer needs room.

Both are ordinary strategy settings: the backtest engine simulates them and the
live position monitor enforces them (Strategy.max_hold_days / stop_loss_pct), so
backtest and live behave alike.

Evidence (see research/README.md): discovered by evolutionary search on 8
volatile stocks over two years, then confirmed on 12 stocks that were never used
to build or pick it — +15% mean per stock-year versus +6.8% for buy-and-hold,
98th percentile against random strategies. It is a modest edge, trades ~25 times
a year per stock, and stops paying at roughly 35 bps of slippage per fill.
Long-only; it will lose money in a sustained downtrend (it buys dips).
"""
from decimal import Decimal

import pandas as pd

from app.strategies.base import BaseStrategy, Signal, SignalType


class DipBuyStrategy(BaseStrategy):
    name = "dip_buy"
    description = "Short-term dip buying — buy a sharp drop below the 7-day mean, sell on recovery (~5-trading-day max hold)"
    required_bars = 25
    default_params = {
        "window": 7,            # days in the mean / std
        "entry_z": 1.2,         # buy when z-score < -entry_z
        "exit_z": 1.0,          # close when z-score recovers above -exit_z
        "rearm_bars": 6,        # buy only within N bars of the last recovery; 0 = always allowed
        "min_volume": 0,        # optional liquidity floor (0 = off); IEX volumes understate the tape
        # Exit rules, shared with the backtest engine and the live position monitor.
        "max_hold_days": 7,     # calendar days (~5 trading days)
        "stop_loss_pct": 25,
    }

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Signal | None:
        if not self.validate_data(df):
            return None

        n = int(self.params["window"])
        close = df["close"].astype(float)
        mean_s = close.rolling(n).mean()
        sd_s = close.rolling(n).std()
        mean, sd = mean_s.iloc[-1], sd_s.iloc[-1]
        if pd.isna(mean) or pd.isna(sd) or sd <= 0:
            return None

        curr = df.iloc[-1]
        z = (float(curr["close"]) - float(mean)) / float(sd)
        price = Decimal(str(curr["close"]))
        ts = curr["time"].to_pydatetime() if hasattr(curr["time"], "to_pydatetime") else curr["time"]
        indicators = {"z": round(z, 2), "mean": round(float(mean), 4), "std": round(float(sd), 4), "close": float(curr["close"])}

        if z < -float(self.params["entry_z"]):
            min_vol = float(self.params["min_volume"] or 0)
            if min_vol and float(curr["volume"]) < min_vol:
                return None
            rearm = int(self.params.get("rearm_bars") or 0)
            if rearm:
                z_s = ((close - mean_s) / sd_s.where(sd_s > 0)).to_numpy()
                recovered = (z_s > -float(self.params["exit_z"]))
                last_rec = len(recovered) - 1 - int(recovered[::-1].argmax()) if recovered.any() else None
                # No recovery in view → the dip is at least as old as the data window: skip it.
                if last_rec is None or (len(recovered) - 1 - last_rec) > rearm:
                    return None
            # Deeper dips get a larger strength (0.5 at the threshold → 1.0 at 2 std deeper).
            strength = min(1.0, 0.5 + (-z - float(self.params["entry_z"])) / 4.0)
            return Signal(
                timestamp=ts, symbol=symbol, signal=SignalType.BUY, strength=strength, price=price,
                reason=f"Dip: close {z:.2f}σ below {n}-day mean", indicators=indicators,
            )

        if z > -float(self.params["exit_z"]):
            # Emitted on most days; engines/live execution ignore it when flat.
            return Signal(
                timestamp=ts, symbol=symbol, signal=SignalType.CLOSE, strength=0.5, price=price,
                reason=f"Recovered to {z:.2f}σ (above -{self.params['exit_z']}σ)", indicators=indicators,
            )

        return None
