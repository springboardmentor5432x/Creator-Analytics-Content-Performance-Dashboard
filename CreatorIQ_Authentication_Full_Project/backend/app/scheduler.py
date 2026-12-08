"""APScheduler integration for automatic daily YouTube snapshot collection.

The scheduler runs ``snapshot_job.run()`` once every 24 hours on the cloud
backend so that subscriber statistics are collected without requiring a
developer laptop to stay switched on.

Start/stop is tied to the FastAPI lifespan so the scheduler only runs while
the backend server is alive.
"""

import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from app.config import settings
from app.services.youtube import YouTubeClient
from app.snapshot_job import run as run_snapshot_job

logger = logging.getLogger("creatoriq.scheduler")

_scheduler: BackgroundScheduler | None = None
last_run_result: dict | None = None


def start_scheduler() -> None:
    """Start the background scheduler if snapshot cron is enabled."""
    global _scheduler
    if not settings.youtube_snapshot_cron_enabled:
        logger.info("YouTube snapshot cron is disabled; scheduler not started.")
        return

    if _scheduler is not None:
        logger.warning("Scheduler already running.")
        return

    _scheduler = BackgroundScheduler(timezone="UTC")
    trigger = CronTrigger(
        hour=settings.youtube_snapshot_cron_hour,
        minute=settings.youtube_snapshot_cron_minute,
    )
    _scheduler.add_job(
        _run_snapshot_job_safely,
        trigger,
        id="youtube_daily_snapshot",
        name="YouTube daily snapshot collection",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    _scheduler.start()
    logger.info(
        "YouTube snapshot scheduler started: daily at %02d:%02d UTC",
        settings.youtube_snapshot_cron_hour,
        settings.youtube_snapshot_cron_minute,
    )


def stop_scheduler() -> None:
    """Shut down the background scheduler."""
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
        logger.info("YouTube snapshot scheduler stopped.")


def _run_snapshot_job_safely() -> None:
    """Wrapper so scheduler job errors don't kill the scheduler loop."""
    global last_run_result
    try:
        result = run_snapshot_job(YouTubeClient())
        last_run_result = result
        logger.info(
            "Scheduled snapshot job completed: updated=%d failed=%d analytics_updated=%d analytics_failed=%d",
            result.get("updated", 0),
            result.get("failed", 0),
            result.get("analytics_updated", 0),
            result.get("analytics_failed", 0),
        )
    except Exception:
        logger.exception("Scheduled snapshot job raised an unhandled exception.")


def is_running() -> bool:
    return _scheduler is not None and _scheduler.running
