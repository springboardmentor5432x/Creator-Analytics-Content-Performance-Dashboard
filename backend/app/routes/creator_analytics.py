"""Creator-scoped YouTube public analytics endpoints.

These endpoints use the authenticated creator's saved channel ID. They return only
public YouTube Data API fields; private YouTube Analytics data requires OAuth.
"""
import json
import re
from datetime import date
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.core.config import settings
from app.database import get_db
from app.models.profile import CreatorProfile
from app.models.user import User
from app.models.youtube_snapshot import YouTubeAnalyticsSnapshot

router = APIRouter(prefix="/api/creator/analytics", tags=["Creator Analytics"])


class YouTubeConnectRequest(BaseModel):
    channel_id: str = Field(min_length=3, max_length=100)


def _require_creator(user: User) -> None:
    if not user.role or user.role.name != "creator":
        raise HTTPException(status_code=403, detail="Creator access required")


def _youtube_get(resource: str, params: dict) -> dict:
    if not settings.YOUTUBE_API_KEY:
        raise HTTPException(status_code=503, detail="YouTube API key is not configured on the server")
    query = urlencode({**params, "key": settings.YOUTUBE_API_KEY})
    url = f"https://www.googleapis.com/youtube/v3/{resource}?{query}"
    try:
        with urlopen(url, timeout=15) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        if exc.code == 403:
            raise HTTPException(status_code=502, detail="YouTube API rejected the request. Check API key restrictions and quota.") from exc
        raise HTTPException(status_code=502, detail="YouTube API request failed") from exc
    except (URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=502, detail="Could not retrieve data from YouTube") from exc


def _get_profile(db: Session, user: User) -> CreatorProfile:
    profile = db.query(CreatorProfile).filter(CreatorProfile.user_id == user.id).first()
    if profile is None:
        raise HTTPException(status_code=404, detail="Creator profile not found. Complete your creator profile first.")
    return profile


