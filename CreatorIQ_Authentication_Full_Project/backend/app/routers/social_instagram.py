"""Instagram Public Creator Analytics endpoints.

Provides public creator discovery, profile analysis, content metrics,
performance aggregation, and historical follower growth tracking
without requiring account-owner authorization or personal credentials.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import InstagramCreatorProfile, InstagramMedia, InstagramSnapshot, User
from app.schemas import (
    InstagramAnalyticsResponse,
    InstagramHistoryResponse,
    InstagramMediaPublic,
    InstagramProfilePublic,
    InstagramSearchResponse,
)
from app.services import instagram_sync as sync
from app.services.instagram import (
    InstagramError,
    InstagramPublicClient,
    get_instagram_client,
    parse_instagram_username,
)

logger = logging.getLogger("creatoriq.instagram.router")

router = APIRouter(prefix="/api/social/instagram/public", tags=["Instagram Public Creator Analytics"])


def _get_or_create_profile(db: Session, username: str) -> InstagramCreatorProfile:
    """Find existing profile row or instantiate a new one."""
    clean = parse_instagram_username(username)
    profile = db.scalar(
        select(InstagramCreatorProfile).where(InstagramCreatorProfile.username == clean)
    )
    if profile is None:
        profile = InstagramCreatorProfile(username=clean)
        db.add(profile)
        db.flush()
    return profile


@router.get("/search", response_model=InstagramSearchResponse)
def search_public_creator(
    username: str = Query(..., description="Instagram username or profile URL"),
    client: InstagramPublicClient = Depends(get_instagram_client),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Search for a public Instagram creator profile."""
    try:
        clean = parse_instagram_username(username)
    except InstagramError as exc:
        raise HTTPException(status_code=exc.http_status, detail=exc.message)

    if not client.is_configured:
        # Check if we have this profile stored in the local database
        stored = db.scalar(
            select(InstagramCreatorProfile).where(InstagramCreatorProfile.username == clean)
        )
        if stored:
            return InstagramSearchResponse(
                configured=False,
                found=True,
                profile=InstagramProfilePublic.model_validate(stored),
                message="Displaying cached profile data (Instagram data provider API key is not currently configured).",
            )
        return InstagramSearchResponse(
            configured=False,
            found=False,
            message="Instagram Public Data Provider is not configured. Set INSTAGRAM_PROVIDER_API_KEY in backend/.env to search live Instagram creators.",
        )

    try:
        info = client.get_profile(clean)
        profile_row = _get_or_create_profile(db, clean)
        sync.apply_profile(profile_row, info)
        db.commit()
        db.refresh(profile_row)

        return InstagramSearchResponse(
            configured=True,
            found=True,
            profile=InstagramProfilePublic.model_validate(profile_row),
            message=None,
        )
    except InstagramError as exc:
        if exc.code == "profile_not_found":
            return InstagramSearchResponse(
                configured=True,
                found=False,
                profile=None,
                message=f"No public Instagram creator found with username '@{clean}'.",
            )
        raise HTTPException(status_code=exc.http_status, detail=exc.message)
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Database error while caching Instagram profile")
        raise HTTPException(status_code=500, detail="Database error while saving creator profile.")


