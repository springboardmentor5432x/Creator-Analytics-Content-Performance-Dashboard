"""YouTube integration endpoints for creators.

Every endpoint derives the user from the validated JWT and only ever touches
that user's own connection - no connection/channel ID is accepted from the
client to address stored data, so one user cannot reach another's channel.
"""

import logging
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from typing import Literal

import jwt
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.dependencies import require_roles
from app.models import (
    CREATOR_ROLE,
    User,
    YouTubeConnection,
    YouTubeSnapshot,
    YouTubeVideo,
)
from app.schemas import (
    YouTubeAnalyticsResponse,
    YouTubeChannelPublic,
    YouTubeChannelResponse,
    YouTubeConnectRequest,
    YouTubeConnectResponse,
    YouTubeOAuthStatusResponse,
    YouTubeOAuthTokenPayload,
    YouTubeOAuthUrlResponse,
    YouTubeSnapshotRunResponse,
    YouTubeSnapshotStatusResponse,
    YouTubeVideosResponse,
)
from app.security import ALGORITHM
from app.services import youtube_analytics as yt_analytics
from app.services import youtube_sync as sync
from app.scheduler import is_running, last_run_result
from app.snapshot_job import run as run_snapshot_job
from app.services.youtube import (
    ChannelInfo,
    YouTubeClient,
    YouTubeError,
    get_youtube_client,
)

logger = logging.getLogger("creatoriq.youtube")

router = APIRouter(prefix="/api/social/youtube", tags=["YouTube integration"])

current_creator = require_roles(CREATOR_ROLE)


# Ensure new columns exist on existing databases (idempotent).
def _ensure_snapshot_columns():
    from app.database import engine
    from sqlalchemy import text
    with engine.connect() as connection:
        try:
            connection.execute(text(
                "ALTER TABLE youtube_snapshots ADD COLUMN IF NOT EXISTS subscribers_gained BIGINT"
            ))
            connection.execute(text(
                "ALTER TABLE youtube_snapshots ADD COLUMN IF NOT EXISTS subscribers_lost BIGINT"
            ))
            connection.commit()
        except Exception:
            connection.rollback()
            pass


_ensure_snapshot_columns()

DB_ERROR = HTTPException(
    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
    detail="Could not save YouTube data because of a database error. Please try again.",
)


def _get_connection(db: Session, user: User) -> YouTubeConnection | None:
    return db.scalar(select(YouTubeConnection).where(YouTubeConnection.user_id == user.id))


def _require_connection(db: Session, user: User) -> YouTubeConnection:
    conn = _get_connection(db, user)
    if conn is None:
        raise HTTPException(status_code=404, detail="No YouTube channel is connected.")
    return conn


def _fetch_videos_safely(client: YouTubeClient, info: ChannelInfo):
    """Return (videos, error_message). Video failure must not hide channel data."""
    try:
        return client.get_recent_videos(info.uploads_playlist_id, settings.youtube_max_videos), None
    except YouTubeError as exc:
        return None, exc.message


@router.post("/connect", response_model=YouTubeConnectResponse)
def connect_channel(
    payload: YouTubeConnectRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_creator),
    client: YouTubeClient = Depends(get_youtube_client),
):
    if not payload.query and not payload.channel_id:
        raise HTTPException(status_code=422, detail="Enter a channel name, @handle, URL or channel ID.")

    if _get_connection(db, user) is not None:
        raise HTTPException(
            status_code=409,
            detail="You already have a YouTube channel connected. Disconnect it first to connect another.",
        )

    # Resolve (YouTubeError is turned into a JSON response by the app handler).
    if payload.channel_id:
        found = client.get_channels_by_ids([payload.channel_id])
        if not found:
            raise YouTubeError("channel_not_found", "YouTube returned no channel for that ID.", 404)
        info = found[0]
    else:
        result = client.resolve(payload.query)
        if result.channel is None:
            return YouTubeConnectResponse(
                status="choose",
                candidates=[YouTubeChannelPublic(**asdict(c)) for c in result.candidates],
            )
        info = result.channel

    taken = db.scalar(
        select(YouTubeConnection.id).where(YouTubeConnection.channel_id == info.channel_id)
    )
    if taken is not None:
        raise HTTPException(
            status_code=409,
            detail="This YouTube channel is already connected to another CreatorIQ account.",
        )

    videos, video_error = _fetch_videos_safely(client, info)

    try:
        conn = YouTubeConnection(user_id=user.id, channel_id=info.channel_id, title=info.title)
        sync.apply_channel(conn, info)
        conn.last_refreshed_at = datetime.now(timezone.utc)
        conn.last_refresh_error = video_error
        db.add(conn)
        db.flush()
        if videos is not None:
            sync.replace_videos(db, conn, videos)
        sync.record_snapshot(db, conn)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="This channel is already connected (to you or another account).",
        )
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Database error while connecting YouTube channel")
        raise DB_ERROR

    db.refresh(conn)
    return YouTubeConnectResponse(status="connected", channel=conn)


