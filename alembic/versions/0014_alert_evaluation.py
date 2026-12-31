"""Record successful price alert evaluations without backfilling unknown history."""
import sqlalchemy as sa
from alembic import op

revision = '0014'
down_revision = '0013'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('price_alerts', sa.Column('last_evaluated_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('price_alerts', 'last_evaluated_at')