import json
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy.exc import DataError, IntegrityError, StatementError
from sqlalchemy.orm import Session

from app.api.deps import PRIVATE, client_ip, current_user
from app.core.ratelimit import SlidingWindowLimiter
from app.db import get_db
from app.models import User
from app.services.audit import record_audit
from app.services.backup import RestoreError, account_is_empty, build_backup, restore_backup

router = APIRouter(prefix="/api/backup", tags=["backup"], dependencies=PRIVATE)

MAX_RESTORE_BYTES = 25 * 1024 * 1024


@lru_cache
def _restore_limiter() -> SlidingWindowLimiter:
    return SlidingWindowLimiter(max_events=20, window_seconds=3600)


class RestoreIn(BaseModel):
    replace: bool = False
    backup: dict[str, Any]


class RestoreOut(BaseModel):
    restored: dict[str, int]


class BackupStatus(BaseModel):
    account_is_empty: bool


@router.get("/export.json")
def export_backup(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """A complete copy of the signed-in user's own data, as a downloadable JSON file."""
    now = datetime.now(timezone.utc)
    data = build_backup(db, user, now)
    record_audit(db, "backup_created", user_id=user.id, ip=client_ip(request), entity_type="backup",
                 details=data["counts"])
    db.commit()
    return Response(
        json.dumps(data, ensure_ascii=False, indent=2), media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="xvortex-backup-{now.date().isoformat()}.json"'},
    )


@router.get("/status", response_model=BackupStatus)
def backup_status(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return BackupStatus(account_is_empty=account_is_empty(db, user))


@router.post("/restore", response_model=RestoreOut)
def restore(body: RestoreIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Puts a backup file's data into the signed-in user's own account. All or nothing."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_RESTORE_BYTES:
        raise HTTPException(413, "The backup file is too large.")
    if not _restore_limiter().try_record(str(user.id)):
        raise HTTPException(429, "Too many restore attempts. Try again later.")
    try:
        counts = restore_backup(db, user, body.backup, body.replace)
        record_audit(db, "backup_restored", user_id=user.id, ip=client_ip(request), entity_type="backup",
                     details={"replaced": body.replace, **counts})
        db.commit()
    except RestoreError as exc:
        db.rollback()
        raise HTTPException(exc.status, str(exc)) from None
    except (IntegrityError, DataError, StatementError):
        db.rollback()
        raise HTTPException(422, "The backup file contains values this app does not accept. Nothing was changed.") from None
    return RestoreOut(restored=counts)
