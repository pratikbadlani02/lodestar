"""Durable copy of the app's own state, kept outside the database.

Render's free Postgres expires and has no backups, so anything a person created in the app (users, watchlists,
strategies, price alerts, subsector edits, AI snapshots, recent backtests) would be lost with it. This module:

  * exports that state to one JSON document (`export_state`) — time series that are rebuilt from the data
    providers (ohlcv), broker records (orders, positions, snapshots) and logs are NOT included;
  * compresses it, and encrypts it when BACKUP_PASSPHRASE is set (do that if the repo is public);
  * stores it on a branch of a GitHub repo through the contents API (`BACKUP_GITHUB_*`), never on `main`, so it
    cannot trigger a deploy;
  * on boot, if the database is empty, downloads the latest copy and restores it (`boot_restore`);
  * runs about once a day (BACKUP_INTERVAL_HOURS) from the scheduler, uploading only when something changed.

Secrets are never part of a snapshot: no password hashes, no API keys (those live in environment variables). Nothing here raises into the caller
except `BackupError` from the explicit admin / script entry points.
"""
from __future__ import annotations

import asyncio
import base64
import gzip
import hashlib
import json
import time
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from enum import Enum as PyEnum
from typing import Any

import httpx
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import DateTime, Date, Numeric, delete, func, select
from sqlalchemy.dialects.postgresql import UUID as PG_UUID, insert as pg_insert

from app.core.config import settings
from app.core.db import AsyncSessionLocal
from app.core.logging import get_logger
from app.core.security import hash_password
from app.core.models import (
    Backtest, Order, Position, PriceAlert, Sector, Strategy, StrategyStatus, Subsector, SubsectorSummary,
    SubsectorSymbol, User, Watchlist,
)
from app.services import control
from app.services.control import get_redis

logger = get_logger(__name__)

FORMAT_VERSION = 1
MAGIC = b"LSB1"            # gzip + Fernet (passphrase set)
MAGIC_PLAIN = b"LSB0"      # gzip only (no passphrase)
GITHUB = "https://api.github.com"
STATUS_KEY = "backup:status"
SHRINK_GUARD = 0.5          # refuse to overwrite the stored copy with one holding < 50% of its rows
MAX_BACKTESTS = 50          # newest only; their trade lists are not kept (the metrics and equity curve are)

# (model, mode, row limit) in foreign-key-safe order.
#   missing  — insert rows that are not there yet (never touches what exists)
#   replace  — the table is wiped first (seeded defaults are replaced by the snapshot's version, which carries
#              the admin's edits); only used for the subsector taxonomy.
TABLES: list[tuple[Any, str, int | None]] = [
    (User, "missing", None),
    (Strategy, "missing", None),
    (Watchlist, "missing", None),
    (PriceAlert, "missing", None),
    (Sector, "replace", None),
    (Subsector, "replace", None),
    (SubsectorSymbol, "replace", None),
    (SubsectorSummary, "missing", None),
    (Backtest, "missing", MAX_BACKTESTS),
]
# Columns that never go into a snapshot. Password hashes stay out: restored accounts get a random unusable
# password and an admin sets a new one (PATCH /api/users/{id}/password).
_NEVER_EXPORT = {"users": {"hashed_password"}}
# Tables whose emptiness means "this is a brand-new database": nothing a person created exists yet.
_PEOPLE_TABLES = (User, Watchlist, PriceAlert, SubsectorSummary)


class BackupError(Exception):
    """A backup or restore step failed; the message is safe to show (never contains a secret)."""


def configured() -> bool:
    return bool(settings.backup_github_token and settings.backup_github_repo)


# ── Serialisation ─────────────────────────────────────────────────
def _jsonable(v: Any) -> Any:
    if v is None or isinstance(v, (bool, int, float, str, list, dict)):
        return v
    if isinstance(v, PyEnum):
        return v.value
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, (uuid.UUID, Decimal)):
        return str(v)
    return str(v)


def _coerce(col, v: Any) -> Any:
    """Turn a JSON value back into what the column's type expects."""
    if v is None:
        return None
    t = col.type
    if isinstance(t, PG_UUID):
        return uuid.UUID(v)
    if isinstance(t, DateTime):
        return datetime.fromisoformat(v)
    if isinstance(t, Date):
        return date.fromisoformat(v)
    if isinstance(t, Numeric):
        return Decimal(v)
    return v                                  # JSON, text, numbers, bools and enum *values* pass through


def _order_column(model):
    cols = {c.name: c for c in model.__table__.columns}
    if "created_at" in cols:
        return cols["created_at"]
    return next(iter(model.__table__.primary_key.columns))


