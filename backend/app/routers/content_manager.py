from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.models import ContentMetric, ContentPost, CreatorProfile, SocialAccount, User

router = APIRouter(prefix="/content-manager", tags=["Content manager"])


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _status_for(published_at: datetime | None, now: datetime) -> str:
    if published_at is None:
        return "no_timestamp"
    return "scheduled" if _as_utc(published_at) > now else "published"


@router.get("")
def content_manager(
    status: str | None = Query(default=None, max_length=20),
    platform: str | None = Query(default=None, max_length=30),
    search: str | None = Query(default=None, max_length=120),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    """Creator content manager: publish status plus stored performance.

    ``status`` is derived strictly from the stored publish timestamp:
    ``published`` (in the past), ``scheduled`` (future), or ``no_timestamp``.
    CreatorIQ cannot publish or reschedule posts on any provider, so no write
    endpoint exists; this view reports state only.
    """
    profile = db.query(CreatorProfile).filter_by(user_id=user.id).first()

    if profile is None:
        raise HTTPException(status_code=404, detail="Creator profile not found.")

    if status not in (None, "published", "scheduled", "no_timestamp"):
        raise HTTPException(status_code=422, detail="Unknown status filter.")

    query = (
        db.query(ContentPost, SocialAccount)
        .join(SocialAccount, ContentPost.social_account_id == SocialAccount.id)
        .filter(SocialAccount.creator_profile_id == profile.id)
    )

    if platform:
        query = query.filter(SocialAccount.platform.ilike(platform.strip()))

    if search:
        query = query.filter(ContentPost.title.ilike(f"%{search.strip()}%"))

    rows = query.order_by(ContentPost.published_at.desc().nullslast()).all()

    now = datetime.now(timezone.utc)
    counts = {"published": 0, "scheduled": 0, "no_timestamp": 0}
    result = []
    post_ids = []

    for post, account in rows:
        post_status = _status_for(post.published_at, now)
        counts[post_status] += 1
        post_ids.append(post.id)
        result.append({
            "id": post.id,
            "title": post.title,
            "platform": account.platform,
            "handle": account.handle,
            "content_type": post.content_type,
            "post_url": post.post_url,
            "published_at": post.published_at.isoformat() if post.published_at else None,
            "status": post_status,
            "source": "live" if account.is_connected else "demo",
        })

    totals: dict[int, dict[str, float]] = {}
    if post_ids:
        for metric in (
            db.query(ContentMetric)
            .filter(ContentMetric.content_post_id.in_(post_ids))
            .all()
        ):
            available = set(metric.metrics_available or [])
            bucket = totals.setdefault(metric.content_post_id, {})

            if "views" in available:
                bucket["views"] = bucket.get("views", 0) + int(metric.views or 0)

            if "engagement_rate" in available and metric.engagement_rate:
                bucket["engagement_rate"] = float(metric.engagement_rate)

    for item in result:
        bucket = totals.get(item["id"], {})
        item["views_total"] = bucket.get("views")
        item["engagement_rate"] = bucket.get("engagement_rate")

    if status:
        result = [item for item in result if item["status"] == status]

    return {
        "counts": counts,
        "posts": result,
        "note": (
            "Status is derived from each post's stored publish timestamp. "
            "CreatorIQ reports state only; publishing and rescheduling remain "
            "native platform actions."
        ),
    }