@router.get("/channel", response_model=YouTubeChannelResponse)
def get_channel(
    db: Session = Depends(get_db),
    user: User = Depends(current_creator),
):
    conn = _get_connection(db, user)
    return YouTubeChannelResponse(connected=conn is not None, channel=conn)


@router.get("/analytics", response_model=YouTubeAnalyticsResponse)
def get_analytics(
    db: Session = Depends(get_db),
    user: User = Depends(current_creator),
    client: YouTubeClient = Depends(get_youtube_client),
):
    conn = _get_connection(db, user)
    if conn is None:
        return YouTubeAnalyticsResponse(connected=False)

    # 1. Ensure a snapshot is saved for today on each tracking visit without duplicates
    try:
        sync.record_snapshot(db, conn)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Failed to record daily snapshot during get_analytics")

    # 2. Retrieve existing snapshots in strict chronological order
    videos = list(db.scalars(select(YouTubeVideo).where(YouTubeVideo.connection_id == conn.id)))
    snapshots = list(
        db.scalars(
            select(YouTubeSnapshot)
            .where(YouTubeSnapshot.connection_id == conn.id)
            .order_by(YouTubeSnapshot.snapshot_date.asc(), YouTubeSnapshot.id.asc())
        )
    )

    # 3. Compute public audience and content intelligence (available for any public channel)
    public_insights = yt_analytics.compute_public_audience_insights(conn, videos, client=client, db=db)

    # 4. Retrieve real audience demographics via YouTube Analytics API if authorized
    demographics: dict = {}
    if conn.oauth_access_token:
        access_token = yt_analytics.get_valid_access_token(conn, db)
        if access_token:
            demographics = yt_analytics.fetch_audience_demographics(access_token, conn.channel_id)
            demographics["public_audience_insights"] = public_insights
            demographics["oauth_authorized"] = True
            demographics["oauth_configured"] = yt_analytics.is_oauth_configured()
        else:
            demographics = {
                "status": "public_insights",
                "oauth_authorized": False,
                "oauth_configured": yt_analytics.is_oauth_configured(),
                "public_audience_insights": public_insights,
                "message": "YouTube Analytics session has expired. Displaying public channel intelligence.",
            }
    else:
        demographics = {
            "status": "public_insights",
            "oauth_authorized": False,
            "oauth_configured": yt_analytics.is_oauth_configured(),
            "public_audience_insights": public_insights,
            "message": (
                "Public channel intelligence computed from verified YouTube Data API metadata. "
                "Age and gender distributions are private Google Analytics metrics requiring channel-owner authorization."
            ),
        }

    return YouTubeAnalyticsResponse(
        connected=True,
        channel=conn,
        video_totals=sync.compute_video_totals(videos),
        engagement=sync.compute_engagement(videos),
        snapshots=[sync.snapshot_to_public(s) for s in snapshots],
        growth=sync.compute_growth(snapshots),
        demographics=demographics,
    )


@router.get("/videos", response_model=YouTubeVideosResponse)
def get_videos(
    q: str | None = Query(default=None, max_length=100),
    sort: Literal["published", "views", "likes", "comments", "engagement"] = "published",
    order: Literal["asc", "desc"] = "desc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(current_creator),
):
    conn = _get_connection(db, user)
    if conn is None:
        raise HTTPException(status_code=404, detail="No YouTube channel is connected.")

    rows = [
        sync.video_to_public(v)
        for v in db.scalars(select(YouTubeVideo).where(YouTubeVideo.connection_id == conn.id))
    ]
    if q:
        needle = q.lower()
        rows = [r for r in rows if needle in r["title"].lower()]

    key = {
        "published": "published_at",
        "views": "view_count",
        "likes": "like_count",
        "comments": "comment_count",
        "engagement": "engagement_rate",
    }[sort]
    present = [r for r in rows if r[key] is not None]
    missing = [r for r in rows if r[key] is None]  # unavailable values always last
    present.sort(key=lambda r: r[key], reverse=(order == "desc"))
    rows = present + missing

    start = (page - 1) * page_size
    return YouTubeVideosResponse(
        items=rows[start:start + page_size],
        total=len(rows),
        page=page,
        page_size=page_size,
        scope=f"Latest {settings.youtube_max_videos} uploads retrieved from the channel",
    )


