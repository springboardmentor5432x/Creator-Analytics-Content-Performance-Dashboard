
import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.auth.dependencies import get_current_user
from app.core.config import settings
from app.models.user import User

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.campaign import Campaign
from app.schemas.campaign import CampaignCreate
from app.models.content_post import ContentPost
from app.schemas.content_post import ContentPostCreate
from app.models.audience import AudienceRecord
from app.schemas.audience import AudienceRecordCreate
router = APIRouter(prefix="/api/marketing", tags=["Marketing Dashboard"])

def require_marketing_role(current_user):
    if (
        not current_user.role
        or current_user.role.name != "marketing_team"
    ):
        raise HTTPException(
            status_code=403,
            detail="Marketing Team access required",
        )


def campaign_to_dict(campaign):
    return {
        "id": campaign.id,
        "name": campaign.name,
        "platform": campaign.platform,
        "status": campaign.status,
        "reach": campaign.reach,
        "engagement": campaign.engagement,
        "spend": float(campaign.spend or 0),
        "conversions": campaign.conversions,
        "revenue": float(campaign.revenue or 0),
        "description": campaign.description,
        "created_at": (
            campaign.created_at.isoformat()
            if campaign.created_at
            else None
        ),
    }


@router.get("/campaigns")
def list_campaigns(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_marketing_role(current_user)

    campaigns = (
        db.query(Campaign)
        .order_by(Campaign.created_at.desc())
        .all()
    )

    return {
        "count": len(campaigns),
        "campaigns": [
            campaign_to_dict(campaign)
            for campaign in campaigns
        ],
    }


@router.post("/campaigns", status_code=status.HTTP_201_CREATED)
def create_campaign(
    payload: CampaignCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_marketing_role(current_user)

    campaign = Campaign(
        **payload.model_dump(),
        created_by=current_user.id,
    )

    db.add(campaign)
    db.commit()
    db.refresh(campaign)

    return campaign_to_dict(campaign)


@router.get("/dashboard")
def campaign_dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_marketing_role(current_user)

    campaigns = db.query(Campaign).all()

    total_campaigns = len(campaigns)
    active_campaigns = sum(
        1 for campaign in campaigns
        if campaign.status == "Active"
    )
    total_reach = sum(c.reach or 0 for c in campaigns)
    total_engagement = sum(c.engagement or 0 for c in campaigns)
    total_spend = sum(float(c.spend or 0) for c in campaigns)
    total_revenue = sum(float(c.revenue or 0) for c in campaigns)

    roi = (
        round(total_revenue / total_spend, 2)
        if total_spend > 0
        else None
    )

    return {
        "data_mode": "database",
        "stats": {
            "total_campaigns": total_campaigns,
            "active_campaigns": active_campaigns,
            "total_reach": total_reach,
            "total_engagement": total_engagement,
            "total_spend": round(total_spend, 2),
            "roi": roi,
        },
        "campaigns": [
            campaign_to_dict(campaign)
            for campaign in campaigns
        ],
    }

@router.get("/youtube/channel")
def get_youtube_channel(
    channel_id: str = Query(..., min_length=1),
    current_user: User = Depends(get_current_user),
):
    """Fetch public statistics for a YouTube channel."""
    role_name = getattr(getattr(current_user, "role", None), "name", None)

    if role_name != "marketing_team":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Marketing Team role required",
        )

    if not settings.YOUTUBE_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="YouTube API key is not configured",
        )

    params = urlencode(
        {
            "part": "snippet,statistics",
            "id": channel_id,
            "key": settings.YOUTUBE_API_KEY,
        }
    )
    url = f"https://www.googleapis.com/youtube/v3/channels?{params}"

    try:
        with urlopen(url, timeout=15) as response:
            result = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        if exc.code == 404:
            raise HTTPException(
                status_code=502,
                detail="YouTube API endpoint returned an error",
            ) from exc
        raise HTTPException(
            status_code=502,
            detail="YouTube API request failed. Check the API key, permissions, and quota.",
        ) from exc
    except (URLError, TimeoutError, json.JSONDecodeError):
        raise HTTPException(
            status_code=502,
            detail="Could not retrieve data from YouTube",
        )

    items = result.get("items", [])

    if not items:
        raise HTTPException(
            status_code=404,
            detail="No YouTube channel found for this channel ID",
        )

    channel = items[0]
    snippet = channel.get("snippet", {})
    statistics = channel.get("statistics", {})

    return {
        "data_mode": "live_public_data",
        "channel": {
            "id": channel.get("id"),
            "title": snippet.get("title"),
            "description": snippet.get("description"),
            "published_at": snippet.get("publishedAt"),
            "views": statistics.get("viewCount"),
            "subscribers": statistics.get("subscriberCount"),
            "subscriber_count_hidden": statistics.get("hiddenSubscriberCount"),
            "video_count": statistics.get("videoCount"),
        },
    }

