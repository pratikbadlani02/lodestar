"""AI company snapshot per subsector

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-29 00:00:00.000000
"""
import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "subsector_summaries",
        sa.Column("slug", sa.String(80), primary_key=True),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("model", sa.String(80), nullable=True),
        sa.Column("generated_by", sa.String(100), nullable=True),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("subsector_summaries")
