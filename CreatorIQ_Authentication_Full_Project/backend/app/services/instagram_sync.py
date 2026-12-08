"""Persistence, aggregation and analytics sync service for Instagram public creator analytics."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models import InstagramCreatorProfile, InstagramMedia, InstagramSnapshot
from app.services.instagram import InstagramMediaInfo, InstagramProfileInfo


def utc_today():
    return datetime.now(timezone.utc).date()


def apply_profile(profile: InstagramCreatorProfile, info: InstagramProfileInfo) -> None:
    """Update profile row attributes from verified provider info."""
    profile.full_name = info.full_name
    profile.biography = info.biography
    profile.profile_pic_url = info.profile_pic_url
    profile.external_url = info.external_url
    profile.is_verified = info.is_verified
    profile.is_private = info.is_private
    profile.followers_count = info.followers_count
    profile.following_count = info.following_count
    profile.media_count = info.media_count
    if info.provider_id:
        profile.provider_id = info.provider_id
    profile.last_fetched_at = datetime.now(timezone.utc)
    profile.last_error = None


def replace_media(
    db: Session,
    profile: InstagramCreatorProfile,
    media_infos: list[InstagramMediaInfo],
) -> list[InstagramMedia]:
    """Upsert retrieved public media items and drop stale entries beyond window."""
    now = datetime.now(timezone.utc)
    existing = {
        m.media_id: m
        for m in db.scalars(
            select(InstagramMedia).where(InstagramMedia.profile_id == profile.id)
        )
    }
    keep_ids = set()
    rows: list[InstagramMedia] = []

    for info in media_infos:
        keep_ids.add(info.media_id)
        row = existing.get(info.media_id)
        if row is None:
            row = InstagramMedia(
                profile_id=profile.id,
                media_id=info.media_id,
            )
            db.add(row)

        row.shortcode = info.shortcode
        row.caption = info.caption
        row.media_type = info.media_type
        row.thumbnail_url = info.thumbnail_url
        row.permalink = info.permalink
        row.published_at = info.published_at
        row.like_count = info.like_count
        row.comment_count = info.comment_count
        row.view_count = info.view_count

        # Compute individual post engagement rate relative to follower count
        if (
            profile.followers_count
            and profile.followers_count > 0
            and info.like_count is not None
            and info.comment_count is not None
        ):
            row.engagement_rate = round(
                ((info.like_count + info.comment_count) / profile.followers_count) * 100, 2
            )
        else:
            row.engagement_rate = None

        row.fetched_at = now
        rows.append(row)

    # Prune stale records that left latest retrieval window
    stale = [mid for mid in existing if mid not in keep_ids]
    if stale:
        db.execute(
            delete(InstagramMedia).where(
                InstagramMedia.profile_id == profile.id,
                InstagramMedia.media_id.in_(stale),
            )
        )

    return rows


def record_snapshot(
    db: Session,
    profile: InstagramCreatorProfile,
    media_list: list[InstagramMedia] | None = None,
) -> None:
    """Insert or update today's snapshot for this Instagram creator (no duplicates)."""
    likes_vals = [
        m.like_count
        for m in (media_list or [])
        if m.like_count is not None
    ]
    comments_vals = [
        m.comment_count
        for m in (media_list or [])
        if m.comment_count is not None
    ]

    avg_likes = round(sum(likes_vals) / len(likes_vals), 1) if likes_vals else None
    avg_comments = round(sum(comments_vals) / len(comments_vals), 1) if comments_vals else None

    avg_er: float | None = None
    if (
        profile.followers_count
        and profile.followers_count > 0
        and avg_likes is not None
        and avg_comments is not None
    ):
        avg_er = round(((avg_likes + avg_comments) / profile.followers_count) * 100, 2)

    stmt = pg_insert(InstagramSnapshot).values(
        profile_id=profile.id,
        snapshot_date=utc_today(),
        captured_at=datetime.now(timezone.utc),
        followers_count=profile.followers_count,
        following_count=profile.following_count,
        media_count=profile.media_count,
        avg_likes=avg_likes,
        avg_comments=avg_comments,
        avg_engagement_rate=avg_er,
    )
    stmt = stmt.on_conflict_do_update(
        constraint="uq_instagram_snapshot_per_day",
        set_={
            "captured_at": stmt.excluded.captured_at,
            "followers_count": stmt.excluded.followers_count,
            "following_count": stmt.excluded.following_count,
            "media_count": stmt.excluded.media_count,
            "avg_likes": stmt.excluded.avg_likes,
            "avg_comments": stmt.excluded.avg_comments,
            "avg_engagement_rate": stmt.excluded.avg_engagement_rate,
        },
    )
    db.execute(stmt)


