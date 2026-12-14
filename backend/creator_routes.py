"""Creator dashboard routes (new file).

Saves a daily follower snapshot for each connected social account and returns
that history for the Follower Growth chart. It uses the existing
audience_analytics table, so no new tables are needed, and it does not change
any existing API.
"""

import os
import re
import traceback
from datetime import date, timedelta
from typing import Optional

import jwt
import requests
from fastapi import APIRouter, Header, HTTPException, status
from google.auth.transport.requests import Request as GoogleAuthRequest
from google.oauth2.credentials import Credentials
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from database import engine
from instagram_service import get_instagram_profile
from youtube_service import get_my_youtube_channel


router = APIRouter(prefix="/api/creator", tags=["Creator"])

JWT_ALGORITHM = "HS256"


def _get_user_id(authorization: Optional[str]) -> int:
    """Return the logged-in CreatorIQ user id from the Bearer token."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer access token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    secret = os.getenv("JWT_SECRET_KEY")
    if not secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="JWT authentication is not configured.",
        )

    try:
        payload = jwt.decode(
            authorization[7:].strip(),
            secret,
            algorithms=[JWT_ALGORITHM],
        )
        return int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def _fetch_live_followers(account) -> Optional[int]:
    """Ask the platform for the current follower count.

    Returns None when the platform cannot be reached, so the caller can fall
    back to the follower count already saved in the database.
    """
    platform = str(account["platform"] or "").lower()

    if platform == "youtube":
        credentials = Credentials(
            token=account["access_token"],
            refresh_token=account["refresh_token"],
            token_uri="https://oauth2.googleapis.com/token",
            client_id=os.getenv("YOUTUBE_CLIENT_ID"),
            client_secret=os.getenv("YOUTUBE_CLIENT_SECRET"),
            scopes=["https://www.googleapis.com/auth/youtube.readonly"],
        )
        if account["token_expires_at"]:
            credentials.expiry = account["token_expires_at"]

        if not credentials.valid:
            if not credentials.refresh_token:
                return None
            credentials.refresh(GoogleAuthRequest())
            with engine.begin() as connection:
                connection.execute(
                    text("""
                        UPDATE social_accounts
                        SET access_token = :access_token,
                            token_expires_at = :token_expires_at
                        WHERE account_id = :account_id
                    """),
                    {
                        "access_token": credentials.token,
                        "token_expires_at": credentials.expiry,
                        "account_id": account["account_id"],
                    },
                )

        channel = get_my_youtube_channel(credentials)
        if not channel or channel.get("subscribers_hidden"):
            return None
        return int(channel.get("subscribers", 0))

    if platform == "instagram":
        profile = get_instagram_profile(
            account["access_token"],
            str(account["platform_user_id"]),
        )
        return int(profile.get("followers_count") or 0)

    return None


@router.post("/follower-snapshot")
def record_follower_snapshot(authorization: Optional[str] = Header(default=None)):
    """Save today's follower count for every connected account of this user."""
    user_id = _get_user_id(authorization)
    today = date.today()

    try:
        with engine.connect() as connection:
            accounts = connection.execute(
                text("""
                    SELECT sa.account_id, sa.platform, sa.platform_user_id,
                           sa.followers, sa.access_token, sa.refresh_token,
                           sa.token_expires_at
                    FROM social_accounts sa
                    JOIN creators c ON c.creator_id = sa.creator_id
                    WHERE c.user_id = :user_id
                      AND sa.is_active = TRUE
                    ORDER BY sa.account_id
                """),
                {"user_id": user_id},
            ).mappings().all()
    except SQLAlchemyError:
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not read connected accounts.",
        )

    saved = 0
    for account in accounts:
        live_followers = None
        try:
            live_followers = _fetch_live_followers(account)
        except Exception:
            # A platform problem must not stop the snapshot; use the stored value.
            traceback.print_exc()

        followers = (
            live_followers
            if live_followers is not None
            else int(account["followers"] or 0)
        )

        try:
            with engine.begin() as connection:
                if live_followers is not None:
                    connection.execute(
                        text("""
                            UPDATE social_accounts
                            SET followers = :followers
                            WHERE account_id = :account_id
                        """),
                        {"followers": followers, "account_id": account["account_id"]},
                    )

                updated = connection.execute(
                    text("""
                        UPDATE audience_analytics
                        SET followers = :followers
                        WHERE account_id = :account_id AND date = :today
                    """),
                    {
                        "followers": followers,
                        "account_id": account["account_id"],
                        "today": today,
                    },
                ).rowcount

                if not updated:
                    connection.execute(
                        text("""
                            INSERT INTO audience_analytics
                                (account_id, date, followers, following,
                                 impressions, reach, profile_visits,
                                 active_hours)
                            VALUES
                                (:account_id, :today, :followers, 0,
                                 0, 0, 0, '{}'::jsonb)
                        """),
                        {
                            "account_id": account["account_id"],
                            "today": today,
                            "followers": followers,
                        },
                    )
            saved += 1
        except SQLAlchemyError:
            traceback.print_exc()

    return {"message": "Follower snapshot saved.", "accounts_saved": saved}


