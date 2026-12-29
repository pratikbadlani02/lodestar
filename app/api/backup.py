"""Admin endpoints for the durable state copy (see services/backup.py). All admin-only."""
import gzip
import json

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.security import require_admin
from app.services import backup
from app.services.audit import audit

router = APIRouter(prefix="/admin/backup", tags=["Backup"])


@router.get("/status")
async def backup_status(_admin: str = Depends(require_admin)) -> dict:
    """Whether backups are configured, when the last one ran, what it holds and any warning."""
    return await backup.get_status()


@router.post("/run")
async def backup_run(
    force: bool = Query(default=False, description="Upload even if nothing changed or the snapshot shrank a lot"),
    db: AsyncSession = Depends(get_db),
    admin: str = Depends(require_admin),
) -> dict:
    try:
        out = await backup.run_backup(force=force, reason="manual")
    except backup.BackupError as e:
        raise HTTPException(status_code=502, detail=str(e))
    await audit(db, admin, "backup.run", details={"uploaded": out.get("uploaded"), "force": force})
    return out


@router.get("/download")
async def backup_download(
    db: AsyncSession = Depends(get_db),
    admin: str = Depends(require_admin),
) -> Response:
    """The current state as a JSON file (no password hashes or API keys), for keeping a copy by hand."""
    snap = await backup.export_state(db)
    await audit(db, admin, "backup.download")
    return Response(
        content=json.dumps(snap, default=str),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="lodestar-state.json"'},
    )
