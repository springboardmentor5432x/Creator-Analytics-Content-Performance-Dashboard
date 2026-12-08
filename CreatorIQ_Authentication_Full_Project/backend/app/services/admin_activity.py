
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models import AdminActivityLog


def log_activity(
    db: Session,
    action: str,
    *,
    actor_id=None,
    actor_name: str | None = None,
    target_type: str | None = None,
    target_id=None,
    target_name: str | None = None,
    details: str | None = None,
    ip_address: str | None = None,
) -> AdminActivityLog:
    """Append an immutable admin activity log record."""
    log = AdminActivityLog(
        actor_id=actor_id,
        actor_name=actor_name,
        action=action,
        target_type=target_type,
        target_id=target_id,
        target_name=target_name,
        details=details,
        ip_address=ip_address,
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return log


def utc_now() -> datetime:
    return datetime.now(timezone.utc)