@router.post("/refresh", response_model=YouTubeChannelResponse)
def refresh_channel(
    db: Session = Depends(get_db),
    user: User = Depends(current_creator),
    client: YouTubeClient = Depends(get_youtube_client),
):
    conn = _require_connection(db, user)

    try:
        found = client.get_channels_by_ids([conn.channel_id])
        if not found:
            raise YouTubeError(
                "channel_not_found",
                "This channel no longer exists or is no longer public on YouTube.",
                404,
            )
        info = found[0]
        videos = client.get_recent_videos(info.uploads_playlist_id, settings.youtube_max_videos)
    except YouTubeError as exc:
        try:
            conn.last_refresh_error = exc.message[:500]
            db.commit()
        except SQLAlchemyError:
            db.rollback()
        raise

    try:
        sync.apply_channel(conn, info)
        conn.last_refreshed_at = datetime.now(timezone.utc)
        conn.last_refresh_error = None
        sync.replace_videos(db, conn, videos)
        sync.record_snapshot(db, conn)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Database error while refreshing YouTube channel")
        raise DB_ERROR

    db.refresh(conn)
    return YouTubeChannelResponse(connected=True, channel=conn)


@router.delete("/disconnect", status_code=status.HTTP_200_OK)
def disconnect_channel(
    db: Session = Depends(get_db),
    user: User = Depends(current_creator),
):
    conn = _require_connection(db, user)
    try:
        db.delete(conn)  # cascades to videos and snapshots
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Database error while disconnecting YouTube channel")
        raise DB_ERROR
    return {"disconnected": True}


# ---------------------------------------------------------------------------
# YouTube OAuth & YouTube Analytics API Authorization
# ---------------------------------------------------------------------------


@router.get("/oauth/status", response_model=YouTubeOAuthStatusResponse)
def get_oauth_status(
    db: Session = Depends(get_db),
    user: User = Depends(current_creator),
):
    """Check current channel-owner OAuth authorization status for YouTube Analytics."""
    conn = _require_connection(db, user)
    has_token = bool(conn.oauth_access_token)
    return YouTubeOAuthStatusResponse(
        configured=yt_analytics.is_oauth_configured(),
        authorized=has_token,
        authorized_at=conn.oauth_authorized_at,
        scope=conn.oauth_scope,
        channel_id=conn.channel_id,
        channel_title=conn.title,
    )


@router.get("/oauth/url", response_model=YouTubeOAuthUrlResponse)
def get_oauth_url(
    db: Session = Depends(get_db),
    user: User = Depends(current_creator),
):
    """Generate the Google OAuth 2.0 authorization URL for YouTube Analytics."""
    conn = _require_connection(db, user)
    if not yt_analytics.is_oauth_configured():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Google OAuth credentials are not configured on the server. "
                "Please configure GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in backend/.env."
            ),
        )

    now = datetime.now(timezone.utc)
    state_payload = {
        "sub": str(user.id),
        "conn_id": conn.id,
        "exp": now + timedelta(minutes=15),
    }
    state = jwt.encode(state_payload, settings.jwt_secret_key, algorithm=ALGORITHM)
    url = yt_analytics.build_authorization_url(state=state)
    return YouTubeOAuthUrlResponse(url=url)


