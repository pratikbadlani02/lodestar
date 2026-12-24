"""
Trading-cost model shared by the backtest engines.

Every fill pays
    slippage    — the fill is `slippage_bps` worse than the reference price
                  (buys fill higher, sells fill lower), and
    commission  — `commission_per_trade` dollars plus `commission_pct` percent
                  of the fill's notional (so a round trip pays it twice).

Costs come from the backtest's own `params` (so each backtest can set them) and
fall back to the global defaults in `settings` (`BACKTEST_SLIPPAGE_BPS`,
`BACKTEST_COMMISSION_PER_TRADE`, `BACKTEST_COMMISSION_PCT`).

Why this matters: the `dip_buy` edge is roughly +20% a year at 2 bps, +11% at 20 bps
and negative by 50 bps (see research/README.md) — a backtest with unrealistic
costs is a different answer, not a slightly optimistic one.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.core.config import settings

# Sanity caps: a typo like slippage_bps=2000 (20%) should be rejected, not run.
MAX_SLIPPAGE_BPS = 500.0
MAX_COMMISSION_PCT = 5.0
MAX_COMMISSION_PER_TRADE = 1_000.0

COST_PARAM_KEYS = ("slippage_bps", "commission_per_trade", "commission_pct")


def _num(params: dict[str, Any], key: str, default: float, hi: float) -> float:
    raw = params.get(key)
    if raw is None or raw == "":
        return float(default)
    try:
        v = float(raw)
    except (TypeError, ValueError):
        raise ValueError(f"{key} must be a number, got {raw!r}")
    if v != v or v < 0 or v > hi:        # NaN, negative or absurd
        raise ValueError(f"{key} must be between 0 and {hi:g}, got {v:g}")
    return v


@dataclass(frozen=True)
class CostModel:
    slippage_bps: float = 0.0
    commission_per_trade: float = 0.0   # dollars per fill
    commission_pct: float = 0.0         # percent of fill notional, per fill

    @classmethod
    def from_params(cls, params: dict[str, Any] | None) -> "CostModel":
        p = params or {}
        return cls(
            slippage_bps=_num(p, "slippage_bps", settings.backtest_slippage_bps, MAX_SLIPPAGE_BPS),
            commission_per_trade=_num(p, "commission_per_trade", settings.backtest_commission_per_trade, MAX_COMMISSION_PER_TRADE),
            commission_pct=_num(p, "commission_pct", settings.backtest_commission_pct, MAX_COMMISSION_PCT),
        )

    @property
    def slippage(self) -> float:
        """Slippage as a fraction (2 bps -> 0.0002)."""
        return self.slippage_bps / 10_000.0

    def fee(self, notional: float) -> float:
        """Commission for one fill of the given notional value."""
        return self.commission_per_trade + abs(notional) * self.commission_pct / 100.0

    def max_qty(self, cash: float, fill_price: float) -> int:
        """Largest whole quantity whose cost (shares at fill_price plus commission) fits in cash."""
        if fill_price <= 0:
            return 0
        room = cash - self.commission_per_trade
        return max(0, int(room // (fill_price * (1 + self.commission_pct / 100.0))))

    def engine_kwargs(self) -> dict[str, float]:
        """Keyword arguments every backtest engine's constructor accepts."""
        return {
            "commission_per_trade": self.commission_per_trade,
            "commission_pct": self.commission_pct,
            "slippage_bps": self.slippage_bps,
        }


class CostLedger:
    """Running totals of what a backtest paid, for reporting (`total_costs`)."""

    def __init__(self, model: CostModel):
        self.model = model
        self.commission = 0.0
        self.slippage = 0.0

    def pay_fee(self, notional: float) -> float:
        f = self.model.fee(notional)
        self.commission += f
        return f

    def note_slippage(self, qty: float, reference_price: float) -> None:
        """Record the dollars lost to slippage on a fill of `qty` at `reference_price`."""
        self.slippage += abs(qty) * reference_price * self.model.slippage

    @property
    def total(self) -> float:
        return self.commission + self.slippage
