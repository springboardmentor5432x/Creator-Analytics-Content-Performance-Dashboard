"""Agency Dashboard router for CreatorIQ.

Provides authenticated, agency-role-guarded endpoints for:
- Dashboard overview & dynamic metrics
- Client management (CRUD, creators, social accounts, client analytics)
- Creator roster & management (connected social accounts, stats, comparison)
- Campaign management (CRUD, creator assignments, target vs real metrics)
- Analytics (real performance metrics, comparisons, top content, trends)
- Reports (dynamic generation & CSV export)
- Notifications (real notifications stored in PostgreSQL)
- Agency Settings (profile, preferences, and password change)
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
    AGENCY_ROLE,
    AgencyCampaign,
    AgencyCampaignCreator,
    AgencyClient,
    AgencyClientCreator,
    AgencyCreator,
    AgencyNotification,
    AgencyProfile,
    User,
    YouTubeConnection,
    YouTubeSnapshot,
    YouTubeVideo,
)
from app.schemas import (
    AgencyAnalyticsResponse,
    AgencyCreatorCreateRequest,
    AgencyCreatorDetail,
    AgencyCreatorPublic,
    AgencyNotificationPublic,
    AgencyOverviewResponse,
    AgencySettingsResponse,
    AgencySettingsUpdateRequest,
    CampaignCreateRequest,
    CampaignDetail,
    CampaignPublic,
    CampaignUpdateRequest,
    ChangePasswordRequest,
    ClientCreateRequest,
    ClientDetail,
    ClientPublic,
    ClientUpdateRequest,
    ConnectCreatorRequest,
    ReportSummaryResponse,
)
from app.security import hash_password, verify_password

logger = logging.getLogger("creatoriq.agency")

router = APIRouter(prefix="/api/agency", tags=["Agency Workspace"])

current_agency = require_roles(AGENCY_ROLE)


def _get_or_create_agency_profile(db: Session, user: User) -> AgencyProfile:
    profile = db.scalar(select(AgencyProfile).where(AgencyProfile.user_id == user.id))
    if not profile:
        profile = AgencyProfile(
            user_id=user.id,
            agency_name=user.full_name or "My Agency",
            website="",
            description="",
            contact_number="",
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


def _add_notification(
    db: Session, agency_id: int, title: str, message: str, notification_type: str = "general"
) -> AgencyNotification:
    notification = AgencyNotification(
        agency_id=agency_id,
        title=title,
        message=message,
        type=notification_type,
    )
    db.add(notification)
    db.commit()
    return notification


# ---------------------------------------------------------------------------
# 1. Overview & Dynamic Metrics
# ---------------------------------------------------------------------------


@router.get("/overview", response_model=AgencyOverviewResponse)
def get_overview(
    db: Session = Depends(get_db),
    user: User = Depends(current_agency),
):
    # Total Clients
    total_clients = (
        db.scalar(
            select(func.count(AgencyClient.id)).where(AgencyClient.agency_id == user.id)
        )
        or 0
    )

    # Active Creators in roster
    active_creators = (
        db.scalar(
            select(func.count(AgencyCreator.id)).where(
                AgencyCreator.agency_id == user.id, AgencyCreator.status == "Active"
            )
        )
        or 0
    )

    # Campaigns
    total_campaigns = (
        db.scalar(
            select(func.count(AgencyCampaign.id)).where(AgencyCampaign.agency_id == user.id)
        )
        or 0
    )
    active_campaigns = (
        db.scalar(
            select(func.count(AgencyCampaign.id)).where(
                AgencyCampaign.agency_id == user.id, AgencyCampaign.status == "Active"
            )
        )
        or 0
    )

    # Get all linked creator user IDs in this agency's roster
    roster_creator_ids = db.scalars(
        select(AgencyCreator.creator_id).where(
            AgencyCreator.agency_id == user.id, AgencyCreator.creator_id.isnot(None)
        )
    ).all()

    # YouTube connections of roster creators
    connections = []
    if roster_creator_ids:
        connections = db.scalars(
            select(YouTubeConnection).where(YouTubeConnection.user_id.in_(roster_creator_ids))
        ).all()

    connection_ids = [c.id for c in connections]

    total_content_published = 0
    total_campaign_views = 0
    total_likes = 0
    total_comments = 0
    total_audience_reach = None

    if connections:
        has_reach = False
        reach_sum = 0
        for conn in connections:
            if conn.subscriber_count is not None:
                has_reach = True
                reach_sum += conn.subscriber_count
        if has_reach:
            total_audience_reach = reach_sum

    if connection_ids:
        # Total content published
        total_content_published = (
            db.scalar(
                select(func.count(YouTubeVideo.id)).where(
                    YouTubeVideo.connection_id.in_(connection_ids)
                )
            )
            or 0
        )

        # Sum of real views, likes, comments from videos
        stats = db.execute(
            select(
                func.coalesce(func.sum(YouTubeVideo.view_count), 0),
                func.coalesce(func.sum(YouTubeVideo.like_count), 0),
                func.coalesce(func.sum(YouTubeVideo.comment_count), 0),
            ).where(YouTubeVideo.connection_id.in_(connection_ids))
        ).first()

        if stats:
            total_campaign_views = int(stats[0])
            total_likes = int(stats[1])
            total_comments = int(stats[2])

    # If videos had 0 views but channels have total views, fall back to channel view_count
    if total_campaign_views == 0 and connections:
        chan_views = sum(c.view_count or 0 for c in connections)
        if chan_views > 0:
            total_campaign_views = chan_views

    average_engagement_rate = 0.0
    if total_campaign_views > 0:
        average_engagement_rate = round(
            ((total_likes + total_comments) / total_campaign_views) * 100, 2
        )

    # Recent campaigns
    campaign_models = db.scalars(
        select(AgencyCampaign)
        .where(AgencyCampaign.agency_id == user.id)
        .order_by(desc(AgencyCampaign.created_at))
        .limit(5)
    ).all()

    recent_campaigns = [_serialize_campaign(db, c) for c in campaign_models]

    # Recent notifications
    notification_models = db.scalars(
        select(AgencyNotification)
        .where(AgencyNotification.agency_id == user.id)
        .order_by(desc(AgencyNotification.created_at))
        .limit(5)
    ).all()

    return AgencyOverviewResponse(
        total_clients=total_clients,
        active_creators=active_creators,
        total_campaigns=total_campaigns,
        active_campaigns=active_campaigns,
        total_content_published=total_content_published,
        total_campaign_views=total_campaign_views,
        average_engagement_rate=average_engagement_rate,
        total_audience_reach=total_audience_reach,
        recent_campaigns=recent_campaigns,
        recent_notifications=[
            AgencyNotificationPublic.model_validate(n) for n in notification_models
        ],
    )


# ---------------------------------------------------------------------------
# 2. Client Management
# ---------------------------------------------------------------------------


@router.get("/clients", response_model=list[ClientPublic])
def list_clients(
    search: str | None = None,
    status_filter: str | None = Query(None, alias="status"),
    db: Session = Depends(get_db),
    user: User = Depends(current_agency),
):
    query = select(AgencyClient).where(AgencyClient.agency_id == user.id)

    if search:
        search_pattern = f"%{search.strip().lower()}%"
        query = query.where(
            func.lower(AgencyClient.name).like(search_pattern)
            | func.lower(AgencyClient.email).like(search_pattern)
            | func.lower(func.coalesce(AgencyClient.company, "")).like(search_pattern)
        )

    if status_filter:
        query = query.where(AgencyClient.status == status_filter)

    query = query.order_by(desc(AgencyClient.created_at))
    clients = db.scalars(query).all()

    result = []
    for client in clients:
        creator_cnt = (
            db.scalar(
                select(func.count(AgencyClientCreator.id)).where(
                    AgencyClientCreator.client_id == client.id
                )
            )
            or 0
        )
        campaign_cnt = (
            db.scalar(
                select(func.count(AgencyCampaign.id)).where(
                    AgencyCampaign.client_id == client.id
                )
            )
            or 0
        )
        cp = ClientPublic.model_validate(client)
        cp.creator_count = creator_cnt
        cp.campaign_count = campaign_cnt
        result.append(cp)

    return result


@router.post("/clients", response_model=ClientPublic, status_code=status.HTTP_201_CREATED)
def create_client(
    payload: ClientCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_agency),
):
    email = str(payload.email).strip().lower()

    existing = db.scalar(
        select(AgencyClient).where(
            AgencyClient.agency_id == user.id, AgencyClient.email == email
        )
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A client with this email address already exists in your agency.",
        )

    client = AgencyClient(
        agency_id=user.id,
        name=payload.name,
        email=email,
        phone=payload.phone,
        company=payload.company,
        status=payload.status,
        website=payload.website,
        social_accounts=payload.social_accounts,
        notes=payload.notes,
    )
    db.add(client)
    db.commit()
    db.refresh(client)

    _add_notification(
        db,
        agency_id=user.id,
        title="New Client Added",
        message=f"Client '{client.name}' ({client.email}) was successfully added.",
        notification_type="client",
    )

    cp = ClientPublic.model_validate(client)
    cp.creator_count = 0
    cp.campaign_count = 0
    return cp


@router.get("/clients/{client_id}", response_model=ClientDetail)
def get_client(
    client_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_agency),
):
    client = db.scalar(
        select(AgencyClient).where(
            AgencyClient.id == client_id, AgencyClient.agency_id == user.id
        )
    )
    if not client:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found.")

    # Connected creators
    client_creators = db.scalars(
        select(AgencyClientCreator).where(AgencyClientCreator.client_id == client.id)
    ).all()

    creators_list = []
    for cc in client_creators:
        creator_user = db.get(User, cc.creator_id)
        if not creator_user:
            continue
        yt_conn = db.scalar(
            select(YouTubeConnection).where(YouTubeConnection.user_id == creator_user.id)
        )
        creators_list.append(
            {
                "id": creator_user.id,
                "name": creator_user.full_name,
                "email": creator_user.email,
                "platform": "YouTube" if yt_conn else "General",
                "channel_title": yt_conn.title if yt_conn else None,
                "subscribers": yt_conn.subscriber_count if yt_conn else None,
                "thumbnail_url": yt_conn.thumbnail_url if yt_conn else None,
                "assigned_at": cc.assigned_at.isoformat(),
            }
        )

    # Client campaigns
    campaigns = db.scalars(
        select(AgencyCampaign).where(AgencyCampaign.client_id == client.id)
    ).all()
    campaigns_list = []
    total_budget = 0
    for camp in campaigns:
        total_budget += camp.budget or 0
        campaigns_list.append(
            {
                "id": camp.id,
                "name": camp.name,
                "status": camp.status,
                "budget": camp.budget,
                "currency": camp.currency,
                "start_date": camp.start_date.isoformat() if camp.start_date else None,
                "end_date": camp.end_date.isoformat() if camp.end_date else None,
            }
        )

    detail = ClientDetail.model_validate(client)
    detail.creator_count = len(creators_list)
    detail.campaign_count = len(campaigns_list)
    detail.connected_creators = creators_list
    detail.campaigns = campaigns_list
    detail.total_budget = total_budget
    return detail


@router.put("/clients/{client_id}", response_model=ClientPublic)
def update_client(
    client_id: int,
    payload: ClientUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_agency),
):
    client = db.scalar(
        select(AgencyClient).where(
            AgencyClient.id == client_id, AgencyClient.agency_id == user.id
        )
    )
    if not client:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found.")

    if payload.email is not None:
        email = str(payload.email).strip().lower()
        conflict = db.scalar(
            select(AgencyClient).where(
                AgencyClient.agency_id == user.id,
                AgencyClient.email == email,
                AgencyClient.id != client_id,
            )
        )
        if conflict:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Another client with this email already exists in your agency.",
            )
        client.email = email

    if payload.name is not None:
        clean_name = " ".join(payload.name.split())
        if clean_name:
            client.name = clean_name
    if payload.phone is not None:
        client.phone = payload.phone
    if payload.company is not None:
        client.company = payload.company
    if payload.status is not None:
        client.status = payload.status
    if payload.website is not None:
        client.website = payload.website
    if payload.social_accounts is not None:
        client.social_accounts = payload.social_accounts
    if payload.notes is not None:
        client.notes = payload.notes

    client.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(client)

    creator_cnt = (
        db.scalar(
            select(func.count(AgencyClientCreator.id)).where(
                AgencyClientCreator.client_id == client.id
            )
        )
        or 0
    )
    campaign_cnt = (
        db.scalar(
            select(func.count(AgencyCampaign.id)).where(
                AgencyCampaign.client_id == client.id
            )
        )
        or 0
    )

    cp = ClientPublic.model_validate(client)
    cp.creator_count = creator_cnt
    cp.campaign_count = campaign_cnt
    return cp


@router.delete("/clients/{client_id}", status_code=status.HTTP_200_OK)
def delete_client(
    client_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_agency),
):
    client = db.scalar(
        select(AgencyClient).where(
            AgencyClient.id == client_id, AgencyClient.agency_id == user.id
        )
    )
    if not client:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found.")

    name = client.name
    db.delete(client)
    db.commit()

    _add_notification(
        db,
        agency_id=user.id,
        title="Client Removed",
        message=f"Client '{name}' was removed from your agency.",
        notification_type="client",
    )

    return {"message": f"Client '{name}' deleted successfully."}


@router.post("/clients/{client_id}/creators", status_code=status.HTTP_201_CREATED)
def connect_creator_to_client(
    client_id: int,
    payload: ConnectCreatorRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_agency),
):
    client = db.scalar(
        select(AgencyClient).where(
            AgencyClient.id == client_id, AgencyClient.agency_id == user.id
        )
    )
    if not client:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found.")

    creator = db.get(User, payload.creator_id)
    if not creator or creator.role != "creator":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Creator user not found or is not a registered creator.",
        )

    existing = db.scalar(
        select(AgencyClientCreator).where(
            AgencyClientCreator.client_id == client.id,
            AgencyClientCreator.creator_id == creator.id,
        )
    )
    if existing:
        return {"message": "Creator is already connected to this client."}

    link = AgencyClientCreator(
        client_id=client.id,
        creator_id=creator.id,
    )
    db.add(link)
    db.commit()

    return {"message": f"Creator '{creator.full_name}' connected to client '{client.name}'."}


@router.delete("/clients/{client_id}/creators/{creator_id}", status_code=status.HTTP_200_OK)
def disconnect_creator_from_client(
    client_id: int,
    creator_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_agency),
):
    client = db.scalar(
        select(AgencyClient).where(
            AgencyClient.id == client_id, AgencyClient.agency_id == user.id
        )
    )
    if not client:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found.")

    link = db.scalar(
        select(AgencyClientCreator).where(
            AgencyClientCreator.client_id == client.id,
            AgencyClientCreator.creator_id == creator_id,
        )
    )
    if not link:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Creator is not connected to this client.",
        )

    db.delete(link)
    db.commit()

    return {"message": "Creator disconnected from client successfully."}


# ---------------------------------------------------------------------------
# 3. Creator Management
# ---------------------------------------------------------------------------


def _serialize_creator(db: Session, record: AgencyCreator) -> AgencyCreatorPublic:
    yt_conn = None
    if record.creator_id:
        yt_conn = db.scalar(
            select(YouTubeConnection).where(YouTubeConnection.user_id == record.creator_id)
        )

    return AgencyCreatorPublic(
        id=record.id,
        agency_id=record.agency_id,
        creator_id=record.creator_id,
        creator_name=record.creator_name,
        creator_email=record.creator_email,
        platform=record.platform,
        status=record.status,
        notes=record.notes,
        created_at=record.created_at,
        has_connected_account=bool(yt_conn),
        channel_title=yt_conn.title if yt_conn else None,
        channel_id=yt_conn.channel_id if yt_conn else None,
        subscriber_count=yt_conn.subscriber_count if yt_conn else None,
        video_count=yt_conn.video_count if yt_conn else None,
        view_count=yt_conn.view_count if yt_conn else None,
        thumbnail_url=yt_conn.thumbnail_url if yt_conn else None,
    )


@router.get("/creators", response_model=list[AgencyCreatorPublic])
def list_creators(
    search: str | None = None,
    platform: str | None = None,
    status_filter: str | None = Query(None, alias="status"),
    db: Session = Depends(get_db),
    user: User = Depends(current_agency),
):
    query = select(AgencyCreator).where(AgencyCreator.agency_id == user.id)

    if search:
        search_pattern = f"%{search.strip().lower()}%"
        query = query.where(
            func.lower(AgencyCreator.creator_name).like(search_pattern)
            | func.lower(AgencyCreator.creator_email).like(search_pattern)
        )

    if platform:
        query = query.where(func.lower(AgencyCreator.platform) == platform.lower())

    if status_filter:
        query = query.where(AgencyCreator.status == status_filter)

    query = query.order_by(desc(AgencyCreator.created_at))
    records = db.scalars(query).all()

    return [_serialize_creator(db, r) for r in records]


@router.post("/creators", response_model=AgencyCreatorPublic, status_code=status.HTTP_201_CREATED)
def add_or_invite_creator(
    payload: AgencyCreatorCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_agency),
):
    email = str(payload.creator_email).strip().lower()

    existing = db.scalar(
        select(AgencyCreator).where(
            AgencyCreator.agency_id == user.id, AgencyCreator.creator_email == email
        )
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This creator is already registered or invited in your agency roster.",
        )

    # Link to registered creator user account if one exists with this email
    registered_user = db.scalar(
        select(User).where(User.email == email, User.role == "creator")
    )

    creator_id = registered_user.id if registered_user else None
    creator_name = payload.creator_name or (registered_user.full_name if registered_user else email)

    record = AgencyCreator(
        agency_id=user.id,
        creator_id=creator_id,
        creator_name=creator_name,
        creator_email=email,
        platform=payload.platform,
        status=payload.status,
        notes=payload.notes,
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    _add_notification(
        db,
        agency_id=user.id,
        title="Creator Added to Roster",
        message=f"Creator '{creator_name}' ({email}) was added to your agency.",
        notification_type="invitation",
    )

    return _serialize_creator(db, record)


@router.get("/creators/{id}", response_model=AgencyCreatorDetail)
def get_creator_detail(
    id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_agency),
):
    record = db.scalar(
        select(AgencyCreator).where(AgencyCreator.id == id, AgencyCreator.agency_id == user.id)
    )
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Creator not found.")

    base = _serialize_creator(db, record)

    recent_videos = []
    average_engagement_rate = None

    if record.creator_id:
        yt_conn = db.scalar(
            select(YouTubeConnection).where(YouTubeConnection.user_id == record.creator_id)
        )
        if yt_conn:
            videos = db.scalars(
                select(YouTubeVideo)
                .where(YouTubeVideo.connection_id == yt_conn.id)
                .order_by(desc(YouTubeVideo.published_at))
                .limit(10)
            ).all()

            tot_v = 0
            tot_eng = 0
            for v in videos:
                views = v.view_count or 0
                likes = v.like_count or 0
                comments = v.comment_count or 0
                eng_rate = round(((likes + comments) / views) * 100, 2) if views > 0 else None
                tot_v += views
                tot_eng += likes + comments
                recent_videos.append(
                    {
                        "video_id": v.video_id,
                        "title": v.title,
                        "thumbnail_url": v.thumbnail_url,
                        "published_at": v.published_at.isoformat() if v.published_at else None,
                        "views": views,
                        "likes": likes,
                        "comments": comments,
                        "engagement_rate": eng_rate,
                    }
                )

            if tot_v > 0:
                average_engagement_rate = round((tot_eng / tot_v) * 100, 2)

    # Campaigns assigned to this creator
    campaigns = []
    if record.creator_id:
        c_links = db.scalars(
            select(AgencyCampaignCreator).where(
                AgencyCampaignCreator.creator_id == record.creator_id
            )
        ).all()
        for cl in c_links:
            camp = db.scalar(
                select(AgencyCampaign).where(
                    AgencyCampaign.id == cl.campaign_id, AgencyCampaign.agency_id == user.id
                )
            )
            if camp:
                campaigns.append(
                    {
                        "id": camp.id,
                        "name": camp.name,
                        "status": camp.status,
                        "budget": camp.budget,
                        "assigned_status": cl.status,
                    }
                )

    detail = AgencyCreatorDetail.model_validate(base)
    detail.recent_videos = recent_videos
    detail.average_engagement_rate = average_engagement_rate
    detail.campaigns = campaigns
    return detail


@router.delete("/creators/{id}", status_code=status.HTTP_200_OK)
def remove_creator(
    id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_agency),
):
    record = db.scalar(
        select(AgencyCreator).where(AgencyCreator.id == id, AgencyCreator.agency_id == user.id)
    )
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Creator not found.")

    name = record.creator_name
    db.delete(record)
    db.commit()

    _add_notification(
        db,
        agency_id=user.id,
        title="Creator Removed",
        message=f"Creator '{name}' was removed from your agency roster.",
        notification_type="invitation",
    )

    return {"message": f"Creator '{name}' removed from roster."}


@router.get("/registered-creators")
def list_registered_creators(
    search: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_agency),
):
    """List platform registered creator users so agencies can easily invite or assign them."""
    query = select(User).where(User.role == "creator", User.is_active == True)  # noqa: E712
    if search:
        search_pattern = f"%{search.strip().lower()}%"
        query = query.where(
            func.lower(User.full_name).like(search_pattern)
            | func.lower(User.email).like(search_pattern)
        )
    query = query.order_by(User.full_name).limit(50)
    users = db.scalars(query).all()

    result = []
    for u in users:
        yt_conn = db.scalar(
            select(YouTubeConnection).where(YouTubeConnection.user_id == u.id)
        )
        # Check if already in agency roster
        in_roster = bool(
            db.scalar(
                select(AgencyCreator).where(
                    AgencyCreator.agency_id == user.id, AgencyCreator.creator_id == u.id
                )
            )
        )
        result.append(
            {
                "id": u.id,
                "name": u.full_name,
                "email": u.email,
                "in_roster": in_roster,
                "has_connected_account": bool(yt_conn),
                "platform": "YouTube" if yt_conn else "Platform",
                "channel_title": yt_conn.title if yt_conn else None,
                "subscribers": yt_conn.subscriber_count if yt_conn else None,
                "thumbnail_url": yt_conn.thumbnail_url if yt_conn else None,
            }
        )
    return result


# ---------------------------------------------------------------------------
# 4. Campaign Management
# ---------------------------------------------------------------------------


def _serialize_campaign(db: Session, campaign: AgencyCampaign) -> CampaignPublic:
    client_name = None
    if campaign.client_id:
        client = db.get(AgencyClient, campaign.client_id)
        if client:
            client_name = client.name

    assigned_links = db.scalars(
        select(AgencyCampaignCreator).where(
            AgencyCampaignCreator.campaign_id == campaign.id
        )
    ).all()

    assigned_creators = []
    actual_views = 0
    actual_likes = 0
    actual_comments = 0

    for link in assigned_links:
        creator_user = db.get(User, link.creator_id)
        if not creator_user:
            continue

        yt_conn = db.scalar(
            select(YouTubeConnection).where(YouTubeConnection.user_id == creator_user.id)
        )

        c_views = 0
        if yt_conn:
            # Query views from videos of this connection
            c_views = (
                db.scalar(
                    select(func.coalesce(func.sum(YouTubeVideo.view_count), 0)).where(
                        YouTubeVideo.connection_id == yt_conn.id
                    )
                )
                or 0
            )
            c_likes = (
                db.scalar(
                    select(func.coalesce(func.sum(YouTubeVideo.like_count), 0)).where(
                        YouTubeVideo.connection_id == yt_conn.id
                    )
                )
                or 0
            )
            c_comms = (
                db.scalar(
                    select(func.coalesce(func.sum(YouTubeVideo.comment_count), 0)).where(
                        YouTubeVideo.connection_id == yt_conn.id
                    )
                )
                or 0
            )
            actual_views += int(c_views)
            actual_likes += int(c_likes)
            actual_comments += int(c_comms)

        assigned_creators.append(
            {
                "id": creator_user.id,
                "name": creator_user.full_name,
                "email": creator_user.email,
                "deliverables": link.deliverables,
                "fee": link.fee,
                "status": link.status,
                "views": int(c_views),
                "channel_title": yt_conn.title if yt_conn else None,
            }
        )

    actual_engagement_rate = 0.0
    if actual_views > 0:
        actual_engagement_rate = round(
            ((actual_likes + actual_comments) / actual_views) * 100, 2
        )

    progress_percent = 0.0
    if campaign.target_views and campaign.target_views > 0:
        progress_percent = min(100.0, round((actual_views / campaign.target_views) * 100, 1))
    elif campaign.status == "Completed":
        progress_percent = 100.0
    elif campaign.status == "Active":
        progress_percent = 50.0

    return CampaignPublic(
        id=campaign.id,
        agency_id=campaign.agency_id,
        client_id=campaign.client_id,
        client_name=client_name,
        name=campaign.name,
        description=campaign.description,
        status=campaign.status,
        budget=campaign.budget,
        currency=campaign.currency,
        start_date=campaign.start_date,
        end_date=campaign.end_date,
        target_views=campaign.target_views,
        target_engagement_rate=campaign.target_engagement_rate,
        target_conversions=campaign.target_conversions,
        created_at=campaign.created_at,
        updated_at=campaign.updated_at,
        creator_count=len(assigned_creators),
        assigned_creators=assigned_creators,
        actual_views=actual_views,
        actual_engagement_rate=actual_engagement_rate,
        progress_percent=progress_percent,
    )


@router.get("/campaigns", response_model=list[CampaignPublic])
def list_campaigns(
    status_filter: str | None = Query(None, alias="status"),
    db: Session = Depends(get_db),
    user: User = Depends(current_agency),
):
    query = select(AgencyCampaign).where(AgencyCampaign.agency_id == user.id)
    if status_filter:
        query = query.where(AgencyCampaign.status == status_filter)
    query = query.order_by(desc(AgencyCampaign.created_at))

    campaigns = db.scalars(query).all()
    return [_serialize_campaign(db, c) for c in campaigns]


@router.post("/campaigns", response_model=CampaignPublic, status_code=status.HTTP_201_CREATED)
def create_campaign(
    payload: CampaignCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_agency),
):
    if payload.client_id:
        client = db.scalar(
            select(AgencyClient).where(
                AgencyClient.id == payload.client_id, AgencyClient.agency_id == user.id
            )
        )
        if not client:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Selected client was not found in your agency.",
            )

    campaign = AgencyCampaign(
        agency_id=user.id,
        client_id=payload.client_id,
        name=payload.name.strip(),
        description=payload.description,
        status=payload.status,
        budget=payload.budget,
        currency=payload.currency,
        start_date=payload.start_date,
        end_date=payload.end_date,
        target_views=payload.target_views,
        target_engagement_rate=payload.target_engagement_rate,
        target_conversions=payload.target_conversions,
    )
    db.add(campaign)
    db.commit()
    db.refresh(campaign)

    # Assign creators
    for cid in payload.creator_ids:
        creator_user = db.get(User, cid)
        if creator_user and creator_user.role == "creator":
            link = AgencyCampaignCreator(
                campaign_id=campaign.id,
                creator_id=cid,
                status="Assigned",
            )
            db.add(link)

    db.commit()

    _add_notification(
        db,
        agency_id=user.id,
        title="Campaign Created",
        message=f"Campaign '{campaign.name}' was created with status '{campaign.status}'.",
        notification_type="campaign",
    )

    return _serialize_campaign(db, campaign)


@router.get("/campaigns/{campaign_id}", response_model=CampaignDetail)
def get_campaign(
    campaign_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_agency),
):
    campaign = db.scalar(
        select(AgencyCampaign).where(
            AgencyCampaign.id == campaign_id, AgencyCampaign.agency_id == user.id
        )
    )
    if not campaign:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found.")

    cp = _serialize_campaign(db, campaign)
    detail = CampaignDetail.model_validate(cp)

    if campaign.client_id:
        client = db.get(AgencyClient, campaign.client_id)
        if client:
            detail.client = ClientPublic.model_validate(client)

    return detail


@router.put("/campaigns/{campaign_id}", response_model=CampaignPublic)
def update_campaign(
    campaign_id: int,
    payload: CampaignUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_agency),
):
    campaign = db.scalar(
        select(AgencyCampaign).where(
            AgencyCampaign.id == campaign_id, AgencyCampaign.agency_id == user.id
        )
    )
    if not campaign:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found.")

    old_status = campaign.status

    if payload.name is not None:
        clean_name = payload.name.strip()
        if clean_name:
            campaign.name = clean_name
    if payload.client_id is not None:
        if payload.client_id == 0:
            campaign.client_id = None
        else:
            client = db.scalar(
                select(AgencyClient).where(
                    AgencyClient.id == payload.client_id, AgencyClient.agency_id == user.id
                )
            )
            if not client:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Client not found in your agency."
                )
            campaign.client_id = payload.client_id

    if payload.description is not None:
        campaign.description = payload.description
    if payload.status is not None:
        campaign.status = payload.status
    if payload.budget is not None:
        campaign.budget = payload.budget
    if payload.currency is not None:
        campaign.currency = payload.currency
    if payload.start_date is not None:
        campaign.start_date = payload.start_date
    if payload.end_date is not None:
        campaign.end_date = payload.end_date
    if payload.target_views is not None:
        campaign.target_views = payload.target_views
    if payload.target_engagement_rate is not None:
        campaign.target_engagement_rate = payload.target_engagement_rate
    if payload.target_conversions is not None:
        campaign.target_conversions = payload.target_conversions

    campaign.updated_at = datetime.now(timezone.utc)

    # Update creator assignments if provided
    if payload.creator_ids is not None:
        # Delete existing links
        existing_links = db.scalars(
            select(AgencyCampaignCreator).where(
                AgencyCampaignCreator.campaign_id == campaign.id
            )
        ).all()
        for el in existing_links:
            db.delete(el)

        for cid in payload.creator_ids:
            creator_user = db.get(User, cid)
            if creator_user and creator_user.role == "creator":
                link = AgencyCampaignCreator(
                    campaign_id=campaign.id,
                    creator_id=cid,
                    status="Assigned",
                )
                db.add(link)

    db.commit()
    db.refresh(campaign)

    if payload.status is not None and payload.status != old_status:
        _add_notification(
            db,
            agency_id=user.id,
            title="Campaign Status Updated",
            message=f"Campaign '{campaign.name}' changed status from {old_status} to {campaign.status}.",
            notification_type="campaign",
        )

    return _serialize_campaign(db, campaign)


@router.delete("/campaigns/{campaign_id}", status_code=status.HTTP_200_OK)
def delete_campaign(
    campaign_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_agency),
):
    campaign = db.scalar(
        select(AgencyCampaign).where(
            AgencyCampaign.id == campaign_id, AgencyCampaign.agency_id == user.id
        )
    )
    if not campaign:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found.")

    name = campaign.name
    db.delete(campaign)
    db.commit()

    _add_notification(
        db,
        agency_id=user.id,
        title="Campaign Deleted",
        message=f"Campaign '{name}' was deleted.",
        notification_type="campaign",
    )

    return {"message": f"Campaign '{name}' deleted successfully."}


# ---------------------------------------------------------------------------
# 5. Agency Analytics
# ---------------------------------------------------------------------------


@router.get("/analytics", response_model=AgencyAnalyticsResponse)
def get_analytics(
    range_filter: str = Query("30d", alias="range"),
    db: Session = Depends(get_db),
    user: User = Depends(current_agency),
):
    roster_creator_ids = db.scalars(
        select(AgencyCreator.creator_id).where(
            AgencyCreator.agency_id == user.id, AgencyCreator.creator_id.isnot(None)
        )
    ).all()

    connections = []
    if roster_creator_ids:
        connections = db.scalars(
            select(YouTubeConnection).where(YouTubeConnection.user_id.in_(roster_creator_ids))
        ).all()

    connection_ids = [c.id for c in connections]

    total_views = 0
    total_likes = 0
    total_comments = 0
    total_reach = None

    if connections:
        has_reach = False
        reach_sum = 0
        for conn in connections:
            if conn.subscriber_count is not None:
                has_reach = True
                reach_sum += conn.subscriber_count
        if has_reach:
            total_reach = reach_sum

    all_videos = []
    if connection_ids:
        all_videos = db.scalars(
            select(YouTubeVideo)
            .where(YouTubeVideo.connection_id.in_(connection_ids))
            .order_by(desc(YouTubeVideo.view_count))
        ).all()

        for v in all_videos:
            total_views += v.view_count or 0
            total_likes += v.like_count or 0
            total_comments += v.comment_count or 0

    if total_views == 0 and connections:
        chan_views = sum(c.view_count or 0 for c in connections)
        if chan_views > 0:
            total_views = chan_views

    total_engagement = total_likes + total_comments
    average_engagement_rate = 0.0
    if total_views > 0:
        average_engagement_rate = round((total_engagement / total_views) * 100, 2)

    # Creator comparison
    creator_comparison = []
    top_creators = []
    for creator_record in db.scalars(
        select(AgencyCreator).where(AgencyCreator.agency_id == user.id)
    ).all():
        subs = 0
        v_views = 0
        v_eng_rate = 0.0
        v_count = 0
        if creator_record.creator_id:
            yt = db.scalar(
                select(YouTubeConnection).where(
                    YouTubeConnection.user_id == creator_record.creator_id
                )
            )
            if yt:
                subs = yt.subscriber_count or 0
                v_count = yt.video_count or 0
                v_stats = db.execute(
                    select(
                        func.coalesce(func.sum(YouTubeVideo.view_count), 0),
                        func.coalesce(func.sum(YouTubeVideo.like_count), 0),
                        func.coalesce(func.sum(YouTubeVideo.comment_count), 0),
                    ).where(YouTubeVideo.connection_id == yt.id)
                ).first()
                if v_stats:
                    v_views = int(v_stats[0])
                    if v_views > 0:
                        v_eng_rate = round(
                            ((int(v_stats[1]) + int(v_stats[2])) / v_views) * 100, 2
                        )
                elif yt.view_count:
                    v_views = yt.view_count

        creator_data = {
            "name": creator_record.creator_name,
            "platform": creator_record.platform,
            "subscribers": subs,
            "views": v_views,
            "engagement_rate": v_eng_rate,
            "videos": v_count,
        }
        creator_comparison.append(creator_data)
        top_creators.append(creator_data)

    top_creators.sort(key=lambda x: (x["subscribers"], x["views"]), reverse=True)

    # Campaign comparison
    campaign_comparison = []
    campaigns = db.scalars(
        select(AgencyCampaign).where(AgencyCampaign.agency_id == user.id)
    ).all()
    for camp in campaigns:
        serialized = _serialize_campaign(db, camp)
        campaign_comparison.append(
            {
                "name": camp.name,
                "status": camp.status,
                "budget": camp.budget or 0,
                "views": serialized.actual_views,
                "target_views": camp.target_views or 0,
                "progress": serialized.progress_percent,
                "engagement_rate": serialized.actual_engagement_rate,
            }
        )

    # Top Content
    top_content = []
    for v in all_videos[:10]:
        views = v.view_count or 0
        likes = v.like_count or 0
        comms = v.comment_count or 0
        eng = round(((likes + comms) / views) * 100, 2) if views > 0 else 0.0
        top_content.append(
            {
                "title": v.title,
                "thumbnail_url": v.thumbnail_url,
                "views": views,
                "likes": likes,
                "comments": comms,
                "engagement_rate": eng,
                "published_at": v.published_at.strftime("%b %d, %Y") if v.published_at else "",
            }
        )

    # Audience growth & Trends from YouTubeSnapshot
    days = 30
    if range_filter == "7d":
        days = 7
    elif range_filter == "90d":
        days = 90

    cutoff = date.today() - timedelta(days=days)
    snapshots = []
    if connection_ids:
        snapshots = db.scalars(
            select(YouTubeSnapshot)
            .where(
                YouTubeSnapshot.connection_id.in_(connection_ids),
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
        date_map: dict[str, dict] = {}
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

    return AgencyAnalyticsResponse(
        total_views=total_views,
        total_engagement=total_engagement,
        average_engagement_rate=average_engagement_rate,
        total_reach=total_reach,
        creator_comparison=creator_comparison,
        campaign_comparison=campaign_comparison,
        top_creators=top_creators[:5],
        top_content=top_content,
        audience_growth=audience_growth,
        trends_7d=trends_7d,
        trends_30d=trends_30d,
        trends_90d=trends_90d,
        has_historical_data=has_historical_data,
    )


# ---------------------------------------------------------------------------
# 6. Reports & CSV Export
# ---------------------------------------------------------------------------


def _generate_report_data(
    db: Session,
    user: User,
    report_type: str = "all",
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict:
    rows = []
    total_views = 0
    total_likes = 0
    total_comments = 0
    total_reach = 0

    if report_type in ("campaign", "all"):
        query = select(AgencyCampaign).where(AgencyCampaign.agency_id == user.id)
        if start_date:
            query = query.where(AgencyCampaign.start_date >= start_date)
        if end_date:
            query = query.where(AgencyCampaign.end_date <= end_date)
        campaigns = db.scalars(query).all()

        for c in campaigns:
            sc = _serialize_campaign(db, c)
            total_views += sc.actual_views
            rows.append(
                {
                    "category": "Campaign",
                    "name": c.name,
                    "status": c.status,
                    "budget": f"{c.budget or 0} {c.currency}",
                    "client": sc.client_name or "N/A",
                    "views": sc.actual_views,
                    "likes": "N/A",
                    "comments": "N/A",
                    "engagement_rate": f"{sc.actual_engagement_rate}%",
                    "reach": "N/A",
                }
            )

    if report_type in ("creator", "all"):
        creators = db.scalars(
            select(AgencyCreator).where(AgencyCreator.agency_id == user.id)
        ).all()
        for cr in creators:
            sc = _serialize_creator(db, cr)
            views = sc.view_count or 0
            subs = sc.subscriber_count or 0
            total_views += views
            total_reach += subs
            rows.append(
                {
                    "category": "Creator",
                    "name": cr.creator_name,
                    "status": cr.status,
                    "budget": "N/A",
                    "client": "N/A",
                    "views": views,
                    "likes": "N/A",
                    "comments": "N/A",
                    "engagement_rate": "N/A",
                    "reach": subs,
                }
            )

    if report_type in ("client", "all"):
        clients = db.scalars(
            select(AgencyClient).where(AgencyClient.agency_id == user.id)
        ).all()
        for cl in clients:
            camp_cnt = (
                db.scalar(
                    select(func.count(AgencyCampaign.id)).where(
                        AgencyCampaign.client_id == cl.id
                    )
                )
                or 0
            )
            rows.append(
                {
                    "category": "Client",
                    "name": cl.name,
                    "status": cl.status,
                    "budget": "N/A",
                    "client": cl.company or cl.name,
                    "views": "N/A",
                    "likes": "N/A",
                    "comments": "N/A",
                    "engagement_rate": "N/A",
                    "reach": "N/A",
                    "campaigns": camp_cnt,
                }
            )

    total_engagement = total_likes + total_comments
    avg_eng = round((total_engagement / total_views) * 100, 2) if total_views > 0 else 0.0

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


@router.get("/reports", response_model=ReportSummaryResponse)
def get_reports(
    report_type: str = Query("all"),
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_agency),
):
    data = _generate_report_data(
        db, user, report_type=report_type, start_date=start_date, end_date=end_date
    )
    return ReportSummaryResponse(**data)


@router.get("/reports/export")
def export_reports_csv(
    report_type: str = Query("all"),
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_agency),
):
    data = _generate_report_data(
        db, user, report_type=report_type, start_date=start_date, end_date=end_date
    )

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(["CreatorIQ - Agency Performance Report"])
    writer.writerow(["Generated At", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")])
    writer.writerow(["Report Type", report_type.upper()])
    if start_date:
        writer.writerow(["Start Date", start_date.isoformat()])
    if end_date:
        writer.writerow(["End Date", end_date.isoformat()])
    writer.writerow([])
    writer.writerow(["Category", "Name", "Status", "Client", "Budget", "Views", "Reach", "Engagement Rate"])

    for r in data["rows"]:
        writer.writerow(
            [
                r.get("category", ""),
                r.get("name", ""),
                r.get("status", ""),
                r.get("client", ""),
                r.get("budget", ""),
                r.get("views", ""),
                r.get("reach", ""),
                r.get("engagement_rate", ""),
            ]
        )

    output.seek(0)
    filename = f"agency_report_{report_type}_{date.today().isoformat()}.csv"

    return StreamingResponse(
        io.BytesIO(output.getvalue().encode("utf-8")),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------------------------------------------------------------------------
# 7. Notifications
# ---------------------------------------------------------------------------


@router.get("/notifications")
def get_notifications(
    db: Session = Depends(get_db),
    user: User = Depends(current_agency),
):
    notifications = db.scalars(
        select(AgencyNotification)
        .where(AgencyNotification.agency_id == user.id)
        .order_by(desc(AgencyNotification.created_at))
        .limit(30)
    ).all()

    unread_count = (
        db.scalar(
            select(func.count(AgencyNotification.id)).where(
                AgencyNotification.agency_id == user.id, AgencyNotification.is_read == False  # noqa: E712
            )
        )
        or 0
    )

    return {
        "items": [AgencyNotificationPublic.model_validate(n) for n in notifications],
        "unread_count": unread_count,
    }


@router.put("/notifications/{notification_id}/read", status_code=status.HTTP_200_OK)
def mark_notification_read(
    notification_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_agency),
):
    item = db.scalar(
        select(AgencyNotification).where(
            AgencyNotification.id == notification_id, AgencyNotification.agency_id == user.id
        )
    )
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")

    item.is_read = True
    db.commit()
    return {"message": "Notification marked as read."}


@router.post("/notifications/read-all", status_code=status.HTTP_200_OK)
def mark_all_notifications_read(
    db: Session = Depends(get_db),
    user: User = Depends(current_agency),
):
    items = db.scalars(
        select(AgencyNotification).where(
            AgencyNotification.agency_id == user.id, AgencyNotification.is_read == False  # noqa: E712
        )
    ).all()

    for item in items:
        item.is_read = True

    db.commit()
    return {"message": "All notifications marked as read."}


# ---------------------------------------------------------------------------
# 8. Agency Settings & Password Change
# ---------------------------------------------------------------------------


@router.get("/settings", response_model=AgencySettingsResponse)
def get_settings(
    db: Session = Depends(get_db),
    user: User = Depends(current_agency),
):
    profile = _get_or_create_agency_profile(db, user)

    return AgencySettingsResponse(
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        agency_name=profile.agency_name,
        website=profile.website,
        description=profile.description,
        contact_number=profile.contact_number,
        email_notifications=user.email_notifications,
        theme_preference=user.theme_preference,
    )


@router.put("/settings", response_model=AgencySettingsResponse)
def update_settings(
    payload: AgencySettingsUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_agency),
):
    profile = _get_or_create_agency_profile(db, user)

    if payload.agency_name is not None:
        clean = " ".join(payload.agency_name.split())
        if clean:
            profile.agency_name = clean
    if payload.website is not None:
        profile.website = payload.website
    if payload.description is not None:
        profile.description = payload.description
    if payload.contact_number is not None:
        profile.contact_number = payload.contact_number

    if payload.full_name is not None:
        clean_user_name = " ".join(payload.full_name.split())
        if clean_user_name:
            user.full_name = clean_user_name
    if payload.email_notifications is not None:
        user.email_notifications = payload.email_notifications
    if payload.theme_preference is not None:
        user.theme_preference = payload.theme_preference

    db.commit()
    db.refresh(profile)
    db.refresh(user)

    return AgencySettingsResponse(
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        agency_name=profile.agency_name,
        website=profile.website,
        description=profile.description,
        contact_number=profile.contact_number,
        email_notifications=user.email_notifications,
        theme_preference=user.theme_preference,
    )


@router.put("/change-password", status_code=status.HTTP_200_OK)
def change_password(
    payload: ChangePasswordRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_agency),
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
        agency_id=user.id,
        title="Password Changed",
        message="Your account password was successfully updated.",
        notification_type="general",
    )

    return {"message": "Password changed successfully."}

