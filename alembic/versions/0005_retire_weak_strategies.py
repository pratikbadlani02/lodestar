"""Retire strategy types that were removed after a data review

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-24 00:00:00.000000

The strategy types below were removed from the registries (they either never
traded, lost to buy-and-hold across a 28-stock x 2-year review, or were
misleading by design). Existing rows are kept — backtests and strategy history
still display — but any strategy of a removed type is paused so the scheduler
never tries to run a type it can no longer load.
"""
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

RETIRED = (
    "pairs_trade", "sector_rotation", "atr_breakout", "bollinger_squeeze",
    "momentum", "low_volatility", "multi_factor", "short_straddle",
    "market_making", "xs_long_short", "xs_regime_momentum",
    "xs_adaptive_accel", "xs_adaptive_defensive",
)


def upgrade() -> None:
    types = ", ".join(f"'{t}'" for t in RETIRED)
    op.execute(f"UPDATE strategies SET status = 'paused' WHERE strategy_type IN ({types}) AND status = 'active'")


def downgrade() -> None:
    # Pausing is not reversed: re-activating a retired type is a deliberate act.
    pass
