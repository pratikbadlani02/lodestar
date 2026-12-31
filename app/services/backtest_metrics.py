"""Shared risk metrics for completed simulations."""
import math

import numpy as np


def stored_curve(curve: list[dict]) -> list[dict]:
    """Bound chart storage without truncating the end of a long simulation."""
    limit = 5000
    if len(curve) <= limit:
        return curve
    return [curve[index * (len(curve) - 1) // (limit - 1)] for index in range(limit)]


def settle_curve(curve: list[dict], initial: float, final: float) -> tuple[float, float]:
    """Replace the last mark with settled cash and return Sharpe and peak loss in percent."""
    if not curve:
        return 0.0, 0.0
    curve[-1]["equity"] = round(final, 2)
    balances = np.array([initial, *(point["equity"] for point in curve)], dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        returns = np.diff(balances) / balances[:-1]
    returns = returns[np.isfinite(returns)]
    volatility = returns.std() if returns.size > 1 else 0.0
    sharpe = returns.mean() / volatility * math.sqrt(252) if volatility > 0 else 0.0
    peaks = np.maximum.accumulate(balances)
    drawdown = np.max((peaks - balances) / peaks) * 100
    return float(sharpe), float(drawdown)