@router.get("/youtube/videos")
def get_youtube_videos(
    channel_id: str = Query(..., min_length=1),
    max_results: int = Query(default=5, ge=1, le=10),
    current_user: User = Depends(get_current_user),
):
    """Fetch recent public videos and their available statistics."""
    role_name = getattr(getattr(current_user, "role", None), "name", None)

    if role_name != "marketing_team":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Marketing Team role required",
        )

    if not settings.YOUTUBE_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="YouTube API key is not configured",
        )

    try:
        # Find recent videos belonging to the requested channel.
        search_params = urlencode({
            "part": "snippet",
            "channelId": channel_id,
            "type": "video",
            "order": "date",
            "maxResults": max_results,
            "key": settings.YOUTUBE_API_KEY,
        })

        search_url = (
            "https://www.googleapis.com/youtube/v3/search?"
            + search_params
        )

        with urlopen(search_url, timeout=15) as response:
            search_data = json.loads(response.read().decode("utf-8"))

        items = search_data.get("items", [])
        video_ids = [
            item.get("id", {}).get("videoId")
            for item in items
            if item.get("id", {}).get("videoId")
        ]

        if not video_ids:
            return {
                "data_mode": "live_public_data",
                "channel_id": channel_id,
                "videos": [],
            }

        # Fetch statistics for the discovered videos.
        video_params = urlencode({
            "part": "snippet,statistics",
            "id": ",".join(video_ids),
            "key": settings.YOUTUBE_API_KEY,
        })

        video_url = (
            "https://www.googleapis.com/youtube/v3/videos?"
            + video_params
        )

        with urlopen(video_url, timeout=15) as response:
            video_data = json.loads(response.read().decode("utf-8"))

    except HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail="YouTube API request failed. Check the API key and quota.",
        ) from exc
    except (URLError, TimeoutError, json.JSONDecodeError):
        raise HTTPException(
            status_code=502,
            detail="Could not retrieve videos from YouTube",
        )

    videos = []

    for video in video_data.get("items", []):
        snippet = video.get("snippet", {})
        statistics = video.get("statistics", {})

        thumbnails = snippet.get("thumbnails", {})

        thumbnail = (
            thumbnails.get("high")
            or thumbnails.get("medium")
            or thumbnails.get("default")
            or {}
        )

        videos.append({
            "video_id": video.get("id"),
            "title": snippet.get("title"),
            "description": snippet.get("description"),
            "published_at": snippet.get("publishedAt"),
            "thumbnail_url": thumbnail.get("url"),
            "views": statistics.get("viewCount"),
            "likes": statistics.get("likeCount"),
            "comments": statistics.get("commentCount"),
            "video_url": (
                f"https://www.youtube.com/watch?v={video.get('id')}"
            ),
        })

    return {
        "data_mode": "live_public_data",
        "channel_id": channel_id,
        "count": len(videos),
        "videos": videos,
    }

@router.post("/content-posts", status_code=status.HTTP_201_CREATED)
def create_content_post(
    payload: ContentPostCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_marketing_role(current_user)

    post = ContentPost(
        **payload.model_dump(),
        created_by=current_user.id,
    )

    db.add(post)
    db.commit()
    db.refresh(post)

    return {
        "id": post.id,
        "title": post.title,
        "content_type": post.content_type,
        "platform": post.platform,
        "campaign_id": post.campaign_id,
        "created_at": post.created_at.isoformat() if post.created_at else None,
    }

@router.get("/content-mix")
def get_content_mix(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_marketing_role(current_user)

    content_types = ["Video", "Image", "Reels/Shorts", "Carousel"]

    counts = dict(
        db.query(
            ContentPost.content_type,
            func.count(ContentPost.id),
        )
        .group_by(ContentPost.content_type)
        .all()
    )

    total_posts = sum(counts.values())

    breakdown = []

    for content_type in content_types:
        count = counts.get(content_type, 0)
        percentage = round(count * 100 / total_posts, 1) if total_posts else 0

        breakdown.append({
            "content_type": content_type,
            "count": count,
            "percentage": percentage,
        })

    return {
        "total_posts": total_posts,
        "breakdown": breakdown,
    }

@router.post("/audience-records", status_code=status.HTTP_201_CREATED)
def create_audience_record(
    payload: AudienceRecordCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_marketing_role(current_user)

    record = AudienceRecord(
        **payload.model_dump(),
        created_by=current_user.id,
    )

    db.add(record)
    db.commit()
    db.refresh(record)

    return {
        "id": record.id,
        "country": record.country,
        "audience_count": record.audience_count,
        "platform": record.platform,
        "created_at": record.created_at.isoformat() if record.created_at else None,
    }

@router.get("/audience-by-location")
def get_audience_by_location(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_marketing_role(current_user)

    rows = (
        db.query(
            AudienceRecord.country,
            func.sum(AudienceRecord.audience_count).label("audience_count"),
        )
        .group_by(AudienceRecord.country)
        .order_by(func.sum(AudienceRecord.audience_count).desc())
        .all()
    )

    total_audience = sum(int(row.audience_count or 0) for row in rows)

    locations = [
        {
            "country": row.country,
            "audience_count": int(row.audience_count or 0),
            "percentage": round(
                int(row.audience_count or 0) * 100 / total_audience, 1
            ) if total_audience else 0,
        }
        for row in rows
    ]

    return {
        "total_audience": total_audience,
        "locations": locations,
    }
