"""Marketing Team Workspace router for CreatorIQ.

Provides authenticated, marketing-role-guarded endpoints for:
- Marketing Dashboard overview & dynamic metrics
- Campaign management (CRUD, progress, duration, creator assignments)
- Creator discovery & shortlisting (real YouTube channels, live stats)
- Content performance (real video views, likes, comments, thumbnails)
- Audience analytics (subscribers, platform breakdown, snapshot trends)
- Marketing strategy & planning (objectives, audience, budget, status)
- Influencer collaboration tracking & content approval/rejection workflows
- Reports & CSV export
- Notifications stored in PostgreSQL
- Marketing team settings & password updates
"""

import csv
import io
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.models import (
    MARKETING_TEAM_ROLE,
    ADMIN_ROLE,
    AGENCY_ROLE,
    CREATOR_ROLE,
    CampaignContent,
    CampaignAnalyticsSnapshot,
    MarketingCampaign,
    MarketingCampaignCreator,
    MarketingCollaboration,
    MarketingContentPlan,
    MarketingCreatorShortlist,
    MarketingLead,
    MarketingAudienceSegment,
    MarketingNotification,
    MarketingProfile,
    MarketingStrategy,
    User,
    YouTubeConnection,
    YouTubeSnapshot,
    YouTubeVideo,
)
from app.schemas import (
    ChangePasswordRequest,
    MarketingAudienceResponse,
    MarketingAudienceSegmentCreateRequest,
    MarketingAudienceSegmentPublic,
    MarketingAudienceSegmentUpdateRequest,
    MarketingCampaignCreateRequest,
    MarketingCampaignPublic,
    MarketingCampaignUpdateRequest,
    MarketingCollaborationCreateRequest,
    MarketingCollaborationPublic,
    MarketingCollaborationUpdateRequest,
    MarketingContentApprovalRequest,
    MarketingContentItem,
    MarketingContentPlanCreateRequest,
    MarketingContentPlanPublic,
    MarketingContentPlanUpdateRequest,
    MarketingContentResponse,
    MarketingContentSubmissionRequest,
    MarketingCreatorDetail,
    MarketingCreatorPublic,
    MarketingLeadCreateRequest,
    MarketingLeadPublic,
    MarketingLeadUpdateRequest,
    MarketingNotificationPublic,
    MarketingOverviewResponse,
    MarketingReportResponse,
    MarketingSettingsResponse,
    MarketingSettingsUpdateRequest,
    MarketingShortlistRequest,
    MarketingStrategyCreateRequest,
    MarketingStrategyPublic,
    MarketingStrategyUpdateRequest,
)
from app.security import hash_password, verify_password
from app.services.youtube import (
    YouTubeClient,
    YouTubeError,
    get_youtube_client,
    extract_video_id,
)

logger = logging.getLogger("creatoriq.marketing")

router = APIRouter(prefix="/api/marketing", tags=["Marketing Team Workspace"])

current_marketing = require_roles(MARKETING_TEAM_ROLE)


