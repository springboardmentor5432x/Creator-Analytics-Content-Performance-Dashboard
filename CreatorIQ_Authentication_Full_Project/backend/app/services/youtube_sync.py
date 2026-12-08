"""Persistence + analytics helpers for the YouTube integration."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models import YouTubeConnection, YouTubeSnapshot, YouTubeVideo
from app.services.youtube import ChannelInfo, VideoInfo

ENGAGEMENT_FORMULA = "engagement_rate = (likes + comments) / views x 100"


def utc_today():
    return datetime.now(timezone.utc).date()


def engagement_rate(views: int | None, likes: int | None, comments: int | None) -> float | None:
    """(likes + comments) / views x 100, only when every input is available.

    Returns ``None`` if views is missing/zero or if likes or comments are
    unavailable (hidden likes / disabled comments), so no value is invented.
    """
    if not views or likes is None or comments is None:
        return None
    return round((likes + comments) / views * 100, 2)


def apply_channel(conn: YouTubeConnection, info: ChannelInfo) -> None:
    conn.channel_id = info.channel_id
    conn.title = info.title
    conn.custom_url = info.custom_url
    conn.description = info.description
    conn.thumbnail_url = info.thumbnail_url
    conn.uploads_playlist_id = info.uploads_playlist_id
    conn.subscriber_count = info.subscriber_count
    conn.subscribers_hidden = info.subscribers_hidden
    conn.view_count = info.view_count
    conn.video_count = info.video_count
    conn.country = info.country
    conn.default_language = info.default_language
    if info.topic_categories:
        conn.topic_categories = json.dumps(info.topic_categories)


def replace_videos(db: Session, conn: YouTubeConnection, videos: list[VideoInfo]) -> None:
    """Upsert the retrieved videos; drop stored ones that left the latest window."""
    now = datetime.now(timezone.utc)
    existing = {
        v.video_id: v
        for v in db.scalars(select(YouTubeVideo).where(YouTubeVideo.connection_id == conn.id))
    }
    keep = set()
    for info in videos:
        keep.add(info.video_id)
        row = existing.get(info.video_id)
        if row is None:
            row = YouTubeVideo(connection_id=conn.id, video_id=info.video_id, title=info.title)
            db.add(row)
        row.title = info.title
        row.thumbnail_url = info.thumbnail_url
        row.published_at = info.published_at
        row.view_count = info.view_count
        row.like_count = info.like_count
        row.comment_count = info.comment_count
        row.category_id = info.category_id
        row.default_audio_language = info.default_audio_language
        row.tags = json.dumps(info.tags) if info.tags else None
        row.topic_categories = json.dumps(info.topic_categories) if info.topic_categories else None
        row.fetched_at = now
    stale = [vid for vid in existing if vid not in keep]
    if stale:
        db.execute(
            delete(YouTubeVideo).where(
                YouTubeVideo.connection_id == conn.id, YouTubeVideo.video_id.in_(stale)
            )
        )


def record_snapshot(db: Session, conn: YouTubeConnection) -> None:
    """Insert today's snapshot, or update it if one already exists (no duplicates)."""
    stmt = pg_insert(YouTubeSnapshot).values(
        connection_id=conn.id,
        snapshot_date=utc_today(),
        captured_at=datetime.now(timezone.utc),
        subscriber_count=conn.subscriber_count,
        view_count=conn.view_count,
        video_count=conn.video_count,
    )
    stmt = stmt.on_conflict_do_update(
        constraint="uq_youtube_snapshot_per_day",
        set_={
            "captured_at": stmt.excluded.captured_at,
            "subscriber_count": stmt.excluded.subscriber_count,
            "view_count": stmt.excluded.view_count,
            "video_count": stmt.excluded.video_count,
        },
    )
    db.execute(stmt)


def video_to_public(v: YouTubeVideo) -> dict:
    return {
        "video_id": v.video_id,
        "title": v.title,
        "thumbnail_url": v.thumbnail_url,
        "url": f"https://www.youtube.com/watch?v={v.video_id}",
        "published_at": v.published_at,
        "view_count": v.view_count,
        "like_count": v.like_count,
        "comment_count": v.comment_count,
        "category_id": v.category_id,
        "default_audio_language": v.default_audio_language,
        "engagement_rate": engagement_rate(v.view_count, v.like_count, v.comment_count),
    }


def _sum_known(values: list[int | None]) -> int | None:
    known = [x for x in values if x is not None]
    return sum(known) if known else None


def compute_video_totals(videos: list[YouTubeVideo]) -> dict:
    n = len(videos)
    likes = [v.like_count for v in videos]
    comments = [v.comment_count for v in videos]
    return {
        "scope": f"Latest {n} retrieved video{'s' if n != 1 else ''} (not all-time channel totals)",
        "videos_counted": n,
        "views": _sum_known([v.view_count for v in videos]),
        "likes": _sum_known(likes),
        "likes_videos_with_data": sum(1 for x in likes if x is not None),
        "comments": _sum_known(comments),
        "comments_videos_with_data": sum(1 for x in comments if x is not None),
    }


def compute_engagement(videos: list[YouTubeVideo]) -> dict:
    eligible = [
        v for v in videos if engagement_rate(v.view_count, v.like_count, v.comment_count) is not None
    ]
    views = sum(v.view_count for v in eligible)
    interactions = sum(v.like_count + v.comment_count for v in eligible)
    return {
        "formula": ENGAGEMENT_FORMULA,
        "note": "Only videos with views, likes and comments all available are included. "
                "Reach and impressions are not used (not available from public data).",
        "videos_included": len(eligible),
        "videos_total": len(videos),
        "average_rate": round(interactions / views * 100, 2) if views else None,
    }


def compute_growth(snapshots: list[YouTubeSnapshot]) -> dict:
    """Growth calculated strictly from real snapshots; requires >= 2 distinct dates."""
    ordered = sorted(snapshots, key=lambda s: (s.snapshot_date, s.id))
    if not ordered:
        return {
            "tracking_started": None,
            "snapshot_count": 0,
            "distinct_days": 0,
            "sufficient_data": False,
            "message": "No snapshots recorded yet. CreatorIQ collects daily snapshots automatically.",
        }

    distinct_dates = sorted({s.snapshot_date for s in ordered})
    started = ordered[0].snapshot_date.isoformat()

    if len(distinct_dates) < 2:
        return {
            "tracking_started": started,
            "snapshot_count": len(ordered),
            "distinct_days": len(distinct_dates),
            "sufficient_data": False,
            "message": (
                f"Tracking started on {started}. Needs at least two daily snapshots to calculate growth. "
                "Another day's data is needed — CreatorIQ will continue collecting daily snapshots automatically on each tracking date."
            ),
        }

    first, last = ordered[0], ordered[-1]

    def delta(a: int | None, b: int | None):
        return None if a is None or b is None else b - a

    return {
        "tracking_started": started,
        "snapshot_count": len(ordered),
        "distinct_days": len(distinct_dates),
        "sufficient_data": True,
        "from": first.snapshot_date.isoformat(),
        "to": last.snapshot_date.isoformat(),
        "subscriber_change": delta(first.subscriber_count, last.subscriber_count),
        "view_change": delta(first.view_count, last.view_count),
        "video_change": delta(first.video_count, last.video_count),
    }


def snapshot_to_public(s: YouTubeSnapshot) -> dict:
    return {
        "date": s.snapshot_date.isoformat(),
        "subscriber_count": s.subscriber_count,
        "view_count": s.view_count,
        "video_count": s.video_count,
        "subscribers_gained": s.subscribers_gained,
        "subscribers_lost": s.subscribers_lost,
    }
