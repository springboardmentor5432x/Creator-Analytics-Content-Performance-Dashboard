"""Explicitly-triggered / scheduled snapshot update for all connected channels.

Run daily from cron or a task scheduler:

    python -m app.snapshot_job

Re-running on the same UTC day updates that day's snapshot instead of adding
a duplicate (unique per channel per day).

When a connection has an authorized OAuth token, the job also fetches
subscribersGained/subscribersLost from the YouTube Analytics API and stores
them alongside the public subscriber count, so growth charts can distinguish
exact authorized analytics from rounded public Data API numbers.
"""

import logging
from datetime import date, timedelta, timezone

from sqlalchemy import select

from app.config import settings
from app.database import SessionLocal
from app.models import YouTubeConnection, YouTubeSnapshot
from app.services import youtube_sync as sync
from app.services import youtube_analytics as yt_analytics
from app.services.youtube import YouTubeClient, YouTubeError

logger = logging.getLogger("creatoriq.snapshot_job")


def run(client: YouTubeClient | None = None) -> dict:
    client = client or YouTubeClient()
    done = failed = 0
    analytics_done = analytics_failed = 0
    with SessionLocal() as db:
        for conn in db.scalars(select(YouTubeConnection)).all():
            try:
                found = client.get_channels_by_ids([conn.channel_id])
                if not found:
                    raise YouTubeError("channel_not_found", "Channel no longer available.", 404)
                info = found[0]
                videos = client.get_recent_videos(info.uploads_playlist_id, settings.youtube_max_videos)
                sync.apply_channel(conn, info)
                conn.last_refresh_error = None
                sync.replace_videos(db, conn, videos)
                sync.record_snapshot(db, conn)
                db.commit()
                done += 1

                # Collect authorized analytics data if OAuth is available.
                if conn.oauth_access_token:
                    try:
                        access_token = yt_analytics.get_valid_access_token(conn, db)
                        if access_token:
                            target_date = date.today()
                            growth = yt_analytics.fetch_subscriber_growth(access_token, target_date)
                            snapshot = db.scalar(
                                select(YouTubeSnapshot)
                                .where(
                                    YouTubeSnapshot.connection_id == conn.id,
                                    YouTubeSnapshot.snapshot_date == target_date,
                                )
                            )
                            if snapshot:
                                snapshot.subscribers_gained = growth["gained"]
                                snapshot.subscribers_lost = growth["lost"]
                                db.commit()
                                analytics_done += 1
                            else:
                                analytics_failed += 1
                        else:
                            analytics_failed += 1
                    except Exception:
                        logger.exception("Analytics collection failed for connection %s", conn.id)
                        analytics_failed += 1

            except YouTubeError as exc:
                db.rollback()
                conn.last_refresh_error = exc.message[:500]
                db.commit()
                failed += 1
                if exc.code in {"quota_exceeded", "invalid_api_key", "not_configured", "api_not_enabled"}:
                    logger.error("Stopping snapshot job: %s", exc.code)
                    break
            except Exception:
                db.rollback()
                logger.exception("Snapshot failed for connection %s", conn.id)
                failed += 1
    return {"updated": done, "failed": failed}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(run())