@router.get("/follower-growth")
def get_follower_growth(
    days: int = 30,
    authorization: Optional[str] = Header(default=None),
):
    """Return saved follower history (all connected accounts combined) by day."""
    user_id = _get_user_id(authorization)

    if not 1 <= days <= 365:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="days must be between 1 and 365.",
        )

    since = date.today() - timedelta(days=days)

    try:
        with engine.connect() as connection:
            rows = connection.execute(
                text("""
                    SELECT aa.date, COALESCE(SUM(aa.followers), 0) AS followers
                    FROM audience_analytics aa
                    JOIN social_accounts sa ON sa.account_id = aa.account_id
                    JOIN creators c ON c.creator_id = sa.creator_id
                    WHERE c.user_id = :user_id
                      AND sa.is_active = TRUE
                      AND aa.date >= :since
                    GROUP BY aa.date
                    ORDER BY aa.date
                """),
                {"user_id": user_id, "since": since},
            ).mappings().all()
    except SQLAlchemyError:
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not load follower growth.",
        )

    return {
        "days": days,
        "items": [
            {
                "date": row["date"].isoformat(),
                "month": row["date"].strftime("%d %b"),
                "followers": int(row["followers"]),
            }
            for row in rows
        ],
    }


@router.get("/youtube-channel-videos")
def youtube_channel_videos(
    channel_id: str,
    max_results: int = 10,
    authorization: Optional[str] = Header(default=None),
):
    """Recent public videos (views, likes, comments) of a searched YouTube channel."""
    _get_user_id(authorization)

    if not re.fullmatch(r"[A-Za-z0-9_-]{10,64}", channel_id):
        raise HTTPException(status_code=400, detail="Invalid channel id.")
    if not 1 <= max_results <= 25:
        raise HTTPException(status_code=400, detail="max_results must be between 1 and 25.")

    api_key = os.getenv("YOUTUBE_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="YOUTUBE_API_KEY is missing in backend/.env.",
        )

    base_url = "https://www.googleapis.com/youtube/v3"
    try:
        channel_response = requests.get(
            f"{base_url}/channels",
            params={"part": "contentDetails", "id": channel_id, "key": api_key},
            timeout=15,
        )
        channel_response.raise_for_status()
        channels = channel_response.json().get("items", [])
        uploads_playlist = (
            channels[0].get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
            if channels else None
        )
        if not uploads_playlist:
            return {"channel_id": channel_id, "videos": []}

        playlist_response = requests.get(
            f"{base_url}/playlistItems",
            params={
                "part": "contentDetails",
                "playlistId": uploads_playlist,
                "maxResults": max_results,
                "key": api_key,
            },
            timeout=15,
        )
        playlist_response.raise_for_status()
        video_ids = [
            item.get("contentDetails", {}).get("videoId")
            for item in playlist_response.json().get("items", [])
            if item.get("contentDetails", {}).get("videoId")
        ]
        if not video_ids:
            return {"channel_id": channel_id, "videos": []}

        videos_response = requests.get(
            f"{base_url}/videos",
            params={"part": "statistics,snippet", "id": ",".join(video_ids), "key": api_key},
            timeout=15,
        )
        videos_response.raise_for_status()
        by_id = {item["id"]: item for item in videos_response.json().get("items", [])}

        videos = []
        for video_id in video_ids:
            item = by_id.get(video_id)
            if not item:
                continue
            snippet = item.get("snippet", {})
            statistics = item.get("statistics", {})
            videos.append({
                "video_id": video_id,
                "title": snippet.get("title", "Untitled video"),
                "published_at": snippet.get("publishedAt"),
                "view_count": int(statistics.get("viewCount", 0) or 0),
                "like_count": int(statistics.get("likeCount", 0) or 0),
                "comment_count": int(statistics.get("commentCount", 0) or 0),
                "video_url": f"https://www.youtube.com/watch?v={video_id}",
            })
        return {"channel_id": channel_id, "videos": videos}

    except requests.HTTPError:
        raise HTTPException(
            status_code=502,
            detail="YouTube API rejected the request. Check the API key and quota.",
        )
    except requests.RequestException:
        raise HTTPException(
            status_code=502,
            detail="Could not reach the YouTube Data API.",
        )