async def export_state(db) -> dict[str, Any]:
    tables: dict[str, list[dict]] = {}
    for model, _mode, limit in TABLES:
        q = select(model)
        if limit:
            q = q.order_by(_order_column(model).desc()).limit(limit)
        else:
            q = q.order_by(*model.__table__.primary_key.columns)
        rows = (await db.execute(q)).scalars().all()
        cols = list(model.__table__.columns)
        skip = _NEVER_EXPORT.get(model.__tablename__, set())
        out = [{c.name: _jsonable(getattr(r, c.key)) for c in cols if c.name not in skip} for r in rows]
        out.sort(key=lambda d: json.dumps(d.get("id") or d.get("slug") or d, sort_keys=True, default=str))
        tables[model.__tablename__] = out
    return {"format": FORMAT_VERSION, "exported_at": datetime.now(timezone.utc).isoformat(), "tables": tables}


def content_hash(snapshot: dict[str, Any]) -> str:
    """Hash of the data only (not the export time), so an unchanged database gives an unchanged hash."""
    body = json.dumps(snapshot["tables"], sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(body.encode()).hexdigest()


def counts(snapshot: dict[str, Any]) -> dict[str, int]:
    return {name: len(rows) for name, rows in snapshot["tables"].items()}


# ── Encryption ────────────────────────────────────────────────────
def _fernet(passphrase: str, salt: bytes) -> Fernet:
    key = hashlib.scrypt(passphrase.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return Fernet(base64.urlsafe_b64encode(key))


def seal(snapshot: dict[str, Any], passphrase: str | None) -> bytes:
    """Compress, and encrypt when a passphrase is set. The snapshot holds no passwords or API keys either way."""
    raw = gzip.compress(json.dumps(snapshot, separators=(",", ":"), default=str).encode(), 6)
    if not passphrase:
        return MAGIC_PLAIN + raw
    salt = uuid.uuid4().bytes
    return MAGIC + salt + _fernet(passphrase, salt).encrypt(raw)


def unseal(blob: bytes, passphrase: str | None) -> dict[str, Any]:
    if blob.startswith(MAGIC_PLAIN):
        raw = blob[len(MAGIC_PLAIN):]
    elif blob.startswith(MAGIC) and len(blob) > len(MAGIC) + 17:
        if not passphrase:
            raise BackupError("this backup is encrypted but BACKUP_PASSPHRASE is not set")
        salt, token = blob[4:20], blob[20:]
        try:
            raw = _fernet(passphrase, salt).decrypt(token)
        except InvalidToken:
            raise BackupError("wrong passphrase (or the file is damaged)") from None
    else:
        raise BackupError("not a Lodestar backup file")
    snap = json.loads(gzip.decompress(raw))
    if snap.get("format") != FORMAT_VERSION:
        raise BackupError(f"unsupported backup format {snap.get('format')}")
    return snap


# ── Restore ───────────────────────────────────────────────────────
async def is_empty(db) -> bool:
    """True when nothing a person created exists yet (a brand-new or just-recreated database)."""
    for model in _PEOPLE_TABLES:
        if (await db.execute(select(func.count()).select_from(model))).scalar_one() > 0:
            return False
    return True


async def restore_state(db, snapshot: dict[str, Any]) -> dict[str, int]:
    """Write a snapshot into the database; returns rows written per table.

    `missing` tables only gain rows that are absent (primary key or unique name already present = skipped);
    the subsector taxonomy is replaced wholesale when the snapshot carries it. One transaction: all or nothing.
    """
    written: dict[str, int] = {}
    tables = snapshot.get("tables") or {}
    replace_models = [m for m, mode, _ in TABLES if mode == "replace" and tables.get(m.__tablename__)]
    for model in reversed(replace_models):                       # children first
        await db.execute(delete(model))
    for model, mode, _limit in TABLES:
        rows = tables.get(model.__tablename__) or []
        if not rows:
            continue
        cols = {c.name: c for c in model.__table__.columns}
        values = [{k: _coerce(cols[k], v) for k, v in row.items() if k in cols} for row in rows]
        if model is Strategy:
            for strategy in values:
                if strategy.get("status") == StrategyStatus.ACTIVE:
                    strategy["status"] = StrategyStatus.PAUSED
        if model is User:
            for v in values:                      # no stored hash: a valid-looking random one nobody knows
                v.setdefault("hashed_password", hash_password(uuid.uuid4().hex + uuid.uuid4().hex))
        n = 0
        for i in range(0, len(values), 500):
            chunk = values[i:i + 500]
            stmt = pg_insert(model.__table__).values(chunk)
            if mode == "missing":
                stmt = stmt.on_conflict_do_nothing()
            res = await db.execute(stmt)
            n += res.rowcount if res.rowcount is not None and res.rowcount >= 0 else len(chunk)
        written[model.__tablename__] = n
    await db.commit()
    return written


# ── GitHub storage ────────────────────────────────────────────────
def _headers(raw: bool = False) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {settings.backup_github_token}",
        "Accept": "application/vnd.github.raw+json" if raw else "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "lodestar-backup",
    }


def _repo_url(path: str = "") -> str:
    return f"{GITHUB}/repos/{settings.backup_github_repo}{path}"


def _fail(resp: httpx.Response, what: str) -> BackupError:
    try:
        msg = resp.json().get("message", "")
    except Exception:  # noqa: BLE001
        msg = ""
    hint = " (check the token has Contents: read & write on this repo)" if resp.status_code in (401, 403, 404) else ""
    return BackupError(f"GitHub {what} failed: {resp.status_code} {msg[:120]}{hint}")


async def _ensure_branch(client: httpx.AsyncClient) -> None:
    r = await client.get(_repo_url(f"/branches/{settings.backup_branch}"), headers=_headers())
    if r.status_code == 200:
        return
    if r.status_code != 404:
        raise _fail(r, "branch lookup")
    repo = await client.get(_repo_url(), headers=_headers())
    if repo.status_code != 200:
        raise _fail(repo, "repository lookup")
    base = repo.json()["default_branch"]
    ref = await client.get(_repo_url(f"/git/ref/heads/{base}"), headers=_headers())
    if ref.status_code != 200:
        raise _fail(ref, "base branch lookup")
    made = await client.post(_repo_url("/git/refs"), headers=_headers(),
                             json={"ref": f"refs/heads/{settings.backup_branch}", "sha": ref.json()["object"]["sha"]})
    if made.status_code not in (200, 201):
        raise _fail(made, "branch creation")


async def upload(blob: bytes, message: str) -> bool:
    """Store the file on the backup branch. Returns True when the repository is public."""
    async with httpx.AsyncClient(timeout=60) as client:
        info = await client.get(_repo_url(), headers=_headers())
        if info.status_code != 200:
            raise _fail(info, "repository lookup")
        is_public = not info.json().get("private", True)
        await _ensure_branch(client)
        url = _repo_url(f"/contents/{settings.backup_path}")
        cur = await client.get(url, headers=_headers(), params={"ref": settings.backup_branch})
        sha = cur.json().get("sha") if cur.status_code == 200 else None
        if cur.status_code not in (200, 404):
            raise _fail(cur, "file lookup")
        body: dict[str, Any] = {"message": message, "branch": settings.backup_branch,
                                "content": base64.b64encode(blob).decode()}
        if sha:
            body["sha"] = sha
        put = await client.put(url, headers=_headers(), json=body)
        if put.status_code not in (200, 201):
            raise _fail(put, "upload")
        return is_public


async def download() -> bytes | None:
    """The stored copy, or None when there is none yet."""
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.get(_repo_url(f"/contents/{settings.backup_path}"), headers=_headers(raw=True),
                             params={"ref": settings.backup_branch})
    if r.status_code == 404:
        return None
    if r.status_code != 200:
        raise _fail(r, "download")
    return r.content


# ── Orchestration ─────────────────────────────────────────────────
async def _set_status(**fields: Any) -> None:
    try:
        r = await get_redis()
        cur = json.loads(await r.get(STATUS_KEY) or "{}")
        cur.update(fields)
        await r.set(STATUS_KEY, json.dumps(cur, default=str))
    except Exception as e:  # noqa: BLE001 — status is informational
        logger.warning("backup_status_write_failed", error=str(e))


async def get_status() -> dict[str, Any]:
    out: dict[str, Any] = {
        "configured": configured(), "repo": settings.backup_github_repo or None,
        "branch": settings.backup_branch, "path": settings.backup_path,
        "autorestore": settings.backup_autorestore, "encrypted": bool(settings.backup_passphrase), "interval_hours": settings.backup_interval_hours,
    }
    try:
        r = await get_redis()
        out.update(json.loads(await r.get(STATUS_KEY) or "{}"))
    except Exception:  # noqa: BLE001
        pass
    return out


async def run_backup(force: bool = False, reason: str = "scheduled") -> dict[str, Any]:
    """Export, and upload if anything changed. Returns what happened; raises BackupError on failure."""
    if not configured():
        raise BackupError("backup is not configured (BACKUP_GITHUB_TOKEN and BACKUP_GITHUB_REPO)")
    async with AsyncSessionLocal() as db:
        if not force and await is_empty(db):
            return {"uploaded": False, "reason": "database is empty; not overwriting the stored copy"}
        snap = await export_state(db)
    digest, n = content_hash(snap), counts(snap)
    status = await get_status()
    if not force and status.get("hash") == digest:
        await _set_status(checked_at=datetime.now(timezone.utc).isoformat())
        return {"uploaded": False, "reason": "no changes since the last backup", "counts": n}
    old = status.get("counts") or {}
    if not force and old and sum(n.values()) < SHRINK_GUARD * sum(old.values()):
        msg = f"snapshot has {sum(n.values())} rows vs {sum(old.values())} stored; refusing to overwrite (use force)"
        await _set_status(last_error=msg, last_error_at=datetime.now(timezone.utc).isoformat())
        raise BackupError(msg)
    try:
        public = await upload(seal(snap, settings.backup_passphrase or None),
                              f"state backup ({reason}): {sum(n.values())} rows, {digest[:10]}")
    except BackupError as e:
        await _set_status(last_error=str(e), last_error_at=datetime.now(timezone.utc).isoformat())
        raise
    await _set_status(hash=digest, counts=n, last_ok_at=datetime.now(timezone.utc).isoformat(),
                      checked_at=datetime.now(timezone.utc).isoformat(), last_error=None, reason=reason,
                      encrypted=bool(settings.backup_passphrase), public_repo=public,
                      warning=("stored unencrypted in a PUBLIC repo: set BACKUP_PASSPHRASE to encrypt it"
                               if public and not settings.backup_passphrase else None))
    logger.info("state_backup_uploaded", rows=sum(n.values()), reason=reason)
    return {"uploaded": True, "counts": n}


def _hours_since(iso: str | None) -> float | None:
    try:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(iso)).total_seconds() / 3600 if iso else None
    except ValueError:
        return None


