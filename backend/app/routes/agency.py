from datetime import date
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth.dependencies import require_roles
from app.database import get_db
from app.models.user import User
from app.models.profile import CreatorProfile, AgencyProfile
from app.models.campaign import Campaign
from app.models.content_post import ContentPost
from app.models.audience import AudienceRecord
from app.models.youtube_snapshot import YouTubeAnalyticsSnapshot
from app.schemas.campaign import CampaignCreate

router = APIRouter(prefix="/api/agency", tags=["Agency Dashboard"])


def campaign_to_dict(c):
    return {
        "id": c.id, "name": c.name, "platform": c.platform,
        "status": c.status, "reach": int(c.reach or 0),
        "engagement": int(c.engagement or 0),
        "spend": float(c.spend or 0), "conversions": int(c.conversions or 0),
        "revenue": float(c.revenue or 0), "description": c.description,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


@router.get("/dashboard")
def agency_dashboard(
    current_user: User = Depends(require_roles("agency")),
    db: Session = Depends(get_db),
):
    profile = db.query(AgencyProfile).filter(
        AgencyProfile.user_id == current_user.id
    ).first()

    creator_rows = (
        db.query(User, CreatorProfile)
        .outerjoin(CreatorProfile, CreatorProfile.user_id == User.id)
        .filter(User.role.has(name="creator"))
        .order_by(User.created_at.desc())
        .all()
    )
    creators = [{
        "id": u.id,
        "name": (p.display_name if p else None) or u.name,
        "email": u.email,
        "niche": p.niche if p else None,
        "location": p.location if p else None,
        "website_url": p.website_url if p else None,
        "status": "Active" if u.is_active else "Inactive",
        "created_at": u.created_at.isoformat() if u.created_at else None,
    } for u, p in creator_rows]

    campaigns = [
        campaign_to_dict(c) for c in
        db.query(Campaign).order_by(Campaign.created_at.desc()).all()
    ]

    # Latest available public YouTube snapshot per creator. No values are
    # fabricated for creators who have not connected a channel / snapshot.
    latest_dates = (
        db.query(
            YouTubeAnalyticsSnapshot.user_id.label("user_id"),
            func.max(YouTubeAnalyticsSnapshot.snapshot_date).label("latest_date"),
        )
        .group_by(YouTubeAnalyticsSnapshot.user_id)
        .subquery()
    )
    snapshots = (
        db.query(YouTubeAnalyticsSnapshot)
        .join(
            latest_dates,
            (YouTubeAnalyticsSnapshot.user_id == latest_dates.c.user_id)
            & (YouTubeAnalyticsSnapshot.snapshot_date == latest_dates.c.latest_date),
        )
        .all()
    )
    creator_ids = {c["id"] for c in creators}
    snapshots = [s for s in snapshots if s.user_id in creator_ids]
    followers_available = [int(s.subscriber_count) for s in snapshots if s.subscriber_count is not None]
    total_followers = sum(followers_available) if followers_available else None
    total_views = sum(int(s.total_channel_views or 0) for s in snapshots) if snapshots else None

    total_reach = sum(c["reach"] for c in campaigns)
    total_engagement = sum(c["engagement"] for c in campaigns)
    total_spend = sum(c["spend"] for c in campaigns)
    total_revenue = sum(c["revenue"] for c in campaigns)

    return {
        "data_mode": "database",
        "agency": {
            "name": profile.agency_name if profile and profile.agency_name else current_user.name,
            "description": profile.description if profile else None,
            "location": profile.location if profile else None,
            "website_url": profile.website_url if profile else None,
        },
        "stats": {
            "total_creators": len(creators),
            "active_creators": sum(1 for c in creators if c["status"] == "Active"),
            "total_campaigns": len(campaigns),
            "active_campaigns": sum(1 for c in campaigns if str(c["status"]).strip().lower() in ("active", "live")),
            "total_reach": total_reach,
            "total_engagement": total_engagement,
            "total_spend": round(total_spend, 2),
            "total_revenue": round(total_revenue, 2),
            "total_followers": total_followers,
            "total_views": total_views,
            "youtube_snapshot_creators": len(snapshots),
        },
        "creators": creators,
        "campaigns": campaigns,
        "content_posts_count": db.query(ContentPost).count(),
        "audience_records_count": db.query(AudienceRecord).count(),
    }


@router.post("/campaigns", status_code=status.HTTP_201_CREATED)
def create_agency_campaign(
    payload: CampaignCreate,
    current_user: User = Depends(require_roles("agency")),
    db: Session = Depends(get_db),
):
    campaign = Campaign(**payload.model_dump(), created_by=current_user.id)
    db.add(campaign)
    db.commit()
    db.refresh(campaign)
    return campaign_to_dict(campaign)


@router.put("/campaigns/{campaign_id}")
def update_agency_campaign(
    campaign_id: int,
    payload: CampaignCreate,
    current_user: User = Depends(require_roles("agency")),
    db: Session = Depends(get_db),
):
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    for key, value in payload.model_dump().items():
        setattr(campaign, key, value)
    db.commit()
    db.refresh(campaign)
    return campaign_to_dict(campaign)


@router.delete("/campaigns/{campaign_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_agency_campaign(
    campaign_id: int,
    current_user: User = Depends(require_roles("agency")),
    db: Session = Depends(get_db),
):
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    db.query(ContentPost).filter(ContentPost.campaign_id == campaign_id).update(
        {"campaign_id": None}, synchronize_session=False
    )
    db.delete(campaign)
    db.commit()
    return None


@router.get("/content")
def agency_content_library(
    current_user: User = Depends(require_roles("agency")),
    db: Session = Depends(get_db),
):
    """Return saved content-post records. No moderation state is implied."""
    rows = db.query(ContentPost).order_by(ContentPost.created_at.desc()).all()
    return [{
        "id": row.id, "title": row.title, "content_type": row.content_type,
        "platform": row.platform, "campaign_id": row.campaign_id,
        "created_by": row.created_by,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    } for row in rows]


@router.get("/reports")
def agency_reports(
    current_user: User = Depends(require_roles("agency")),
    db: Session = Depends(get_db),
):
    """Report totals derived from stored campaign rows, not platform APIs."""
    rows = db.query(Campaign).all()
    by_status, by_platform = {}, {}
    for row in rows:
        status_key = (row.status or "Unspecified").strip()
        platform_key = (row.platform or "Unspecified").strip()
        by_status[status_key] = by_status.get(status_key, 0) + 1
        by_platform[platform_key] = by_platform.get(platform_key, 0) + 1
    return {
        "source": "campaign database records",
        "campaign_count": len(rows),
        "reach": sum(int(r.reach or 0) for r in rows),
        "engagement": sum(int(r.engagement or 0) for r in rows),
        "spend": round(sum(float(r.spend or 0) for r in rows), 2),
        "recorded_revenue": round(sum(float(r.revenue or 0) for r in rows), 2),
        "by_status": by_status, "by_platform": by_platform,
    }
