"""More subsector names and new subsectors across all sectors (round three (non-tech sectors))

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-28 00:00:00.000000

Data-only. Adds the names defined for version "0011" in app/services/subsector_taxonomy.py to
existing subsectors and creates the "since 0011" subsectors (any sector) with their full lists.
Only inserts what is missing, so re-running is harmless and an admin's edits to
existing rows are never touched.
"""
import uuid

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from app.services.subsector_taxonomy import TAXONOMY, seed_symbols

    conn = op.get_bind()
    sectors = sa.table("sectors", sa.column("id"), sa.column("slug"))
    subsectors = sa.table(
        "subsectors", sa.column("id"), sa.column("sector_id"), sa.column("slug"), sa.column("name"),
        sa.column("group_name"), sa.column("is_adjacent"), sa.column("gics_sector"), sa.column("sort_order"),
    )
    members = sa.table("subsector_symbols", sa.column("id"), sa.column("subsector_id"), sa.column("symbol"))

    sector_ids = {r.slug: r.id for r in conn.execute(sa.select(sectors.c.slug, sectors.c.id))}
    sub_ids = {r.slug: r.id for r in conn.execute(sa.select(subsectors.c.slug, subsectors.c.id))}
    have = {(r.subsector_id, r.symbol) for r in conn.execute(sa.select(members.c.subsector_id, members.c.symbol))}

    new_subs, new_members = [], []
    for sec in TAXONOMY:
        for order, sub in enumerate(sec["subsectors"]):
            if sub["since"] > "0011":
                continue                                     # belongs to a later migration
            if sub["slug"] not in sub_ids:
                sid = uuid.uuid4()
                sub_ids[sub["slug"]] = sid
                new_subs.append({
                    "id": sid, "sector_id": sector_ids[sec["slug"]], "slug": sub["slug"], "name": sub["name"],
                    "group_name": sub.get("group"), "is_adjacent": bool(sub.get("adjacent")),
                    "gics_sector": sub.get("gics_sector"), "sort_order": order,
                })
                names = seed_symbols(sub, "0011")            # brand-new: everything as of 0011
            elif sub["since"] < "0011":
                names = list(sub["adds"]["0011"])            # existing: only the additions
            else:
                continue
            for ticker, _n in names:
                if (sub_ids[sub["slug"]], ticker) not in have:
                    new_members.append({"id": uuid.uuid4(), "subsector_id": sub_ids[sub["slug"]], "symbol": ticker})
                    have.add((sub_ids[sub["slug"]], ticker))
    if new_subs:
        op.bulk_insert(subsectors, new_subs)
    if new_members:
        op.bulk_insert(members, new_members)


def downgrade() -> None:
    # Remove the subsectors this migration created (members cascade) and the names
    # it added to older ones. Names an admin added by hand (added_by set) are kept.
    from app.services.subsector_taxonomy import TAXONOMY

    conn = op.get_bind()
    for sec in TAXONOMY:
        for sub in sec["subsectors"]:
            if sub["since"] == "0011":
                conn.execute(sa.text("DELETE FROM subsectors WHERE slug = :s"), {"s": sub["slug"]})
            elif sub["since"] < "0011":
                for ticker, _n in sub["adds"]["0011"]:
                    conn.execute(sa.text(
                        "DELETE FROM subsector_symbols WHERE symbol = :t AND added_by IS NULL AND subsector_id = "
                        "(SELECT id FROM subsectors WHERE slug = :s)"), {"t": ticker, "s": sub["slug"]})