@router.get("/profile/{username}", response_model=InstagramProfilePublic)
def get_public_profile(
    username: str,
    client: InstagramPublicClient = Depends(get_instagram_client),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve public profile information for an Instagram creator."""
    try:
        clean = parse_instagram_username(username)
    except InstagramError as exc:
        raise HTTPException(status_code=exc.http_status, detail=exc.message)

    profile_row = db.scalar(
        select(InstagramCreatorProfile).where(InstagramCreatorProfile.username == clean)
    )

    if not client.is_configured:
        if profile_row:
            return InstagramProfilePublic.model_validate(profile_row)
        raise HTTPException(
            status_code=503,
            detail="Instagram Public Data Provider is not configured. Set INSTAGRAM_PROVIDER_API_KEY in backend/.env.",
        )

    try:
        info = client.get_profile(clean)
        if profile_row is None:
            profile_row = InstagramCreatorProfile(username=clean)
            db.add(profile_row)
        sync.apply_profile(profile_row, info)
        db.commit()
        db.refresh(profile_row)
        return InstagramProfilePublic.model_validate(profile_row)
    except InstagramError as exc:
        if profile_row:
            return InstagramProfilePublic.model_validate(profile_row)
        raise HTTPException(status_code=exc.http_status, detail=exc.message)


@router.get("/media/{username}", response_model=list[InstagramMediaPublic])
def get_public_media(
    username: str,
    limit: int = Query(default=24, ge=1, le=50),
    client: InstagramPublicClient = Depends(get_instagram_client),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve recent public posts and reels for an Instagram creator."""
    try:
        clean = parse_instagram_username(username)
    except InstagramError as exc:
        raise HTTPException(status_code=exc.http_status, detail=exc.message)

    profile_row = db.scalar(
        select(InstagramCreatorProfile).where(InstagramCreatorProfile.username == clean)
    )

    if not client.is_configured:
        if profile_row:
            stored_media = list(
                db.scalars(
                    select(InstagramMedia)
                    .where(InstagramMedia.profile_id == profile_row.id)
                    .order_by(InstagramMedia.published_at.desc())
                    .limit(limit)
                )
            )
            return [InstagramMediaPublic.model_validate(m) for m in stored_media]
        raise HTTPException(
            status_code=503,
            detail="Instagram Public Data Provider is not configured. Set INSTAGRAM_PROVIDER_API_KEY in backend/.env.",
        )

    try:
        media_infos = client.get_recent_media(clean, limit=limit)
        if profile_row is None:
            profile_row = _get_or_create_profile(db, clean)
        media_rows = sync.replace_media(db, profile_row, media_infos)
        db.commit()
        return [InstagramMediaPublic.model_validate(m) for m in media_rows]
    except InstagramError as exc:
        if profile_row:
            stored_media = list(
                db.scalars(
                    select(InstagramMedia)
                    .where(InstagramMedia.profile_id == profile_row.id)
                    .order_by(InstagramMedia.published_at.desc())
                    .limit(limit)
                )
            )
            if stored_media:
                return [InstagramMediaPublic.model_validate(m) for m in stored_media]
        raise HTTPException(status_code=exc.http_status, detail=exc.message)


@router.get("/analytics/{username}", response_model=InstagramAnalyticsResponse)
def get_public_analytics(
    username: str,
    client: InstagramPublicClient = Depends(get_instagram_client),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve comprehensive public Instagram analytics, posts, and growth snapshots."""
    try:
        clean = parse_instagram_username(username)
    except InstagramError as exc:
        raise HTTPException(status_code=exc.http_status, detail=exc.message)

    profile_row = db.scalar(
        select(InstagramCreatorProfile).where(InstagramCreatorProfile.username == clean)
    )

    if not client.is_configured:
        if profile_row:
            media_rows = list(
                db.scalars(
                    select(InstagramMedia)
                    .where(InstagramMedia.profile_id == profile_row.id)
                    .order_by(InstagramMedia.published_at.desc())
                )
            )
            snapshots = list(
                db.scalars(
                    select(InstagramSnapshot)
                    .where(InstagramSnapshot.profile_id == profile_row.id)
                    .order_by(InstagramSnapshot.snapshot_date.asc())
                )
            )
            data = sync.compute_analytics(profile_row, media_rows, snapshots)
            return InstagramAnalyticsResponse(
                configured=False,
                profile=InstagramProfilePublic.model_validate(data["profile"]),
                performance=data["performance"],
                top_performing_posts=[InstagramMediaPublic.model_validate(m) for m in data["top_performing_posts"]],
                recent_media=[InstagramMediaPublic.model_validate(m) for m in data["recent_media"]],
                growth=data["growth"],
                snapshots=data["snapshots"],
            )

        raise HTTPException(
            status_code=503,
            detail="Instagram Public Data Provider is not configured. Set INSTAGRAM_PROVIDER_API_KEY in backend/.env to query public Instagram profiles.",
        )

    try:
        # 1. Fetch live profile info
        info = client.get_profile(clean)
        if profile_row is None:
            profile_row = InstagramCreatorProfile(username=clean)
            db.add(profile_row)
            db.flush()
        sync.apply_profile(profile_row, info)

        # 2. Fetch live media info
        try:
            media_infos = client.get_recent_media(clean)
            media_rows = sync.replace_media(db, profile_row, media_infos)
        except InstagramError as m_exc:
            logger.warning("Could not fetch media for @%s: %s", clean, m_exc.message)
            media_rows = list(
                db.scalars(
                    select(InstagramMedia).where(InstagramMedia.profile_id == profile_row.id)
                )
            )

        # 3. Record today's snapshot (idempotent, no duplicates)
        sync.record_snapshot(db, profile_row, media_rows)
        db.commit()

        # 4. Retrieve historical snapshots in chronological order
        snapshots = list(
            db.scalars(
                select(InstagramSnapshot)
                .where(InstagramSnapshot.profile_id == profile_row.id)
                .order_by(InstagramSnapshot.snapshot_date.asc(), InstagramSnapshot.id.asc())
            )
        )

        data = sync.compute_analytics(profile_row, media_rows, snapshots)
        return InstagramAnalyticsResponse(
            configured=True,
            profile=InstagramProfilePublic.model_validate(data["profile"]),
            performance=data["performance"],
            top_performing_posts=[InstagramMediaPublic.model_validate(m) for m in data["top_performing_posts"]],
            recent_media=[InstagramMediaPublic.model_validate(m) for m in data["recent_media"]],
            growth=data["growth"],
            snapshots=data["snapshots"],
        )

    except InstagramError as exc:
        if profile_row:
            media_rows = list(
                db.scalars(
                    select(InstagramMedia).where(InstagramMedia.profile_id == profile_row.id)
                )
            )
            snapshots = list(
                db.scalars(
                    select(InstagramSnapshot)
                    .where(InstagramSnapshot.profile_id == profile_row.id)
                    .order_by(InstagramSnapshot.snapshot_date.asc())
                )
            )
            data = sync.compute_analytics(profile_row, media_rows, snapshots)
            return InstagramAnalyticsResponse(
                configured=True,
                profile=InstagramProfilePublic.model_validate(data["profile"]),
                performance=data["performance"],
                top_performing_posts=[InstagramMediaPublic.model_validate(m) for m in data["top_performing_posts"]],
                recent_media=[InstagramMediaPublic.model_validate(m) for m in data["recent_media"]],
                growth=data["growth"],
                snapshots=data["snapshots"],
            )
        raise HTTPException(status_code=exc.http_status, detail=exc.message)


@router.get("/history/{username}", response_model=InstagramHistoryResponse)
def get_public_history(
    username: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve historical daily follower snapshots and growth metrics."""
    try:
        clean = parse_instagram_username(username)
    except InstagramError as exc:
        raise HTTPException(status_code=exc.http_status, detail=exc.message)

    profile_row = db.scalar(
        select(InstagramCreatorProfile).where(InstagramCreatorProfile.username == clean)
    )
    if not profile_row:
        raise HTTPException(status_code=404, detail=f"No tracking history found for creator '@{clean}'.")

    snapshots = list(
        db.scalars(
            select(InstagramSnapshot)
            .where(InstagramSnapshot.profile_id == profile_row.id)
            .order_by(InstagramSnapshot.snapshot_date.asc(), InstagramSnapshot.id.asc())
        )
    )

    growth = sync.compute_growth(snapshots)
    return InstagramHistoryResponse(
        username=clean,
        growth=growth,
        snapshots=[sync.snapshot_to_public(s) for s in snapshots],
    )

