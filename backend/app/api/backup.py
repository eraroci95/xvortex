import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import PRIVATE, client_ip, current_user
from app.db import get_db
from app.models import User
from app.services.audit import record_audit
from app.services.backup import build_backup

router = APIRouter(prefix="/api/backup", tags=["backup"], dependencies=PRIVATE)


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