async def scheduled_backup() -> None:
    """Scheduler entry (ticks hourly and shortly after start): does the work only when a backup is due, i.e. the
    last successful check is older than BACKUP_INTERVAL_HOURS. Ticking often keeps this reliable on a host that
    sleeps and restarts, where one long timer would keep being reset. Never raises."""
    if not configured():
        return
    try:
        age = _hours_since((await get_status()).get("checked_at"))
        if age is not None and age < settings.backup_interval_hours:
            return
        await run_backup(reason="scheduled")
    except BackupError as e:
        logger.warning("state_backup_failed", error=str(e))
    except Exception as e:  # noqa: BLE001
        logger.error("state_backup_crashed", error=type(e).__name__)


async def restore_latest() -> dict[str, int]:
    """Download, decrypt and restore the stored copy (used by boot_restore and the restore script)."""
    if not configured():
        raise BackupError("backup is not configured")
    blob = await download()
    if blob is None:
        raise BackupError("no stored backup found yet")
    snap = unseal(blob, settings.backup_passphrase or None)
    async with AsyncSessionLocal() as db:
        written = await restore_state(db, snap)
    await _set_status(hash=content_hash(snap), counts=counts(snap),
                      restored_at=datetime.now(timezone.utc).isoformat(),
                      restored_from=snap.get("exported_at"))
    return written


async def boot_restore(timeout: float = 90.0) -> None:
    """Restore only on an empty database, with both trading controls halted before scheduler startup."""
    if not (configured() and settings.backup_autorestore):
        return
    try:
        async with AsyncSessionLocal() as db:
            if not await is_empty(db):
                return
            for model in (Order, Position, Strategy, Backtest):
                if await db.scalar(select(1).select_from(model).limit(1)):
                    return
        await control.set_trading_enabled(False, reason="Database recovery: reconcile broker activity before resuming")
        await control.set_strategies_enabled(False)
    except Exception as exc:
        raise RuntimeError("Could not verify database state or halt trading for recovery") from exc
    try:
        logger.info("state_restore_start", reason="empty database")
        written = await asyncio.wait_for(restore_latest(), timeout)
        logger.info("state_restore_done", rows=sum(written.values()), tables=written)
    except BackupError as e:
        logger.warning("state_restore_skipped", error=str(e))
        await _set_status(restore_error=str(e), restore_error_at=datetime.now(timezone.utc).isoformat())
    except Exception as e:  # noqa: BLE001 — a failed restore must never stop the app from starting
        logger.error("state_restore_failed", error=type(e).__name__, detail=str(e)[:200])
