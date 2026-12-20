from datetime import datetime, timezone

from fastapi import Request
from pymongo.database import Database


def record_audit(
    db: Database,
    action: str,
    actor_id: str,
    org_id: str | None,
    request: Request,
    target_id: str | None = None,
) -> None:
    db.audit_logs.insert_one(
        {
            "action": action,
            "actor_id": actor_id,
            "org_id": org_id,
            "target_id": target_id,
            "ip": request.client.host if request.client else None,
            "created_at": datetime.now(timezone.utc),
        }
    )