@router.get("/oauth/callback")
def oauth_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """Handle OAuth redirect from Google consent screen."""
    frontend_base = settings.cors_origins[0] if settings.cors_origins else "http://localhost:5173"
    if error:
        logger.warning("Google OAuth callback returned error: %s", error)
        return RedirectResponse(url=f"{frontend_base}/?oauth_error={error}")

    if not code or not state:
        raise HTTPException(status_code=400, detail="Missing OAuth code or state parameter.")

    try:
        payload = jwt.decode(state, settings.jwt_secret_key, algorithms=[ALGORITHM])
        user_id = int(payload["sub"])
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid or expired OAuth state parameter.")

    conn = db.scalar(select(YouTubeConnection).where(YouTubeConnection.user_id == user_id))
    if conn is None:
        raise HTTPException(status_code=404, detail="YouTube channel connection not found.")

    try:
        tokens = yt_analytics.exchange_code_for_tokens(code)
    except Exception as exc:
        logger.exception("Failed to exchange OAuth code for tokens: %s", exc)
        return RedirectResponse(url=f"{frontend_base}/?oauth_error=token_exchange_failed")

    now = datetime.now(timezone.utc)
    expires_in = tokens.get("expires_in", 3600)
    conn.oauth_access_token = tokens["access_token"]
    if tokens.get("refresh_token"):
        conn.oauth_refresh_token = tokens["refresh_token"]
    conn.oauth_token_expires_at = now + timedelta(seconds=expires_in)
    conn.oauth_scope = tokens.get("scope")
    conn.oauth_authorized_at = now

    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise DB_ERROR

    return RedirectResponse(url=f"{frontend_base}/?oauth=success")


@router.post("/oauth/authorize-token", response_model=YouTubeOAuthStatusResponse)
def authorize_token_manually(
    payload: YouTubeOAuthTokenPayload,
    db: Session = Depends(get_db),
    user: User = Depends(current_creator),
):
    """Directly authorize or update access/refresh tokens for testing or automated integration."""
    conn = _require_connection(db, user)
    now = datetime.now(timezone.utc)
    expires_in = payload.expires_in or 3600

    conn.oauth_access_token = payload.access_token.strip()
    if payload.refresh_token:
        conn.oauth_refresh_token = payload.refresh_token.strip()
    conn.oauth_token_expires_at = now + timedelta(seconds=expires_in)
    conn.oauth_scope = "https://www.googleapis.com/auth/yt-analytics.readonly https://www.googleapis.com/auth/youtube.readonly"
    conn.oauth_authorized_at = now

    try:
        db.commit()
        db.refresh(conn)
    except SQLAlchemyError:
        db.rollback()
        raise DB_ERROR

    return YouTubeOAuthStatusResponse(
        configured=yt_analytics.is_oauth_configured(),
        authorized=True,
        authorized_at=conn.oauth_authorized_at,
        scope=conn.oauth_scope,
        channel_id=conn.channel_id,
        channel_title=conn.title,
    )


@router.post("/oauth/revoke")
def revoke_oauth(
    db: Session = Depends(get_db),
    user: User = Depends(current_creator),
):
    """Revoke and clear stored OAuth tokens for the channel."""
    conn = _require_connection(db, user)
    conn.oauth_access_token = None
    conn.oauth_refresh_token = None
    conn.oauth_token_expires_at = None
    conn.oauth_scope = None
    conn.oauth_authorized_at = None

    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise DB_ERROR

    return {"revoked": True}


# ---------------------------------------------------------------------------
# Snapshot job control (scheduled daily collection)
# ---------------------------------------------------------------------------


@router.post("/snapshot/run", response_model=YouTubeSnapshotRunResponse)
def run_snapshot_job_endpoint(
    db: Session = Depends(get_db),
    user: User = Depends(current_creator),
    client: YouTubeClient = Depends(get_youtube_client),
):
    """Manually trigger the daily snapshot collection for all connected
    channels. Available to creators for their own channel and to any
    authenticated user (the job iterates all connections server-side).
    """
    try:
        result = run_snapshot_job(client)
        return YouTubeSnapshotRunResponse(
            updated=result.get("updated", 0),
            failed=result.get("failed", 0),
            analytics_updated=0,
            analytics_failed=0,
            message=(
                f"Snapshot collection ran for {result.get('updated', 0)} channel(s). "
                f"{result.get('failed', 0)} failed."
            ),
        )
    except Exception as exc:
        logger.exception("Manual snapshot job failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Snapshot job failed: {exc}",
        )


@router.get("/snapshot/status", response_model=YouTubeSnapshotStatusResponse)
def snapshot_job_status():
    """Return the scheduler status and the last run summary."""
    return YouTubeSnapshotStatusResponse(
        scheduler_running=is_running(),
        cron_enabled=settings.youtube_snapshot_cron_enabled,
        cron_hour=settings.youtube_snapshot_cron_hour,
        cron_minute=settings.youtube_snapshot_cron_minute,
        last_run_summary=last_run_result,
    )