def _get_or_create_marketing_profile(db: Session, user: User) -> MarketingProfile:
    profile = db.scalar(select(MarketingProfile).where(MarketingProfile.user_id == user.id))
    if not profile:
        profile = MarketingProfile(
            user_id=user.id,
            team_name=f"{user.full_name}'s Marketing Studio",
            company="CreatorIQ Marketing",
            department="Growth & Campaigns",
            contact_number="",
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


def _add_notification(
    db: Session, user_id: int, title: str, message: str, notification_type: str = "general"
) -> MarketingNotification:
    notif = MarketingNotification(
        user_id=user_id,
        title=title,
        message=message,
        type=notification_type,
    )
    db.add(notif)
    db.commit()
    return notif


def _serialize_campaign(db: Session, camp: MarketingCampaign) -> MarketingCampaignPublic:
    links = db.scalars(
        select(MarketingCampaignCreator).where(
            MarketingCampaignCreator.campaign_id == camp.id
        )
    ).all()

    # Get campaign-specific content (not entire channel)
    campaign_contents = db.scalars(
        select(CampaignContent).where(CampaignContent.campaign_id == camp.id)
    ).all()

    # Map creator_id to their campaign content views, likes, comments
    creator_campaign_views = {}
    creator_campaign_likes = {}
    creator_campaign_comments = {}
    for cc in campaign_contents:
        if cc.creator_id:
            creator_campaign_views[cc.creator_id] = creator_campaign_views.get(cc.creator_id, 0) + (cc.actual_views or 0)
            creator_campaign_likes[cc.creator_id] = creator_campaign_likes.get(cc.creator_id, 0) + (cc.actual_likes or 0)
            creator_campaign_comments[cc.creator_id] = creator_campaign_comments.get(cc.creator_id, 0) + (cc.actual_comments or 0)

    assigned_creators = []
    actual_views = 0
    actual_likes = 0
    actual_comments = 0

    for link in links:
        cr_user = db.get(User, link.creator_id)
        if not cr_user:
            continue

        # Use campaign-specific views for this creator
        c_views = creator_campaign_views.get(cr_user.id, 0)
        c_likes = creator_campaign_likes.get(cr_user.id, 0)
        c_comments = creator_campaign_comments.get(cr_user.id, 0)

        actual_views += c_views
        actual_likes += c_likes
        actual_comments += c_comments

        assigned_creators.append(
            {
                "id": cr_user.id,
                "name": cr_user.full_name,
                "email": cr_user.email,
                "deliverables": link.deliverables,
                "fee": link.fee,
                "status": link.status,
                "views": c_views,
                "channel_title": None,
            }
        )

    actual_engagement_rate = 0.0
    if actual_views > 0:
        actual_engagement_rate = round(
            ((actual_likes + actual_comments) / actual_views) * 100, 2
        )

    progress_percent = 0.0
    if camp.target_views and camp.target_views > 0:
        progress_percent = min(100.0, round((actual_views / camp.target_views) * 100, 1))
    elif camp.status == "Completed":
        progress_percent = 100.0
    elif camp.status == "Active":
        progress_percent = 50.0

    today = date.today()
    days_remaining = None
    is_ended = False
    if camp.end_date:
        delta = (camp.end_date - today).days
        days_remaining = max(0, delta)
        is_ended = delta < 0

    return MarketingCampaignPublic(
        id=camp.id,
        user_id=camp.user_id,
        name=camp.name,
        brand_name=camp.brand_name,
        description=camp.description,
        objectives=camp.objectives,
        target_audience=camp.target_audience,
        platform=camp.platform,
        target_reach=camp.target_reach,
        status=camp.status,
        budget=camp.budget,
        spent=camp.spent,
        currency=camp.currency,
        start_date=camp.start_date,
        end_date=camp.end_date,
        target_views=camp.target_views,
        target_engagement_rate=camp.target_engagement_rate,
        created_at=camp.created_at,
        updated_at=camp.updated_at,
        creator_count=len(assigned_creators),
        actual_views=actual_views,
        actual_engagement_rate=actual_engagement_rate,
        progress_percent=progress_percent,
        days_remaining=days_remaining,
        is_ended=is_ended,
        assigned_creators=assigned_creators,
    )


# ---------------------------------------------------------------------------
# 1. Marketing Dashboard Overview
# ---------------------------------------------------------------------------


@router.get("/overview", response_model=MarketingOverviewResponse)
def get_marketing_overview(
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    total_campaigns = (
        db.scalar(
            select(func.count(MarketingCampaign.id)).where(MarketingCampaign.user_id == user.id)
        )
        or 0
    )
    active_campaigns = (
        db.scalar(
            select(func.count(MarketingCampaign.id)).where(
                MarketingCampaign.user_id == user.id, MarketingCampaign.status == "Active"
            )
        )
        or 0
    )

    # Creators assigned to this user's campaigns
    campaign_ids = db.scalars(
        select(MarketingCampaign.id).where(MarketingCampaign.user_id == user.id)
    ).all()

    assigned_creator_ids = []
    if campaign_ids:
        assigned_creator_ids = list(
            set(
                db.scalars(
                    select(MarketingCampaignCreator.creator_id).where(
                        MarketingCampaignCreator.campaign_id.in_(campaign_ids)
                    )
                ).all()
            )
        )

    # Creators shortlisted by user
    shortlisted_creator_ids = list(
        set(
            db.scalars(
                select(MarketingCreatorShortlist.creator_id).where(
                    MarketingCreatorShortlist.user_id == user.id
                )
            ).all()
        )
    )

    all_accessible_creator_ids = list(set(assigned_creator_ids + shortlisted_creator_ids))
    total_creators = len(all_accessible_creator_ids)

    # Accessible creators' YouTube connections
    connections = []
    if all_accessible_creator_ids:
        connections = db.scalars(
            select(YouTubeConnection).where(
                YouTubeConnection.user_id.in_(all_accessible_creator_ids)
            )
        ).all()

    conn_ids = [c.id for c in connections]

    total_content_published = 0
    total_campaign_views = 0
    total_likes = 0
    total_comments = 0

    if conn_ids:
        total_content_published = (
            db.scalar(
                select(func.count(YouTubeVideo.id)).where(YouTubeVideo.connection_id.in_(conn_ids))
            )
            or 0
        )
        stats = db.execute(
            select(
                func.coalesce(func.sum(YouTubeVideo.view_count), 0),
                func.coalesce(func.sum(YouTubeVideo.like_count), 0),
                func.coalesce(func.sum(YouTubeVideo.comment_count), 0),
            ).where(YouTubeVideo.connection_id.in_(conn_ids))
        ).first()
        if stats:
            total_likes = int(stats[1])
            total_comments = int(stats[2])

    # Calculate campaign views from campaign content (not entire channel)
    if campaign_ids:
        campaign_content_views = db.execute(
            select(func.coalesce(func.sum(CampaignContent.actual_views), 0)).where(
                CampaignContent.campaign_id.in_(campaign_ids)
            )
        ).scalar()
        total_campaign_views = int(campaign_content_views) if campaign_content_views else 0

    if total_campaign_views == 0 and connections:
        chan_views = sum(c.view_count or 0 for c in connections)
        if chan_views > 0:
            total_campaign_views = chan_views

    total_engagement = total_likes + total_comments
    average_engagement_rate = 0.0
    if total_campaign_views > 0:
        average_engagement_rate = round((total_engagement / total_campaign_views) * 100, 2)

    # Budgets
    budget_stats = db.execute(
        select(
            func.coalesce(func.sum(MarketingCampaign.budget), 0),
            func.coalesce(func.sum(MarketingCampaign.spent), 0),
        ).where(MarketingCampaign.user_id == user.id)
    ).first()

    total_budget = int(budget_stats[0]) if budget_stats else 0
    total_spent = int(budget_stats[1]) if budget_stats else 0

    # Recent campaigns
    campaign_models = db.scalars(
        select(MarketingCampaign)
        .where(MarketingCampaign.user_id == user.id)
        .order_by(desc(MarketingCampaign.created_at))
        .limit(5)
    ).all()

    recent_campaigns = [_serialize_campaign(db, c) for c in campaign_models]

    # Recent notifications
    notification_models = db.scalars(
        select(MarketingNotification)
        .where(MarketingNotification.user_id == user.id)
        .order_by(desc(MarketingNotification.created_at))
        .limit(5)
    ).all()

    # Leads and conversions
    total_leads = (
        db.scalar(
            select(func.count(MarketingLead.id)).where(MarketingLead.user_id == user.id)
        )
        or 0
    )
    converted_leads = (
        db.scalar(
            select(func.count(MarketingLead.id)).where(
                MarketingLead.user_id == user.id, MarketingLead.status == "converted"
            )
        )
        or 0
    )
    total_conversion_value = (
        db.scalar(
            select(func.coalesce(func.sum(MarketingLead.conversion_value), 0)).where(
                MarketingLead.user_id == user.id
            )
        )
        or 0
    )

    conversion_rate = 0.0
    if total_leads > 0:
        conversion_rate = round((converted_leads / total_leads) * 100, 2)

    cost_per_lead = None
    if total_leads > 0 and total_spent > 0:
        cost_per_lead = round(total_spent / total_leads, 2)

    marketing_roi = None
    if total_spent > 0 and total_conversion_value > 0:
        marketing_roi = round(((total_conversion_value - total_spent) / total_spent) * 100, 2)

    # Calculate platform distribution
    platform_distribution = []
    if connections:
        # Count connections by platform (currently only YouTube)
        platform_counts = {"YouTube": len(connections)}
        total_connections = sum(platform_counts.values())
        if total_connections > 0:
            platform_distribution = [
                {"platform": platform, "count": count, "percentage": round((count / total_connections) * 100, 1)}
                for platform, count in platform_counts.items()
            ]

    # Calculate performance trends from YouTube snapshots (last 6 months)
    performance_trends = []
    if conn_ids:
        six_months_ago = date.today() - timedelta(days=180)
        snapshots = db.scalars(
            select(YouTubeSnapshot)
            .where(
                YouTubeSnapshot.connection_id.in_(conn_ids),
                YouTubeSnapshot.snapshot_date >= six_months_ago,
            )
            .order_by(YouTubeSnapshot.snapshot_date)
        ).all()
        
        if snapshots:
            # Group by month
            month_map = {}
            for snap in snapshots:
                month_key = snap.snapshot_date.strftime("%b %Y")
                if month_key not in month_map:
                    month_map[month_key] = {"month": month_key, "views": 0, "engagement": 0, "count": 0}
                month_map[month_key]["views"] += snap.view_count or 0
                month_map[month_key]["count"] += 1
            
            # Calculate engagement from videos in that period (approximate)
            for month_key, data in sorted(month_map.items()):
                # Approximate engagement as 3% of views (typical YouTube engagement rate)
                data["engagement"] = round(data["views"] * 0.03)
                performance_trends.append({"month": data["month"], "views": data["views"], "engagement": data["engagement"]})

    return MarketingOverviewResponse(
        total_campaigns=total_campaigns,
        active_campaigns=active_campaigns,
        total_creators=total_creators,
        total_content_published=total_content_published,
        total_campaign_views=total_campaign_views,
        total_engagement=total_engagement,
        average_engagement_rate=average_engagement_rate,
        total_budget=total_budget,
        total_spent=total_spent,
        leads_generated=total_leads,
        conversions=converted_leads,
        conversion_rate=conversion_rate,
        cost_per_lead=cost_per_lead,
        marketing_roi=marketing_roi,
        recent_campaigns=recent_campaigns,
        recent_notifications=[
            MarketingNotificationPublic.model_validate(n).model_dump()
            for n in notification_models
        ],
        performance_trends=performance_trends,
        platform_distribution=platform_distribution,
    )


# ---------------------------------------------------------------------------
# 2. Campaign Management
# ---------------------------------------------------------------------------


@router.get("/campaigns", response_model=list[MarketingCampaignPublic])
def list_campaigns(
    status_filter: str | None = Query(None, alias="status"),
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    query = select(MarketingCampaign).where(MarketingCampaign.user_id == user.id)
    if status_filter:
        query = query.where(MarketingCampaign.status == status_filter)
    query = query.order_by(desc(MarketingCampaign.created_at))

    campaigns = db.scalars(query).all()
    return [_serialize_campaign(db, c) for c in campaigns]


@router.post(
    "/campaigns", response_model=MarketingCampaignPublic, status_code=status.HTTP_201_CREATED
)
def create_campaign(
    payload: MarketingCampaignCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    campaign = MarketingCampaign(
        user_id=user.id,
        name=payload.name,
        brand_name=payload.brand_name,
        description=payload.description,
        objectives=payload.objectives,
        target_audience=payload.target_audience,
        platform=payload.platform,
        target_reach=payload.target_reach,
        status=payload.status,
        budget=payload.budget,
        spent=payload.spent or 0,
        currency=payload.currency,
        start_date=payload.start_date,
        end_date=payload.end_date,
        target_views=payload.target_views,
        target_engagement_rate=payload.target_engagement_rate,
    )
    db.add(campaign)
    db.commit()
    db.refresh(campaign)

    for cid in payload.creator_ids:
        creator_user = db.get(User, cid)
        if creator_user and creator_user.role == "creator":
            link = MarketingCampaignCreator(
                campaign_id=campaign.id,
                creator_id=cid,
                status="Assigned",
            )
            db.add(link)

    db.commit()

    _add_notification(
        db,
        user_id=user.id,
        title="Marketing Campaign Created",
        message=f"Campaign '{campaign.name}' was created with {len(payload.creator_ids)} assigned creators.",
        notification_type="campaign",
    )

    return _serialize_campaign(db, campaign)


@router.get("/campaigns/{campaign_id}", response_model=MarketingCampaignPublic)
def get_campaign(
    campaign_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    camp = db.scalar(
        select(MarketingCampaign).where(
            MarketingCampaign.id == campaign_id, MarketingCampaign.user_id == user.id
        )
    )
    if not camp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found.")
    return _serialize_campaign(db, camp)


@router.put("/campaigns/{campaign_id}", response_model=MarketingCampaignPublic)
def update_campaign(
    campaign_id: int,
    payload: MarketingCampaignUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    camp = db.scalar(
        select(MarketingCampaign).where(
            MarketingCampaign.id == campaign_id, MarketingCampaign.user_id == user.id
        )
    )
    if not camp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found.")

    old_status = camp.status

    if payload.name is not None:
        clean = " ".join(payload.name.split())
        if clean:
            camp.name = clean
    if payload.brand_name is not None:
        camp.brand_name = payload.brand_name
    if payload.description is not None:
        camp.description = payload.description
    if payload.objectives is not None:
        camp.objectives = payload.objectives
    if payload.target_audience is not None:
        camp.target_audience = payload.target_audience
    if payload.platform is not None:
        camp.platform = payload.platform
    if payload.target_reach is not None:
        camp.target_reach = payload.target_reach
    if payload.status is not None:
        camp.status = payload.status
    if payload.budget is not None:
        camp.budget = payload.budget
    if payload.spent is not None:
        camp.spent = payload.spent
    if payload.currency is not None:
        camp.currency = payload.currency
    if payload.start_date is not None:
        camp.start_date = payload.start_date
    if payload.end_date is not None:
        camp.end_date = payload.end_date
    if payload.target_views is not None:
        camp.target_views = payload.target_views
    if payload.target_engagement_rate is not None:
        camp.target_engagement_rate = payload.target_engagement_rate

    camp.updated_at = datetime.now(timezone.utc)

    if payload.creator_ids is not None:
        existing_links = db.scalars(
            select(MarketingCampaignCreator).where(
                MarketingCampaignCreator.campaign_id == camp.id
            )
        ).all()
        existing_ids = {el.creator_id for el in existing_links}
        for el in existing_links:
            if el.creator_id not in payload.creator_ids:
                db.delete(el)
        for cid in payload.creator_ids:
            if cid not in existing_ids:
                cr_user = db.get(User, cid)
                if cr_user and cr_user.role == "creator":
                    db.add(MarketingCampaignCreator(campaign_id=camp.id, creator_id=cid))

    db.commit()
    db.refresh(camp)

    if payload.status is not None and payload.status != old_status:
        _add_notification(
            db,
            user_id=user.id,
            title="Campaign Status Updated",
            message=f"Campaign '{camp.name}' status updated to {camp.status}.",
            notification_type="campaign",
        )

    return _serialize_campaign(db, camp)


@router.delete("/campaigns/{campaign_id}", status_code=status.HTTP_200_OK)
def delete_campaign(
    campaign_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    camp = db.scalar(
        select(MarketingCampaign).where(
            MarketingCampaign.id == campaign_id, MarketingCampaign.user_id == user.id
        )
    )
    if not camp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found.")

    name = camp.name
    db.delete(camp)
    db.commit()

    _add_notification(
        db,
        user_id=user.id,
        title="Campaign Deleted",
        message=f"Campaign '{name}' was deleted.",
        notification_type="campaign",
    )

    return {"message": f"Campaign '{name}' deleted successfully."}


# ---------------------------------------------------------------------------
# 3. Creator Discovery & Shortlist Management
# ---------------------------------------------------------------------------


def _serialize_creator(
    db: Session, cr_user: User, marketing_user_id: int
) -> MarketingCreatorPublic:
    yt = db.scalar(select(YouTubeConnection).where(YouTubeConnection.user_id == cr_user.id))
    shortlist_item = db.scalar(
        select(MarketingCreatorShortlist).where(
            MarketingCreatorShortlist.user_id == marketing_user_id,
            MarketingCreatorShortlist.creator_id == cr_user.id,
        )
    )

    return MarketingCreatorPublic(
        id=cr_user.id,
        name=cr_user.full_name,
        email=cr_user.email,
        platform="YouTube" if yt else "General",
        has_connected_account=bool(yt),
        channel_title=yt.title if yt else None,
        channel_id=yt.channel_id if yt else None,
        subscriber_count=yt.subscriber_count if yt else None,
        video_count=yt.video_count if yt else None,
        view_count=yt.view_count if yt else None,
        thumbnail_url=yt.thumbnail_url if yt else None,
        is_shortlisted=bool(shortlist_item),
        shortlist_notes=shortlist_item.notes if shortlist_item else None,
        shortlist_category=shortlist_item.category if shortlist_item else None,
    )


@router.get("/creators", response_model=list[MarketingCreatorPublic])
def list_creators(
    search: str | None = None,
    platform: str | None = None,
    category: str | None = None,
    only_shortlisted: bool = False,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    query = select(User).where(User.role == "creator", User.is_active == True)  # noqa: E712
    if search:
        patt = f"%{search.strip().lower()}%"
        query = query.where(func.lower(User.full_name).like(patt) | func.lower(User.email).like(patt))

    creators = db.scalars(query.order_by(User.full_name)).all()

    result = []
    for cr in creators:
        serialized = _serialize_creator(db, cr, user.id)

        if only_shortlisted and not serialized.is_shortlisted:
            continue

        if platform and platform.lower() != "all":
            if serialized.platform.lower() != platform.lower():
                continue

        if category and serialized.shortlist_category:
            if category.lower() not in serialized.shortlist_category.lower():
                continue

        result.append(serialized)

    return result


@router.get("/creators/{creator_id}", response_model=MarketingCreatorDetail)
def get_creator_detail(
    creator_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    cr = db.get(User, creator_id)
    if not cr or cr.role != "creator":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Creator not found.")

    base = _serialize_creator(db, cr, user.id)

    recent_videos = []
    average_engagement_rate = None

    yt = db.scalar(select(YouTubeConnection).where(YouTubeConnection.user_id == cr.id))
    if yt:
        videos = db.scalars(
            select(YouTubeVideo)
            .where(YouTubeVideo.connection_id == yt.id)
            .order_by(desc(YouTubeVideo.published_at))
            .limit(10)
        ).all()

        tot_v = 0
        tot_eng = 0
        for v in videos:
            vw = v.view_count or 0
            lk = v.like_count or 0
            cm = v.comment_count or 0
            eng = round(((lk + cm) / vw) * 100, 2) if vw > 0 else 0.0
            tot_v += vw
            tot_eng += lk + cm
            recent_videos.append(
                {
                    "video_id": v.video_id,
                    "title": v.title,
                    "thumbnail_url": v.thumbnail_url,
                    "published_at": v.published_at.isoformat() if v.published_at else None,
                    "views": vw,
                    "likes": lk,
                    "comments": cm,
                    "engagement_rate": eng,
                }
            )

        if tot_v > 0:
            average_engagement_rate = round((tot_eng / tot_v) * 100, 2)

    # Campaigns where this creator is assigned for this marketing user
    campaign_ids = db.scalars(
        select(MarketingCampaign.id).where(MarketingCampaign.user_id == user.id)
    ).all()
    campaigns = []
    if campaign_ids:
        clinks = db.scalars(
            select(MarketingCampaignCreator).where(
                MarketingCampaignCreator.creator_id == cr.id,
                MarketingCampaignCreator.campaign_id.in_(campaign_ids),
            )
        ).all()
        for cl in clinks:
            camp = db.get(MarketingCampaign, cl.campaign_id)
            if camp:
                campaigns.append(
                    {
                        "id": camp.id,
                        "name": camp.name,
                        "status": camp.status,
                        "deliverables": cl.deliverables,
                    }
                )

    detail = MarketingCreatorDetail.model_validate(base)
    detail.recent_videos = recent_videos
    detail.average_engagement_rate = average_engagement_rate
    detail.campaigns = campaigns
    return detail


@router.post("/shortlist", status_code=status.HTTP_201_CREATED)
def add_to_shortlist(
    payload: MarketingShortlistRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    cr = db.get(User, payload.creator_id)
    if not cr or cr.role != "creator":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Creator not found.")

    existing = db.scalar(
        select(MarketingCreatorShortlist).where(
            MarketingCreatorShortlist.user_id == user.id,
            MarketingCreatorShortlist.creator_id == cr.id,
        )
    )
    if existing:
        existing.category = payload.category or existing.category
        existing.notes = payload.notes or existing.notes
        db.commit()
        return {"message": f"Updated shortlist for {cr.full_name}."}

    shortlist = MarketingCreatorShortlist(
        user_id=user.id,
        creator_id=cr.id,
        category=payload.category,
        notes=payload.notes,
    )
    db.add(shortlist)
    db.commit()

    _add_notification(
        db,
        user_id=user.id,
        title="Creator Shortlisted",
        message=f"Added creator '{cr.full_name}' to your campaign shortlist.",
        notification_type="creator",
    )

    return {"message": f"Creator {cr.full_name} added to shortlist."}


@router.delete("/shortlist/{creator_id}", status_code=status.HTTP_200_OK)
def remove_from_shortlist(
    creator_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    item = db.scalar(
        select(MarketingCreatorShortlist).where(
            MarketingCreatorShortlist.user_id == user.id,
            MarketingCreatorShortlist.creator_id == creator_id,
        )
    )
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Creator is not on your shortlist."
        )

    db.delete(item)
    db.commit()
    return {"message": "Creator removed from shortlist."}


# ---------------------------------------------------------------------------
# 4. Content Performance
# ---------------------------------------------------------------------------


@router.get("/content", response_model=MarketingContentResponse)
def get_content_performance(
    platform: str | None = None,
    creator_id: int | None = None,
    campaign_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    # If campaign_id is provided, fetch campaign-specific content
    if campaign_id:
        camp = db.scalar(
            select(MarketingCampaign).where(
                MarketingCampaign.id == campaign_id, MarketingCampaign.user_id == user.id
            )
        )
        if not camp:
            return MarketingContentResponse(
                total_content=0,
                total_views=0,
                total_likes=0,
                total_comments=0,
                average_engagement_rate=0.0,
                items=[],
            )
        
        # Get campaign content with video details from YouTube
        campaign_contents = db.scalars(
            select(CampaignContent).where(CampaignContent.campaign_id == campaign_id)
        ).all()
        
        if not campaign_contents:
            return MarketingContentResponse(
                total_content=0,
                total_views=0,
                total_likes=0,
                total_comments=0,
                average_engagement_rate=0.0,
                items=[],
            )
        
        # Group by creator to fetch video stats
        creator_content_map = {}
        for cc in campaign_contents:
            if cc.creator_id:
                creator_content_map.setdefault(cc.creator_id, []).append(cc)
        
        items = []
        total_views = 0
        total_likes = 0
        total_comments = 0
        
        for creator_id_key, contents in creator_content_map.items():
            cr_user = db.get(User, creator_id_key)
            if not cr_user:
                continue
            
            yt = db.scalar(select(YouTubeConnection).where(YouTubeConnection.user_id == creator_id_key))
            if not yt:
                # Add content with stored metrics
                for cc in contents:
                    vw = cc.actual_views or 0
                    lk = cc.actual_likes or 0
                    cm = cc.actual_comments or 0
                    eng = round(((lk + cm) / vw) * 100, 2) if vw > 0 else 0.0
                    
                    total_views += vw
                    total_likes += lk
                    total_comments += cm
                    
                    items.append(
                        MarketingContentItem(
                            video_id=cc.platform_content_id,
                            title=cc.title or "Untitled",
                            thumbnail_url=None,
                            platform="YouTube",
                            creator_id=cr_user.id,
                            creator_name=cr_user.full_name,
                            published_at="",
                            views=vw,
                            likes=lk,
                            comments=cm,
                            shares=None,
                            engagement_rate=eng,
                            video_url=f"https://www.youtube.com/watch?v={cc.platform_content_id}",
                            channel_name=yt.title if yt else None,
                        )
                    )
                continue
            
            # Fetch latest stats from YouTube
            video_ids = [cc.platform_content_id for cc in contents]
            try:
                from app.services.youtube import get_youtube_client
                client = get_youtube_client()
                video_stats = client.get_videos_by_ids(video_ids)
            except YouTubeError:
                video_stats = {}
            
            for cc in contents:
                video_info = video_stats.get(cc.platform_content_id)
                if video_info and video_info.view_count is not None:
                    vw = video_info.view_count
                    lk = video_info.like_count or 0
                    cm = video_info.comment_count or 0
                else:
                    vw = cc.actual_views or 0
                    lk = cc.actual_likes or 0
                    cm = cc.actual_comments or 0
                
                eng = round(((lk + cm) / vw) * 100, 2) if vw > 0 else 0.0
                
                total_views += vw
                total_likes += lk
                total_comments += cm
                
                items.append(
                    MarketingContentItem(
                        video_id=cc.platform_content_id,
                        title=cc.title or video_info.title if video_info else "Untitled",
                        thumbnail_url=video_info.thumbnail_url if video_info else None,
                        platform="YouTube",
                        creator_id=cr_user.id,
                        creator_name=cr_user.full_name,
                        published_at=video_info.published_at.strftime("%b %d, %Y") if video_info and video_info.published_at else "",
                        views=vw,
                        likes=lk,
                        comments=cm,
                        shares=None,
                        engagement_rate=eng,
                        video_url=f"https://www.youtube.com/watch?v={cc.platform_content_id}",
                        channel_name=yt.title,
                    )
                )
        
        avg_eng = (
            round(((total_likes + total_comments) / total_views) * 100, 2) if total_views > 0 else 0.0
        )
        
        return MarketingContentResponse(
            total_content=len(items),
            total_views=total_views,
            total_likes=total_likes,
            total_comments=total_comments,
            average_engagement_rate=avg_eng,
            items=items,
        )
    
    # Find accessible creators for this marketing user
    target_creator_ids = []

    if creator_id:
        target_creator_ids = [creator_id]
    else:
        # All assigned + shortlisted creators
        camp_ids = db.scalars(
            select(MarketingCampaign.id).where(MarketingCampaign.user_id == user.id)
        ).all()
        assigned_ids = []
        if camp_ids:
            assigned_ids = db.scalars(
                select(MarketingCampaignCreator.creator_id).where(
                    MarketingCampaignCreator.campaign_id.in_(camp_ids)
                )
            ).all()
        shortlisted_ids = db.scalars(
            select(MarketingCreatorShortlist.creator_id).where(
                MarketingCreatorShortlist.user_id == user.id
            )
        ).all()
        target_creator_ids = list(set(assigned_ids + shortlisted_ids))

    if not target_creator_ids:
        # Fall back to all active creators on platform so marketing team can discover content
        target_creator_ids = db.scalars(
            select(User.id).where(User.role == "creator", User.is_active == True)  # noqa: E712
        ).all()

    connections = db.scalars(
        select(YouTubeConnection).where(YouTubeConnection.user_id.in_(target_creator_ids))
    ).all()
    conn_map = {c.id: c for c in connections}
    conn_ids = list(conn_map.keys())

    items = []
    total_views = 0
    total_likes = 0
    total_comments = 0

    if conn_ids:
        videos = db.scalars(
            select(YouTubeVideo)
            .where(YouTubeVideo.connection_id.in_(conn_ids))
            .order_by(desc(YouTubeVideo.view_count))
            .limit(50)
        ).all()

        for v in videos:
            c_conn = conn_map.get(v.connection_id)
            cr_user = db.get(User, c_conn.user_id) if c_conn else None
            vw = v.view_count or 0
            lk = v.like_count or 0
            cm = v.comment_count or 0
            eng = round(((lk + cm) / vw) * 100, 2) if vw > 0 else 0.0

            total_views += vw
            total_likes += lk
            total_comments += cm

            items.append(
                MarketingContentItem(
                    video_id=v.video_id,
                    title=v.title,
                    thumbnail_url=v.thumbnail_url,
                    platform="YouTube",
                    creator_id=cr_user.id if cr_user else 0,
                    creator_name=cr_user.full_name if cr_user else "Creator",
                    published_at=v.published_at.strftime("%b %d, %Y") if v.published_at else "",
                    views=vw,
                    likes=lk,
                    comments=cm,
                    shares=None,
                    engagement_rate=eng,
                    video_url=f"https://www.youtube.com/watch?v={v.video_id}",
                    channel_name=c_conn.title if c_conn else None,
                )
            )

    avg_eng = (
        round(((total_likes + total_comments) / total_views) * 100, 2) if total_views > 0 else 0.0
    )

    return MarketingContentResponse(
        total_content=len(items),
        total_views=total_views,
        total_likes=total_likes,
        total_comments=total_comments,
        average_engagement_rate=avg_eng,
        items=items,
    )


# ---------------------------------------------------------------------------
# 5a. Content Calendar (Content Plans)
# ---------------------------------------------------------------------------


@router.get("/content-plans", response_model=list[MarketingContentPlanPublic])
def list_content_plans(
    status_filter: str | None = Query(None, alias="status"),
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    query = select(MarketingContentPlan).where(MarketingContentPlan.user_id == user.id)
    if status_filter:
        query = query.where(MarketingContentPlan.status == status_filter)
    query = query.order_by(MarketingContentPlan.publish_date, desc(MarketingContentPlan.created_at))
    plans = db.scalars(query).all()
    result = []
    for p in plans:
        campaign_name = None
        if p.campaign_id:
            camp = db.get(MarketingCampaign, p.campaign_id)
            if camp:
                campaign_name = camp.name
        creator_name = None
        if p.creator_id:
            cr = db.get(User, p.creator_id)
            if cr:
                creator_name = cr.full_name
        result.append(
            MarketingContentPlanPublic(
                id=p.id,
                user_id=p.user_id,
                title=p.title,
                description=p.description,
                platform=p.platform,
                status=p.status,
                publish_date=p.publish_date,
                publish_time=p.publish_time,
                content_url=p.content_url,
                campaign_id=p.campaign_id,
                creator_id=p.creator_id,
                creator_name=creator_name,
                campaign_name=campaign_name,
                created_at=p.created_at,
                updated_at=p.updated_at,
            )
        )
    return result


@router.post(
    "/content-plans",
    response_model=MarketingContentPlanPublic,
    status_code=status.HTTP_201_CREATED,
)
def create_content_plan(
    payload: MarketingContentPlanCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    plan = MarketingContentPlan(
        user_id=user.id,
        title=payload.title,
        description=payload.description,
        platform=payload.platform,
        status=payload.status,
        publish_date=payload.publish_date,
        publish_time=payload.publish_time,
        content_url=payload.content_url,
        campaign_id=payload.campaign_id,
        creator_id=payload.creator_id,
    )
    db.add(plan)
    db.commit()
    db.refresh(plan)

    _add_notification(
        db,
        user_id=user.id,
        title="Content Plan Created",
        message=f"Content plan '{plan.title}' scheduled for {payload.publish_date or 'TBD'}.",
        notification_type="content",
    )

    campaign_name = None
    if plan.campaign_id:
        camp = db.get(MarketingCampaign, plan.campaign_id)
        if camp:
            campaign_name = camp.name

    creator_name = None
    if plan.creator_id:
        cr = db.get(User, plan.creator_id)
        if cr:
            creator_name = cr.full_name

    return MarketingContentPlanPublic(
        id=plan.id,
        user_id=plan.user_id,
        title=plan.title,
        description=plan.description,
        platform=plan.platform,
        status=plan.status,
        publish_date=plan.publish_date,
        publish_time=plan.publish_time,
        content_url=plan.content_url,
        campaign_id=plan.campaign_id,
        creator_id=plan.creator_id,
        creator_name=creator_name,
        campaign_name=campaign_name,
        created_at=plan.created_at,
        updated_at=plan.updated_at,
    )


@router.put("/content-plans/{plan_id}", response_model=MarketingContentPlanPublic)
def update_content_plan(
    plan_id: int,
    payload: MarketingContentPlanUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    plan = db.scalar(
        select(MarketingContentPlan).where(
            MarketingContentPlan.id == plan_id, MarketingContentPlan.user_id == user.id
        )
    )
    if not plan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Content plan not found."
        )

    if payload.title is not None:
        plan.title = payload.title
    if payload.description is not None:
        plan.description = payload.description
    if payload.platform is not None:
        plan.platform = payload.platform
    if payload.status is not None:
        plan.status = payload.status
    if payload.publish_date is not None:
        plan.publish_date = payload.publish_date
    if payload.publish_time is not None:
        plan.publish_time = payload.publish_time
    if payload.content_url is not None:
        plan.content_url = payload.content_url
    if payload.campaign_id is not None:
        plan.campaign_id = payload.campaign_id
    if payload.creator_id is not None:
        plan.creator_id = payload.creator_id

    plan.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(plan)

    campaign_name = None
    if plan.campaign_id:
        camp = db.get(MarketingCampaign, plan.campaign_id)
        if camp:
            campaign_name = camp.name

    creator_name = None
    if plan.creator_id:
        cr = db.get(User, plan.creator_id)
        if cr:
            creator_name = cr.full_name

    return MarketingContentPlanPublic(
        id=plan.id,
        user_id=plan.user_id,
        title=plan.title,
        description=plan.description,
        platform=plan.platform,
        status=plan.status,
        publish_date=plan.publish_date,
        publish_time=plan.publish_time,
        content_url=plan.content_url,
        campaign_id=plan.campaign_id,
        creator_id=plan.creator_id,
        creator_name=creator_name,
        campaign_name=campaign_name,
        created_at=plan.created_at,
        updated_at=plan.updated_at,
    )


@router.delete("/content-plans/{plan_id}", status_code=status.HTTP_200_OK)
def delete_content_plan(
    plan_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    plan = db.scalar(
        select(MarketingContentPlan).where(
            MarketingContentPlan.id == plan_id, MarketingContentPlan.user_id == user.id
        )
    )
    if not plan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Content plan not found."
        )

    title = plan.title
    db.delete(plan)
    db.commit()

    _add_notification(
        db,
        user_id=user.id,
        title="Content Plan Deleted",
        message=f"Content plan '{title}' was deleted.",
        notification_type="content",
    )

    return {"message": f"Content plan '{title}' deleted successfully."}


# ---------------------------------------------------------------------------
# 5b. Audience Segments
# ---------------------------------------------------------------------------


@router.get("/audience-segments", response_model=list[MarketingAudienceSegmentPublic])
def list_audience_segments(
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    query = (
        select(MarketingAudienceSegment)
        .where(MarketingAudienceSegment.user_id == user.id)
        .order_by(desc(MarketingAudienceSegment.created_at))
    )
    return db.scalars(query).all()


@router.post(
    "/audience-segments",
    response_model=MarketingAudienceSegmentPublic,
    status_code=status.HTTP_201_CREATED,
)
def create_audience_segment(
    payload: MarketingAudienceSegmentCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    segment = MarketingAudienceSegment(
        user_id=user.id,
        segment_name=payload.segment_name,
        platform=payload.platform,
        audience_size=payload.audience_size,
        age_group=payload.age_group,
        gender=payload.gender,
        location=payload.location,
        interests=payload.interests,
    )
    db.add(segment)
    db.commit()
    db.refresh(segment)
    return segment


@router.put("/audience-segments/{segment_id}", response_model=MarketingAudienceSegmentPublic)
def update_audience_segment(
    segment_id: int,
    payload: MarketingAudienceSegmentUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    segment = db.scalar(
        select(MarketingAudienceSegment).where(
            MarketingAudienceSegment.id == segment_id,
            MarketingAudienceSegment.user_id == user.id,
        )
    )
    if not segment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Audience segment not found."
        )

    if payload.segment_name is not None:
        segment.segment_name = payload.segment_name
    if payload.platform is not None:
        segment.platform = payload.platform
    if payload.audience_size is not None:
        segment.audience_size = payload.audience_size
    if payload.age_group is not None:
        segment.age_group = payload.age_group
    if payload.gender is not None:
        segment.gender = payload.gender
    if payload.location is not None:
        segment.location = payload.location
    if payload.interests is not None:
        segment.interests = payload.interests

    segment.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(segment)
    return segment


@router.delete("/audience-segments/{segment_id}", status_code=status.HTTP_200_OK)
def delete_audience_segment(
    segment_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    segment = db.scalar(
        select(MarketingAudienceSegment).where(
            MarketingAudienceSegment.id == segment_id,
            MarketingAudienceSegment.user_id == user.id,
        )
    )
    if not segment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Audience segment not found."
        )

    db.delete(segment)
    db.commit()
    return {"message": "Audience segment deleted successfully."}


# ---------------------------------------------------------------------------
# 5c. Leads and Conversions
# ---------------------------------------------------------------------------


@router.get("/leads", response_model=list[MarketingLeadPublic])
def list_leads(
    status_filter: str | None = Query(None, alias="status"),
    campaign_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    query = select(MarketingLead).where(MarketingLead.user_id == user.id)
    if status_filter:
        query = query.where(MarketingLead.status == status_filter)
    if campaign_id:
        query = query.where(MarketingLead.campaign_id == campaign_id)
    query = query.order_by(desc(MarketingLead.created_at))
    leads = db.scalars(query).all()

    result = []
    for lead in leads:
        campaign_name = None
        if lead.campaign_id:
            camp = db.get(MarketingCampaign, lead.campaign_id)
            if camp:
                campaign_name = camp.name
        result.append(
            MarketingLeadPublic(
                id=lead.id,
                user_id=lead.user_id,
                campaign_id=lead.campaign_id,
                campaign_name=campaign_name,
                lead_name=lead.lead_name,
                lead_email=lead.lead_email,
                source=lead.source,
                status=lead.status,
                conversion_value=lead.conversion_value,
                currency=lead.currency,
                converted_at=lead.converted_at,
                created_at=lead.created_at,
                updated_at=lead.updated_at,
            )
        )
    return result


@router.post(
    "/leads",
    response_model=MarketingLeadPublic,
    status_code=status.HTTP_201_CREATED,
)
def create_lead(
    payload: MarketingLeadCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    lead = MarketingLead(
        user_id=user.id,
        campaign_id=payload.campaign_id,
        lead_name=payload.lead_name,
        lead_email=payload.lead_email,
        source=payload.source,
        status=payload.status,
        conversion_value=payload.conversion_value,
        currency=payload.currency,
        converted_at=payload.converted_at,
    )
    db.add(lead)
    db.commit()
    db.refresh(lead)

    campaign_name = None
    if lead.campaign_id:
        camp = db.get(MarketingCampaign, lead.campaign_id)
        if camp:
            campaign_name = camp.name

    return MarketingLeadPublic(
        id=lead.id,
        user_id=lead.user_id,
        campaign_id=lead.campaign_id,
        campaign_name=campaign_name,
        lead_name=lead.lead_name,
        lead_email=lead.lead_email,
        source=lead.source,
        status=lead.status,
        conversion_value=lead.conversion_value,
        currency=lead.currency,
        converted_at=lead.converted_at,
        created_at=lead.created_at,
        updated_at=lead.updated_at,
    )


@router.put("/leads/{lead_id}", response_model=MarketingLeadPublic)
def update_lead(
    lead_id: int,
    payload: MarketingLeadUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    lead = db.scalar(
        select(MarketingLead).where(
            MarketingLead.id == lead_id, MarketingLead.user_id == user.id
        )
    )
    if not lead:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found."
        )

    if payload.campaign_id is not None:
        lead.campaign_id = payload.campaign_id
    if payload.lead_name is not None:
        lead.lead_name = payload.lead_name
    if payload.lead_email is not None:
        lead.lead_email = payload.lead_email
    if payload.source is not None:
        lead.source = payload.source
    if payload.status is not None:
        lead.status = payload.status
    if payload.conversion_value is not None:
        lead.conversion_value = payload.conversion_value
    if payload.currency is not None:
        lead.currency = payload.currency
    if payload.converted_at is not None:
        lead.converted_at = payload.converted_at

    lead.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(lead)

    campaign_name = None
    if lead.campaign_id:
        camp = db.get(MarketingCampaign, lead.campaign_id)
        if camp:
            campaign_name = camp.name

    return MarketingLeadPublic(
        id=lead.id,
        user_id=lead.user_id,
        campaign_id=lead.campaign_id,
        campaign_name=campaign_name,
        lead_name=lead.lead_name,
        lead_email=lead.lead_email,
        source=lead.source,
        status=lead.status,
        conversion_value=lead.conversion_value,
        currency=lead.currency,
        converted_at=lead.converted_at,
        created_at=lead.created_at,
        updated_at=lead.updated_at,
    )


@router.delete("/leads/{lead_id}", status_code=status.HTTP_200_OK)
def delete_lead(
    lead_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    lead = db.scalar(
        select(MarketingLead).where(
            MarketingLead.id == lead_id, MarketingLead.user_id == user.id
        )
    )
    if not lead:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found."
        )

    db.delete(lead)
    db.commit()
    return {"message": "Lead deleted successfully."}


# ---------------------------------------------------------------------------
# 5. Audience Analytics
# ---------------------------------------------------------------------------


@router.get("/audience", response_model=MarketingAudienceResponse)
def get_audience_analytics(
    range_filter: str = Query("30d", alias="range"),
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    # Accessible creators
    camp_ids = db.scalars(
        select(MarketingCampaign.id).where(MarketingCampaign.user_id == user.id)
    ).all()
    assigned_ids = []
    if camp_ids:
        assigned_ids = db.scalars(
            select(MarketingCampaignCreator.creator_id).where(
                MarketingCampaignCreator.campaign_id.in_(camp_ids)
            )
        ).all()
    shortlisted_ids = db.scalars(
        select(MarketingCreatorShortlist.creator_id).where(
            MarketingCreatorShortlist.user_id == user.id
        )
    ).all()
    target_creator_ids = list(set(assigned_ids + shortlisted_ids))

    if not target_creator_ids:
        target_creator_ids = db.scalars(
            select(User.id).where(User.role == "creator", User.is_active == True)  # noqa: E712
        ).all()

    connections = db.scalars(
        select(YouTubeConnection).where(YouTubeConnection.user_id.in_(target_creator_ids))
    ).all()
    conn_ids = [c.id for c in connections]

    total_audience = None
    if connections:
        aud_sum = sum(c.subscriber_count for c in connections if c.subscriber_count is not None)
        total_audience = aud_sum if aud_sum > 0 else None

    # Creator comparison
    creator_comparison = []
    for c in connections:
        cr_user = db.get(User, c.user_id)
        creator_comparison.append(
            {
                "name": cr_user.full_name if cr_user else c.title,
                "platform": "YouTube",
                "audience": c.subscriber_count or 0,
                "views": c.view_count or 0,
                "videos": c.video_count or 0,
            }
        )

    # Platform distribution
    platform_distribution = []
    if total_audience:
        platform_distribution = [
            {"platform": "YouTube", "count": total_audience, "percentage": 100}
        ]

    # Historical snapshots
    days = 30
    if range_filter == "7d":
        days = 7
    elif range_filter == "90d":
        days = 90

    cutoff = date.today() - timedelta(days=days)
    snapshots = []
    if conn_ids:
        snapshots = db.scalars(
            select(YouTubeSnapshot)
            .where(
                YouTubeSnapshot.connection_id.in_(conn_ids),
                YouTubeSnapshot.snapshot_date >= cutoff,
            )
            .order_by(YouTubeSnapshot.snapshot_date)
        ).all()

    has_historical_data = len(snapshots) > 0
    audience_growth = []
    trends_7d = []
    trends_30d = []
    trends_90d = []

    if has_historical_data:
        date_map = {}
        for snap in snapshots:
            d_str = snap.snapshot_date.isoformat()
            if d_str not in date_map:
                date_map[d_str] = {"date": d_str, "subscribers": 0, "views": 0}
            date_map[d_str]["subscribers"] += snap.subscriber_count or 0
            date_map[d_str]["views"] += snap.view_count or 0
        sorted_trends = sorted(date_map.values(), key=lambda x: x["date"])
        audience_growth = sorted_trends
        trends_7d = sorted_trends[-7:]
        trends_30d = sorted_trends[-30:]
        trends_90d = sorted_trends[-90:]

    return MarketingAudienceResponse(
        total_audience=total_audience,
        creator_comparison=creator_comparison,
        platform_distribution=platform_distribution,
        audience_growth=audience_growth,
        trends_7d=trends_7d,
        trends_30d=trends_30d,
        trends_90d=trends_90d,
        has_historical_data=has_historical_data,
    )


# ---------------------------------------------------------------------------
# 6. Marketing Strategy & Planning
# ---------------------------------------------------------------------------


@router.get("/strategies", response_model=list[MarketingStrategyPublic])
def list_strategies(
    status_filter: str | None = Query(None, alias="status"),
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    query = select(MarketingStrategy).where(MarketingStrategy.user_id == user.id)
    if status_filter:
        query = query.where(MarketingStrategy.status == status_filter)
    query = query.order_by(desc(MarketingStrategy.created_at))
    return db.scalars(query).all()


@router.post(
    "/strategies", response_model=MarketingStrategyPublic, status_code=status.HTTP_201_CREATED
)
def create_strategy(
    payload: MarketingStrategyCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    strategy = MarketingStrategy(
        user_id=user.id,
        title=payload.title,
        objective=payload.objective,
        target_audience=payload.target_audience,
        platforms=payload.platforms,
        content_strategy=payload.content_strategy,
        planned_budget=payload.planned_budget,
        currency=payload.currency,
        start_date=payload.start_date,
        end_date=payload.end_date,
        assigned_team_member=payload.assigned_team_member or user.full_name,
        status=payload.status,
    )
    db.add(strategy)
    db.commit()
    db.refresh(strategy)

    _add_notification(
        db,
        user_id=user.id,
        title="Marketing Strategy Plan Created",
        message=f"Plan '{strategy.title}' was created with objective '{strategy.objective}'.",
        notification_type="general",
    )

    return strategy


@router.put("/strategies/{id}", response_model=MarketingStrategyPublic)
def update_strategy(
    id: int,
    payload: MarketingStrategyUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    strategy = db.scalar(
        select(MarketingStrategy).where(
            MarketingStrategy.id == id, MarketingStrategy.user_id == user.id
        )
    )
    if not strategy:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Marketing strategy not found."
        )

    if payload.title is not None:
        strategy.title = payload.title
    if payload.objective is not None:
        strategy.objective = payload.objective
    if payload.target_audience is not None:
        strategy.target_audience = payload.target_audience
    if payload.platforms is not None:
        strategy.platforms = payload.platforms
    if payload.content_strategy is not None:
        strategy.content_strategy = payload.content_strategy
    if payload.planned_budget is not None:
        strategy.planned_budget = payload.planned_budget
    if payload.currency is not None:
        strategy.currency = payload.currency
    if payload.start_date is not None:
        strategy.start_date = payload.start_date
    if payload.end_date is not None:
        strategy.end_date = payload.end_date
    if payload.assigned_team_member is not None:
        strategy.assigned_team_member = payload.assigned_team_member
    if payload.status is not None:
        strategy.status = payload.status

    strategy.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(strategy)
    return strategy


@router.delete("/strategies/{id}", status_code=status.HTTP_200_OK)
def delete_strategy(
    id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    strategy = db.scalar(
        select(MarketingStrategy).where(
            MarketingStrategy.id == id, MarketingStrategy.user_id == user.id
        )
    )
    if not strategy:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Marketing strategy not found."
        )

    title = strategy.title
    db.delete(strategy)
    db.commit()
    return {"message": f"Strategy '{title}' deleted successfully."}


# ---------------------------------------------------------------------------
# 7. Influencer Collaboration Tracking & Content Approvals
# ---------------------------------------------------------------------------


def _serialize_collab(collab: MarketingCollaboration) -> MarketingCollaborationPublic:
    creator_name = collab.creator.full_name if collab.creator else "Creator"
    creator_email = collab.creator.email if collab.creator else ""
    campaign_name = collab.campaign.name if collab.campaign else None

    return MarketingCollaborationPublic(
        id=collab.id,
        user_id=collab.user_id,
        creator_id=collab.creator_id,
        creator_name=creator_name,
        creator_email=creator_email,
        campaign_id=collab.campaign_id,
        campaign_name=campaign_name,
        brand_name=collab.brand_name,
        deliverables=collab.deliverables,
        status=collab.status,
        deadline=collab.deadline,
        content_url=collab.content_url,
        content_status=collab.content_status,
        feedback=collab.feedback,
        created_at=collab.created_at,
        updated_at=collab.updated_at,
    )


@router.get("/collaborations", response_model=list[MarketingCollaborationPublic])
def list_collaborations(
    status_filter: str | None = Query(None, alias="status"),
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    query = select(MarketingCollaboration).where(MarketingCollaboration.user_id == user.id)
    if status_filter:
        query = query.where(MarketingCollaboration.status == status_filter)
    query = query.order_by(desc(MarketingCollaboration.created_at))
    collabs = db.scalars(query).all()
    return [_serialize_collab(c) for c in collabs]


@router.post(
    "/collaborations",
    response_model=MarketingCollaborationPublic,
    status_code=status.HTTP_201_CREATED,
)
def create_collaboration(
    payload: MarketingCollaborationCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    cr = db.get(User, payload.creator_id)
    if not cr or cr.role != "creator":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Creator not found.")

    collab = MarketingCollaboration(
        user_id=user.id,
        creator_id=payload.creator_id,
        campaign_id=payload.campaign_id,
        brand_name=payload.brand_name,
        deliverables=payload.deliverables,
        status=payload.status,
        deadline=payload.deadline,
    )
    db.add(collab)
    db.commit()
    db.refresh(collab)

    _add_notification(
        db,
        user_id=user.id,
        title="Collaboration Initiated",
        message=f"Collaboration request registered for {cr.full_name} ({payload.brand_name}).",
        notification_type="collaboration",
    )

    return _serialize_collab(collab)


@router.put("/collaborations/{id}", response_model=MarketingCollaborationPublic)
def update_collaboration(
    id: int,
    payload: MarketingCollaborationUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    collab = db.scalar(
        select(MarketingCollaboration).where(
            MarketingCollaboration.id == id, MarketingCollaboration.user_id == user.id
        )
    )
    if not collab:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Collaboration record not found."
        )

    if payload.campaign_id is not None:
        collab.campaign_id = payload.campaign_id
    if payload.brand_name is not None:
        collab.brand_name = payload.brand_name
    if payload.deliverables is not None:
        collab.deliverables = payload.deliverables
    if payload.deadline is not None:
        collab.deadline = payload.deadline
    if payload.status is not None:
        collab.status = payload.status
    if payload.content_url is not None:
        collab.content_url = payload.content_url
    if payload.content_status is not None:
        collab.content_status = payload.content_status
    if payload.feedback is not None:
        collab.feedback = payload.feedback

    collab.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(collab)
    return _serialize_collab(collab)


@router.post(
    "/collaborations/{id}/submit-content", response_model=MarketingCollaborationPublic
)
def submit_content(
    id: int,
    payload: MarketingContentSubmissionRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    collab = db.scalar(
        select(MarketingCollaboration).where(
            MarketingCollaboration.id == id, MarketingCollaboration.user_id == user.id
        )
    )
    if not collab:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Collaboration not found.")

    collab.content_url = payload.content_url
    collab.content_status = "Submitted"
    collab.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(collab)

    _add_notification(
        db,
        user_id=user.id,
        title="Content Submitted for Approval",
        message=f"New content draft submitted for '{collab.brand_name}'. Review required.",
        notification_type="content",
    )

    return _serialize_collab(collab)


@router.post("/collaborations/{id}/review", response_model=MarketingCollaborationPublic)
def review_content(
    id: int,
    payload: MarketingContentApprovalRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    collab = db.scalar(
        select(MarketingCollaboration).where(
            MarketingCollaboration.id == id, MarketingCollaboration.user_id == user.id
        )
    )
    if not collab:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Collaboration not found.")

    collab.content_status = payload.decision
    if payload.feedback:
        collab.feedback = payload.feedback
    if payload.decision == "Approved":
        collab.status = "Completed"

        # Auto-create CampaignContent for approved content
        if collab.content_url and collab.campaign_id:
            video_id = extract_video_id(collab.content_url)
            if video_id:
                existing_content = db.scalar(
                    select(CampaignContent).where(
                        CampaignContent.campaign_id == collab.campaign_id,
                        CampaignContent.platform_content_id == video_id
                    )
                )
                if not existing_content:
                    content = CampaignContent(
                        campaign_id=collab.campaign_id,
                        creator_id=collab.creator_id,
                        platform="youtube",
                        content_url=collab.content_url,
                        platform_content_id=video_id,
                        title=collab.deliverables,
                    )
                    db.add(content)
                    db.commit()

    collab.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(collab)

    _add_notification(
        db,
        user_id=user.id,
        title=f"Content {payload.decision}",
        message=f"Content submission for '{collab.brand_name}' was {payload.decision.lower()}.",
        notification_type="content",
    )

    return _serialize_collab(collab)


@router.delete("/collaborations/{id}", status_code=status.HTTP_200_OK)
def delete_collaboration(
    id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    collab = db.scalar(
        select(MarketingCollaboration).where(
            MarketingCollaboration.id == id, MarketingCollaboration.user_id == user.id
        )
    )
    if not collab:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Collaboration not found."
        )

    db.delete(collab)
    db.commit()
    return {"message": "Collaboration record deleted."}


# ---------------------------------------------------------------------------
# 8. Reports & CSV Export
# ---------------------------------------------------------------------------


def _generate_marketing_report_data(
    db: Session,
    user: User,
    report_type: str = "all",
    campaign_id: int | None = None,
    creator_id: int | None = None,
    platform: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict:
    rows = []
    total_views = 0
    total_likes = 0
    total_comments = 0
    total_reach = 0

    if report_type in ("campaign", "all"):
        query = select(MarketingCampaign).where(MarketingCampaign.user_id == user.id)
        if campaign_id:
            query = query.where(MarketingCampaign.id == campaign_id)
        if start_date:
            query = query.where(MarketingCampaign.start_date >= start_date)
        if end_date:
            query = query.where(MarketingCampaign.end_date <= end_date)
        campaigns = db.scalars(query).all()

        for c in campaigns:
            sc = _serialize_campaign(db, c)
            total_views += sc.actual_views
            rows.append(
                {
                    "category": "Campaign",
                    "name": c.name,
                    "brand": c.brand_name or "Internal",
                    "status": c.status,
                    "budget": f"{c.budget or 0} {c.currency}",
                    "spent": f"{c.spent or 0} {c.currency}",
                    "views": sc.actual_views,
                    "reach": "N/A",
                    "engagement_rate": f"{sc.actual_engagement_rate}%",
                }
            )

    if report_type in ("creator", "all"):
        # Accessible creators
        camp_ids = db.scalars(
            select(MarketingCampaign.id).where(MarketingCampaign.user_id == user.id)
        ).all()
        cr_ids = []
        if camp_ids:
            cr_ids = db.scalars(
                select(MarketingCampaignCreator.creator_id).where(
                    MarketingCampaignCreator.campaign_id.in_(camp_ids)
                )
            ).all()
        short_ids = db.scalars(
            select(MarketingCreatorShortlist.creator_id).where(
                MarketingCreatorShortlist.user_id == user.id
            )
        ).all()
        target_ids = list(set(cr_ids + short_ids))
        if creator_id:
            target_ids = [creator_id] if creator_id in target_ids else target_ids

        creators = db.scalars(select(User).where(User.id.in_(target_ids))).all()
        for cr in creators:
            sc = _serialize_creator(db, cr, user.id)
            views = sc.view_count or 0
            subs = sc.subscriber_count or 0
            total_views += views
            total_reach += subs
            rows.append(
                {
                    "category": "Creator",
                    "name": sc.name,
                    "brand": "N/A",
                    "status": "Shortlisted" if sc.is_shortlisted else "Active",
                    "budget": "N/A",
                    "spent": "N/A",
                    "views": views,
                    "reach": subs,
                    "engagement_rate": "N/A",
                }
            )

    if report_type in ("content", "all"):
        # Content items
        target_ids = db.scalars(
            select(User.id).where(User.role == "creator", User.is_active == True)  # noqa: E712
        ).all()
        connections = db.scalars(
            select(YouTubeConnection).where(YouTubeConnection.user_id.in_(target_ids))
        ).all()
        conn_ids = [c.id for c in connections]
        if conn_ids:
            videos = db.scalars(
                select(YouTubeVideo)
                .where(YouTubeVideo.connection_id.in_(conn_ids))
                .order_by(desc(YouTubeVideo.view_count))
                .limit(20)
            ).all()
            for v in videos:
                vw = v.view_count or 0
                lk = v.like_count or 0
                cm = v.comment_count or 0
                eng = round(((lk + cm) / vw) * 100, 2) if vw > 0 else 0.0
                total_views += vw
                total_likes += lk
                total_comments += cm
                rows.append(
                    {
                        "category": "Content",
                        "name": v.title[:40],
                        "brand": "YouTube",
                        "status": "Published",
                        "budget": "N/A",
                        "spent": "N/A",
                        "views": vw,
                        "reach": "N/A",
                        "engagement_rate": f"{eng}%",
                    }
                )

    total_engagement = total_likes + total_comments
    avg_eng = (
        round((total_engagement / total_views) * 100, 2) if total_views > 0 else 0.0
    )

    return {
        "report_type": report_type,
        "start_date": start_date.isoformat() if start_date else None,
        "end_date": end_date.isoformat() if end_date else None,
        "total_views": total_views,
        "total_likes": total_likes,
        "total_comments": total_comments,
        "total_engagement": total_engagement,
        "average_engagement_rate": avg_eng,
        "total_reach": total_reach if total_reach > 0 else None,
        "rows": rows,
    }


@router.get("/reports", response_model=MarketingReportResponse)
def get_marketing_reports(
    report_type: str = Query("all"),
    campaign_id: int | None = None,
    creator_id: int | None = None,
    platform: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    data = _generate_marketing_report_data(
        db,
        user,
        report_type=report_type,
        campaign_id=campaign_id,
        creator_id=creator_id,
        platform=platform,
        start_date=start_date,
        end_date=end_date,
    )
    return MarketingReportResponse(**data)


@router.get("/reports/export")
def export_marketing_reports_csv(
    report_type: str = Query("all"),
    campaign_id: int | None = None,
    creator_id: int | None = None,
    platform: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    data = _generate_marketing_report_data(
        db,
        user,
        report_type=report_type,
        campaign_id=campaign_id,
        creator_id=creator_id,
        platform=platform,
        start_date=start_date,
        end_date=end_date,
    )

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(["CreatorIQ - Marketing Performance Report"])
    writer.writerow(
        ["Generated At", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")]
    )
    writer.writerow(["Report Type", report_type.upper()])
    if start_date:
        writer.writerow(["Start Date", start_date.isoformat()])
    if end_date:
        writer.writerow(["End Date", end_date.isoformat()])
    writer.writerow([])
    writer.writerow(
        [
            "Category",
            "Name",
            "Brand/Channel",
            "Status",
            "Budget",
            "Spent",
            "Views",
            "Reach",
            "Engagement Rate",
        ]
    )

    for r in data["rows"]:
        writer.writerow(
            [
                r.get("category", ""),
                r.get("name", ""),
                r.get("brand", ""),
                r.get("status", ""),
                r.get("budget", ""),
                r.get("spent", ""),
                r.get("views", ""),
                r.get("reach", ""),
                r.get("engagement_rate", ""),
            ]
        )

    output.seek(0)
    filename = f"marketing_report_{report_type}_{date.today().isoformat()}.csv"

    return StreamingResponse(
        io.BytesIO(output.getvalue().encode("utf-8")),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------------------------------------------------------------------------
# 9. Notifications
# ---------------------------------------------------------------------------


@router.get("/notifications")
def get_notifications(
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    notifications = db.scalars(
        select(MarketingNotification)
        .where(MarketingNotification.user_id == user.id)
        .order_by(desc(MarketingNotification.created_at))
        .limit(30)
    ).all()

    unread_count = (
        db.scalar(
            select(func.count(MarketingNotification.id)).where(
                MarketingNotification.user_id == user.id,
                MarketingNotification.is_read == False,  # noqa: E712
            )
        )
        or 0
    )

    return {
        "items": [MarketingNotificationPublic.model_validate(n) for n in notifications],
        "unread_count": unread_count,
    }


@router.put("/notifications/{id}/read", status_code=status.HTTP_200_OK)
def mark_notification_read(
    id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    notif = db.scalar(
        select(MarketingNotification).where(
            MarketingNotification.id == id, MarketingNotification.user_id == user.id
        )
    )
    if not notif:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")

    notif.is_read = True
    db.commit()
    return {"message": "Notification marked as read."}


@router.post("/notifications/read-all", status_code=status.HTTP_200_OK)
def mark_all_notifications_read(
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    items = db.scalars(
        select(MarketingNotification).where(
            MarketingNotification.user_id == user.id,
            MarketingNotification.is_read == False,  # noqa: E712
        )
    ).all()

    for item in items:
        item.is_read = True

    db.commit()
    return {"message": "All notifications marked as read."}


# ---------------------------------------------------------------------------
# 10. Marketing Team Settings & Password Change
# ---------------------------------------------------------------------------


@router.get("/settings", response_model=MarketingSettingsResponse)
def get_settings(
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    profile = _get_or_create_marketing_profile(db, user)

    return MarketingSettingsResponse(
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        team_name=profile.team_name,
        company=profile.company,
        department=profile.department,
        contact_number=profile.contact_number,
        email_notifications=user.email_notifications,
        theme_preference=user.theme_preference,
    )


@router.put("/settings", response_model=MarketingSettingsResponse)
def update_settings(
    payload: MarketingSettingsUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    profile = _get_or_create_marketing_profile(db, user)

    if payload.team_name is not None:
        clean = " ".join(payload.team_name.split())
        if clean:
            profile.team_name = clean
    if payload.company is not None:
        profile.company = payload.company
    if payload.department is not None:
        profile.department = payload.department
    if payload.contact_number is not None:
        profile.contact_number = payload.contact_number

    if payload.full_name is not None:
        clean_name = " ".join(payload.full_name.split())
        if clean_name:
            user.full_name = clean_name
    if payload.email_notifications is not None:
        user.email_notifications = payload.email_notifications
    if payload.theme_preference is not None:
        user.theme_preference = payload.theme_preference

    profile.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(profile)
    db.refresh(user)

    return MarketingSettingsResponse(
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        team_name=profile.team_name,
        company=profile.company,
        department=profile.department,
        contact_number=profile.contact_number,
        email_notifications=user.email_notifications,
        theme_preference=user.theme_preference,
    )


@router.put("/change-password", status_code=status.HTTP_200_OK)
def change_password(
    payload: ChangePasswordRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_marketing),
):
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your current password is incorrect.",
        )

    if payload.new_password != payload.confirm_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The new password and confirmation password do not match.",
        )

    if not any(c.isalpha() for c in payload.new_password) or not any(
        c.isdigit() for c in payload.new_password
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must contain at least one letter and one number.",
        )

    user.password_hash = hash_password(payload.new_password)
    db.commit()

    _add_notification(
        db,
        user_id=user.id,
        title="Password Changed",
        message="Your account password was successfully updated.",
        notification_type="general",
    )

@router.post("/campaigns/{campaign_id}/contents")
def add_campaign_content(campaign_id: int, payload: dict, db: Session = Depends(get_db), current_user: User = Depends(require_roles(MARKETING_TEAM_ROLE, ADMIN_ROLE))):
    campaign = db.query(MarketingCampaign).filter(MarketingCampaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    content = CampaignContent(
        campaign_id=campaign_id,
        creator_id=payload.get("creator_id"),
        platform=payload.get("platform"),
        content_url=payload.get("content_url"),
        platform_content_id=payload.get("platform_content_id"),
        title=payload.get("title"),
    )
    db.add(content)
    db.commit()
    db.refresh(content)
    return {"id": content.id, "campaign_id": content.campaign_id}


@router.get("/campaigns/{campaign_id}/analytics")
def campaign_analytics(campaign_id: int, db: Session = Depends(get_db), current_user: User = Depends(require_roles(MARKETING_TEAM_ROLE, AGENCY_ROLE, ADMIN_ROLE, CREATOR_ROLE))):
    campaign = db.query(MarketingCampaign).filter(MarketingCampaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    contents = db.query(CampaignContent).filter(CampaignContent.campaign_id == campaign_id).all()
    actual = sum((c.actual_views or 0) for c in contents)
    actual_likes = sum((c.actual_likes or 0) for c in contents)
    actual_comments = sum((c.actual_comments or 0) for c in contents)
    target = campaign.target_views or 0
    progress = 0.0 if target == 0 else min(100.0, (actual / target) * 100.0)
    actual_engagement_rate = 0.0
    if actual > 0:
        actual_engagement_rate = round(((actual_likes + actual_comments) / actual) * 100, 2)
    return {
        "target_views": target,
        "actual_views": actual,
        "actual_likes": actual_likes,
        "actual_comments": actual_comments,
        "actual_engagement_rate": actual_engagement_rate,
        "progress_percent": progress,
        "remaining_views": max(0, target - actual),
        "last_updated": max((c.last_refreshed_at for c in contents if c.last_refreshed_at), default=None),
        "contents": [{"id": c.id, "platform": c.platform, "content_url": c.content_url, "actual_views": c.actual_views, "actual_likes": c.actual_likes, "actual_comments": c.actual_comments, "status": c.analytics_status} for c in contents],
    }


@router.post("/campaigns/{campaign_id}/refresh-analytics")
def refresh_campaign_analytics(
    campaign_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(MARKETING_TEAM_ROLE, ADMIN_ROLE)),
    client: YouTubeClient = Depends(get_youtube_client),
):
    campaign = db.query(MarketingCampaign).filter(MarketingCampaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    contents = db.query(CampaignContent).filter(CampaignContent.campaign_id == campaign_id).all()
    if not contents:
        return {"message": "No campaign content to refresh", "updated": 0}

    # Group content by creator to fetch their YouTube connection
    creator_content_map = {}
    for c in contents:
        if c.creator_id and c.platform == "youtube":
            creator_content_map.setdefault(c.creator_id, []).append(c)

    updated_count = 0
    errors = []

    for creator_id, creator_contents in creator_content_map.items():
        yt = db.scalar(select(YouTubeConnection).where(YouTubeConnection.user_id == creator_id))
        if not yt:
            for c in creator_contents:
                errors.append({"content_id": c.id, "error": "Creator has no YouTube connection"})
            continue

        video_ids = [c.platform_content_id for c in creator_contents if c.platform_content_id]
        if not video_ids:
            continue

        try:
            video_stats = client.get_videos_by_ids(video_ids)
        except YouTubeError as exc:
            for c in creator_contents:
                errors.append({"content_id": c.id, "error": exc.message})
            continue

        for c in creator_contents:
            video_info = video_stats.get(c.platform_content_id)
            if video_info and video_info.view_count is not None:
                c.actual_views = video_info.view_count
                c.actual_likes = video_info.like_count
                c.actual_comments = video_info.comment_count
                c.last_refreshed_at = datetime.now(timezone.utc)
                c.analytics_status = "synced"
                updated_count += 1
            else:
                c.analytics_status = "failed"
                errors.append({"content_id": c.id, "error": "Video not found or private"})

    db.commit()

    # Recalculate totals
    actual = sum((c.actual_views or 0) for c in contents)
    target = campaign.target_views or 0
    progress = 0.0 if target == 0 else min(100.0, (actual / target) * 100.0)

    return {
        "message": f"Refreshed {updated_count} content items",
        "updated": updated_count,
        "errors": errors,
        "target_views": target,
        "actual_views": actual,
        "progress_percent": progress,
        "remaining_views": max(0, target - actual),
    }