@router.get("/youtube")
def get_creator_youtube_analytics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_creator(current_user)
    profile = _get_profile(db, current_user)
    channel_id = profile.youtube_channel_id
    if not channel_id:
        return {"connected": False, "message": "Connect your YouTube channel to load live public statistics."}

    channel_result = _youtube_get("channels", {"part": "snippet,statistics", "id": channel_id})
    channels = channel_result.get("items", [])
    if not channels:
        raise HTTPException(status_code=404, detail="Saved YouTube channel was not found. Check the channel ID and reconnect.")
    channel = channels[0]
    snippet = channel.get("snippet", {})
    stats = channel.get("statistics", {})

    search_result = _youtube_get("search", {
        "part": "snippet", "channelId": channel_id, "type": "video", "order": "date", "maxResults": 10,
    })
    video_ids = [item.get("id", {}).get("videoId") for item in search_result.get("items", []) if item.get("id", {}).get("videoId")]
    videos = []
    if video_ids:
        video_result = _youtube_get("videos", {"part": "snippet,statistics", "id": ",".join(video_ids)})
        for item in video_result.get("items", []):
            s = item.get("snippet", {})
            st = item.get("statistics", {})
            thumbs = s.get("thumbnails", {})
            thumb = thumbs.get("high") or thumbs.get("medium") or thumbs.get("default") or {}
            views = int(st.get("viewCount", 0) or 0)
            likes = int(st.get("likeCount", 0) or 0)
            comments = int(st.get("commentCount", 0) or 0)
            videos.append({
                "video_id": item.get("id"), "title": s.get("title", "Untitled video"),
                "published_at": s.get("publishedAt"), "thumbnail_url": thumb.get("url"),
                "views": views, "likes": likes, "comments": comments,
                "engagement_rate": round((likes + comments) * 100 / views, 2) if views else 0,
                "video_url": f"https://www.youtube.com/watch?v={item.get('id')}",
            })
    videos.sort(key=lambda x: x["views"], reverse=True)
    total_views = int(stats.get("viewCount", 0) or 0)
    total_likes = sum(v["likes"] for v in videos)
    total_comments = sum(v["comments"] for v in videos)

    # Store at most one snapshot per creator/channel per calendar day.
    # This records history from the day tracking starts; it cannot reconstruct older counts.
    today = date.today()
    subscribers = None if stats.get("hiddenSubscriberCount") else int(stats.get("subscriberCount", 0) or 0)
    snapshot = db.query(YouTubeAnalyticsSnapshot).filter(
        YouTubeAnalyticsSnapshot.user_id == current_user.id,
        YouTubeAnalyticsSnapshot.channel_id == channel_id,
        YouTubeAnalyticsSnapshot.snapshot_date == today,
    ).first()
    if snapshot is None:
        snapshot = YouTubeAnalyticsSnapshot(
            user_id=current_user.id,
            channel_id=channel_id,
            snapshot_date=today,
            subscriber_count=subscribers,
            total_channel_views=total_views,
            video_count=int(stats.get("videoCount", 0) or 0),
        )
        db.add(snapshot)
    else:
        snapshot.subscriber_count = subscribers
        snapshot.total_channel_views = total_views
        snapshot.video_count = int(stats.get("videoCount", 0) or 0)
    db.commit()

    history_rows = db.query(YouTubeAnalyticsSnapshot).filter(
        YouTubeAnalyticsSnapshot.user_id == current_user.id,
        YouTubeAnalyticsSnapshot.channel_id == channel_id,
    ).order_by(YouTubeAnalyticsSnapshot.snapshot_date.asc()).limit(90).all()
    history = [{
        "date": row.snapshot_date.isoformat(),
        "subscribers": row.subscriber_count,
        "channel_views": row.total_channel_views,
        "video_count": row.video_count,
    } for row in history_rows]

    return {
        "connected": True,
        "data_mode": "live_public_data",
        "channel": {
            "id": channel.get("id"), "title": snippet.get("title"),
            "description": snippet.get("description"), "thumbnail_url": (snippet.get("thumbnails", {}).get("default") or {}).get("url"),
            "subscribers": subscribers,
            "subscriber_count_hidden": bool(stats.get("hiddenSubscriberCount")),
            "total_channel_views": total_views, "video_count": int(stats.get("videoCount", 0) or 0),
        },
        "summary": {
            "total_followers": subscribers,
            "total_channel_views": total_views, "recent_video_count": len(videos),
            "recent_video_views": sum(v["views"] for v in videos),
            "recent_video_likes": total_likes, "recent_video_comments": total_comments,
            "shares": None, "follower_growth_history": None, "audience_demographics": None,
        },
        "videos": videos,
        "follower_growth_history": history,
        "limitations": [
            "Public YouTube Data API does not provide shares, historical follower growth, or age/gender audience demographics.",
            "Video likes and comments above are for the latest 10 videos and may be hidden by the channel owner.",
            "Private channel analytics require channel-owner OAuth authorization through YouTube Analytics API.",
        ],
    }


@router.post("/youtube/connect", status_code=status.HTTP_200_OK)
def connect_creator_youtube(
    payload: YouTubeConnectRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_creator(current_user)
    profile = _get_profile(db, current_user)
    channel_id = payload.channel_id.strip()
    # Accept a channel ID, not an arbitrary URL or handle. This keeps input predictable.
    if not re.fullmatch(r"[A-Za-z0-9_-]{3,100}", channel_id):
        raise HTTPException(status_code=422, detail="Enter a valid YouTube channel ID (not a video URL or channel handle).")
    result = _youtube_get("channels", {"part": "snippet,statistics", "id": channel_id})
    if not result.get("items"):
        raise HTTPException(status_code=404, detail="YouTube channel not found. Check the channel ID.")
    profile.youtube_channel_id = channel_id
    db.add(profile)
    db.commit()
    return {"connected": True, "channel_id": channel_id, "channel_title": result["items"][0].get("snippet", {}).get("title"), "message": "YouTube channel ID saved. Public statistics are now available."}


@router.delete("/youtube/connect")
def disconnect_creator_youtube(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_creator(current_user)
    profile = _get_profile(db, current_user)
    profile.youtube_channel_id = None
    db.add(profile)
    db.commit()
    return {"connected": False, "message": "YouTube channel disconnected."}