def compute_growth(snapshots: list[InstagramSnapshot]) -> dict[str, Any]:
    """Calculate historical follower change strictly across distinct snapshot dates."""
    if len(snapshots) < 2:
        earliest_date = snapshots[0].snapshot_date.isoformat() if snapshots else utc_today().isoformat()
        return {
            "sufficient_data": False,
            "tracking_started": earliest_date,
            "snapshot_count": len(snapshots),
            "message": (
                f"Tracking started on {earliest_date}. Needs at least two daily snapshots to calculate "
                "follower growth. CreatorIQ will continue collecting daily snapshots on each visit."
            ),
        }

    earliest = snapshots[0]
    latest = snapshots[-1]
    days = (latest.snapshot_date - earliest.snapshot_date).days

    change: int | None = None
    if earliest.followers_count is not None and latest.followers_count is not None:
        change = latest.followers_count - earliest.followers_count

    return {
        "sufficient_data": True,
        "from": earliest.snapshot_date.isoformat(),
        "to": latest.snapshot_date.isoformat(),
        "days": days,
        "tracking_started": earliest.snapshot_date.isoformat(),
        "snapshot_count": len(snapshots),
        "follower_change": change,
        "initial_followers": earliest.followers_count,
        "current_followers": latest.followers_count,
    }


def media_to_public(m: InstagramMedia) -> dict[str, Any]:
    return {
        "media_id": m.media_id,
        "shortcode": m.shortcode,
        "caption": m.caption,
        "media_type": m.media_type or "IMAGE",
        "thumbnail_url": m.thumbnail_url,
        "permalink": m.permalink or (f"https://www.instagram.com/p/{m.shortcode}/" if m.shortcode else None),
        "published_at": m.published_at.isoformat() if m.published_at else None,
        "like_count": m.like_count,
        "comment_count": m.comment_count,
        "view_count": m.view_count,
        "engagement_rate": m.engagement_rate,
    }


def snapshot_to_public(s: InstagramSnapshot) -> dict[str, Any]:
    return {
        "date": s.snapshot_date.isoformat(),
        "followers_count": s.followers_count,
        "following_count": s.following_count,
        "media_count": s.media_count,
        "avg_likes": s.avg_likes,
        "avg_comments": s.avg_comments,
        "avg_engagement_rate": s.avg_engagement_rate,
    }


def compute_analytics(
    profile: InstagramCreatorProfile,
    media_items: list[InstagramMedia],
    snapshots: list[InstagramSnapshot],
) -> dict[str, Any]:
    """Assemble verified creator analytics without fabricating metrics."""
    likes = [m.like_count for m in media_items if m.like_count is not None]
    comments = [m.comment_count for m in media_items if m.comment_count is not None]

    avg_likes = round(sum(likes) / len(likes), 1) if likes else None
    avg_comments = round(sum(comments) / len(comments), 1) if comments else None

    avg_er: float | None = None
    if (
        profile.followers_count
        and profile.followers_count > 0
        and avg_likes is not None
        and avg_comments is not None
    ):
        avg_er = round(((avg_likes + avg_comments) / profile.followers_count) * 100, 2)

    # Sort top performing posts by likes or comments
    sorted_media = sorted(
        media_items,
        key=lambda m: (m.like_count or 0) + (m.comment_count or 0),
        reverse=True,
    )
    top_posts = [media_to_public(m) for m in sorted_media[:6]]

    return {
        "profile": {
            "username": profile.username,
            "full_name": profile.full_name,
            "biography": profile.biography,
            "profile_pic_url": profile.profile_pic_url,
            "external_url": profile.external_url,
            "is_verified": profile.is_verified,
            "is_private": profile.is_private,
            "followers_count": profile.followers_count,
            "following_count": profile.following_count,
            "media_count": profile.media_count,
            "public_url": f"https://www.instagram.com/{profile.username}/",
            "last_fetched_at": profile.last_fetched_at.isoformat() if profile.last_fetched_at else None,
        },
        "performance": {
            "analyzed_posts_count": len(media_items),
            "avg_likes": avg_likes,
            "avg_comments": avg_comments,
            "avg_engagement_rate": avg_er,
            "posts_with_likes_data": len(likes),
            "posts_with_comments_data": len(comments),
            "engagement_formula": "avg_engagement_rate = ((avg_likes + avg_comments) / followers) * 100",
        },
        "top_performing_posts": top_posts,
        "recent_media": [media_to_public(m) for m in media_items],
        "growth": compute_growth(snapshots),
        "snapshots": [snapshot_to_public(s) for s in snapshots],
    }

