"""Per-symbol notes, target prices and tags on personal watchlists

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-28 00:00:00.000000
"""
import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # {"AAPL": {"note": "...", "target": 250.0, "tag": "core"}, ...}
    op.add_column("watchlists", sa.Column("items", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("watchlists", "items")
