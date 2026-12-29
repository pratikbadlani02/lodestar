#!/usr/bin/env python
"""Restore the app's saved state into the database in $DATABASE_URL.

    python scripts/restore_state.py --github          # latest copy from the backup branch (BACKUP_* env vars)
    python scripts/restore_state.py --file state.json # a file saved from GET /api/admin/backup/download (or an .enc copy)

Run `alembic upgrade head` first. Normally you do not need this: the app restores itself on boot when the
database has no users, watchlists, price alerts or AI snapshots (set BACKUP_GITHUB_TOKEN / BACKUP_GITHUB_REPO).
Existing rows are never overwritten; the subsector taxonomy is replaced by the saved one (it carries your
edits). Restored users have no password: set one with PATCH /api/users/{id}/password.
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.config import settings  # noqa: E402
from app.core.db import AsyncSessionLocal  # noqa: E402
from app.services import backup  # noqa: E402


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--github", action="store_true")
    src.add_argument("--file", type=Path)
    args = ap.parse_args()
    try:
        if args.github:
            written = await backup.restore_latest()
        else:
            raw = args.file.read_bytes()
            snap = (json.loads(raw) if raw.lstrip()[:1] == b"{"
                    else backup.unseal(raw, settings.backup_passphrase or None))
            async with AsyncSessionLocal() as db:
                written = await backup.restore_state(db, snap)
    except backup.BackupError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    for table, n in written.items():
        print(f"{table:22s} {n} rows")
    print("done. Set passwords for restored users (PATCH /api/users/{id}/password).")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
