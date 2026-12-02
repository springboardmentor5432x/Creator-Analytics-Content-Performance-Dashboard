from datetime import datetime, timedelta
from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth.dependencies import require_roles
from app.database import get_db
from app.models.user import User
from app.models.role import Role
from app.models.campaign import Campaign
from app.models.content_post import ContentPost
from app.models.audience import AudienceRecord
from app.core.config import settings

router = APIRouter(prefix="/api/admin", tags=["Administrator Dashboard"])


@router.get("/dashboard")
def admin_dashboard(
    current_user: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    total_users = db.query(User).count()
    active_users = db.query(User).filter(User.is_active.is_(True)).count()
    role_rows = (
        db.query(Role.name, func.count(User.id))
        .outerjoin(User, User.role_id == Role.id)
        .group_by(Role.name)
        .all()
    )
    role_counts = {name: int(count) for name, count in role_rows}

    recent_rows = db.query(User).order_by(User.created_at.desc()).all()
    users = [{
        "id": u.id, "name": u.name, "email": u.email,
        "role": u.role.name if u.role else "unknown",
        "is_active": bool(u.is_active),
        "created_at": u.created_at.isoformat() if u.created_at else None,
        "last_login": u.last_login.isoformat() if u.last_login else None,
    } for u in recent_rows]

    # Eight real weekly registration buckets, including zero-count weeks.
    today = datetime.utcnow().date()
    this_monday = today - timedelta(days=today.weekday())
    growth = []
    for offset in range(7, -1, -1):
        start = this_monday - timedelta(weeks=offset)
        end = start + timedelta(days=7)
        rows = (
            db.query(Role.name, func.count(User.id))
            .join(User, User.role_id == Role.id)
            .filter(User.created_at >= datetime.combine(start, datetime.min.time()))
            .filter(User.created_at < datetime.combine(end, datetime.min.time()))
            .group_by(Role.name)
            .all()
        )
        counts = {role: int(count) for role, count in rows}
        growth.append({
            "label": start.strftime("%d %b"),
            "creator": counts.get("creator", 0),
            "agency": counts.get("agency", 0),
            "marketing_team": counts.get("marketing_team", 0),
            "total": sum(counts.values()),
        })

    platform_rows = (
        db.query(Campaign.platform, func.count(Campaign.id))
        .group_by(Campaign.platform)
        .order_by(func.count(Campaign.id).desc())
        .all()
    )
    platform_usage = [
        {"platform": platform or "Unspecified", "count": int(count)}
        for platform, count in platform_rows
    ]

    events = []
    for u in db.query(User).order_by(User.created_at.desc()).limit(10).all():
        if u.created_at:
            events.append({
                "id": f"user-{u.id}", "title": f"New {u.role.name if u.role else 'user'} account: {u.name}",
                "created_at": u.created_at.isoformat(), "icon": "♙", "tone": "activity-purple",
            })
    for c in db.query(Campaign).order_by(Campaign.created_at.desc()).limit(10).all():
        if c.created_at:
            events.append({
                "id": f"campaign-{c.id}", "title": f"Campaign created: {c.name}",
                "created_at": c.created_at.isoformat(), "icon": "◈", "tone": "activity-blue",
            })
    for p in db.query(ContentPost).order_by(ContentPost.created_at.desc()).limit(10).all():
        if p.created_at:
            events.append({
                "id": f"post-{p.id}", "title": f"Content post created: {p.title}",
                "created_at": p.created_at.isoformat(), "icon": "▤", "tone": "activity-pink",
            })
    events.sort(key=lambda item: item["created_at"], reverse=True)

    return {
        "data_mode": "database",
        "stats": {
            "total_users": total_users,
            "active_users": active_users,
            "inactive_users": total_users - active_users,
            "creators": role_counts.get("creator", 0),
            "agencies": role_counts.get("agency", 0),
            "marketing_team": role_counts.get("marketing_team", 0),
            "administrators": role_counts.get("administrator", 0),
            "total_campaigns": db.query(Campaign).count(),
            "total_content_posts": db.query(ContentPost).count(),
            "total_audience_records": db.query(AudienceRecord).count(),
        },
        "role_counts": role_counts,
        "recent_users": users,
        "user_growth": growth,
        "platform_usage": platform_usage,
        "recent_activity": events[:12],
    }


@router.patch("/users/{user_id}/status")
def update_user_status(
    user_id: int,
    payload: dict = Body(...),
    current_user: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    if "is_active" not in payload or not isinstance(payload["is_active"], bool):
        raise HTTPException(status_code=422, detail="is_active must be true or false")
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if target.id == current_user.id and payload["is_active"] is False:
        raise HTTPException(status_code=400, detail="You cannot deactivate your own account")
    target.is_active = payload["is_active"]
    db.commit()
    db.refresh(target)
    return {"id": target.id, "is_active": bool(target.is_active)}


@router.get("/content")
def admin_content_monitoring(
    current_user: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    """List saved posts for monitoring; this schema has no moderation status."""
    rows = db.query(ContentPost).order_by(ContentPost.created_at.desc()).all()
    return [{
        "id": row.id, "title": row.title, "content_type": row.content_type,
        "platform": row.platform, "campaign_id": row.campaign_id,
        "created_by": row.created_by,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    } for row in rows]


@router.get("/integrations")
def admin_integrations(
    current_user: User = Depends(require_roles("administrator")),
):
    """Expose configured/not-configured state only; never expose credentials."""
    return [
        {"platform": "YouTube", "configured": bool(settings.YOUTUBE_API_KEY), "mode": "YouTube Data API key" if settings.YOUTUBE_API_KEY else "Not configured"},
        {"platform": "Instagram", "configured": bool(settings.INSTAGRAM_CLIENT_ID and settings.INSTAGRAM_CLIENT_SECRET), "mode": "OAuth credentials configured" if settings.INSTAGRAM_CLIENT_ID and settings.INSTAGRAM_CLIENT_SECRET else "Not configured"},
        {"platform": "TikTok", "configured": False, "mode": "Not configured"},
        {"platform": "Facebook", "configured": False, "mode": "Not configured"},
        {"platform": "X", "configured": False, "mode": "Not configured"},
        {"platform": "LinkedIn", "configured": False, "mode": "Not configured"},
    ]


@router.get("/reports")
def admin_system_report(
    current_user: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    total_users = db.query(User).count()
    active_users = db.query(User).filter(User.is_active.is_(True)).count()
    return {
        "source": "application database",
        "total_users": total_users, "active_users": active_users,
        "inactive_users": total_users - active_users,
        "total_campaigns": db.query(Campaign).count(),
        "total_content_posts": db.query(ContentPost).count(),
        "total_audience_records": db.query(AudienceRecord).count(),
        "role_counts": {name: int(count) for name, count in db.query(Role.name, func.count(User.id)).outerjoin(User, User.role_id == Role.id).group_by(Role.name).all()},
    }
