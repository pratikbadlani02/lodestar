"""Sector -> subsector taxonomy with seeded default constituents

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-28 00:00:00.000000

Three plain tables (no enum columns). Seeds every subsector's default watchlist
from app/services/subsector_taxonomy.py, which is a pure-data module.
"""
import uuid

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    sectors = op.create_table(
        "sectors",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("slug", sa.String(60), nullable=False, unique=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
    )
    subsectors = op.create_table(
        "subsectors",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("sector_id", UUID(as_uuid=True), sa.ForeignKey("sectors.id", ondelete="CASCADE"), nullable=False),
        sa.Column("slug", sa.String(80), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("group_name", sa.String(120), nullable=True),
        sa.Column("is_adjacent", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("gics_sector", sa.String(100), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_subsectors_sector_id", "subsectors", ["sector_id"])
    members = op.create_table(
        "subsector_symbols",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("subsector_id", UUID(as_uuid=True), sa.ForeignKey("subsectors.id", ondelete="CASCADE"), nullable=False),
        sa.Column("symbol", sa.String(20), nullable=False),
        sa.Column("added_by", sa.String(100), nullable=True),
        sa.Column("added_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("subsector_id", "symbol", name="uq_subsector_symbol"),
    )
    op.create_index("ix_subsector_symbols_subsector_id", "subsector_symbols", ["subsector_id"])

    # ── Seed defaults ────────────────────────────────────────────
    from app.services.subsector_taxonomy import TAXONOMY, seed_symbols

    sector_rows, sub_rows, member_rows = [], [], []
    for si, sec in enumerate(TAXONOMY):
        sec_id = uuid.uuid4()
        sector_rows.append({"id": sec_id, "slug": sec["slug"], "name": sec["name"], "sort_order": si})
        # Only what this migration originally seeded; 0008 adds the rest.
        for ji, sub in enumerate(s_ for s_ in sec["subsectors"] if s_["since"] == "0007"):
            sub_id = uuid.uuid4()
            sub_rows.append({
                "id": sub_id, "sector_id": sec_id, "slug": sub["slug"], "name": sub["name"],
                "group_name": sub.get("group"), "is_adjacent": bool(sub.get("adjacent")),
                "gics_sector": sub.get("gics_sector"), "sort_order": ji,
            })
            for ticker, _name in seed_symbols(sub, "0007"):
                member_rows.append({"id": uuid.uuid4(), "subsector_id": sub_id, "symbol": ticker})
    op.bulk_insert(sectors, sector_rows)
    op.bulk_insert(subsectors, sub_rows)
    op.bulk_insert(members, member_rows)


def downgrade() -> None:
    op.drop_index("ix_subsector_symbols_subsector_id", "subsector_symbols")
    op.drop_table("subsector_symbols")
    op.drop_index("ix_subsectors_sector_id", "subsectors")
    op.drop_table("subsectors")
    op.drop_table("sectors")
