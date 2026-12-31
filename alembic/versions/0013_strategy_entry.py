"""Bind managed holdings to their confirmed entry orders. Legacy rows remain unverified."""
import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("broker_account_id", sa.String(128), nullable=True))
    op.add_column("positions", sa.Column("entry_order_id", sa.Uuid(), nullable=True))
    op.create_foreign_key("fk_positions_entry_order", "positions", "orders", ["entry_order_id"], ["id"])
    op.create_unique_constraint("uq_positions_entry_order", "positions", ["entry_order_id"])


def downgrade() -> None:
    op.drop_constraint("uq_positions_entry_order", "positions", type_="unique")
    op.drop_constraint("fk_positions_entry_order", "positions", type_="foreignkey")
    op.drop_column("positions", "entry_order_id")
    op.drop_column("orders", "broker_account_id")