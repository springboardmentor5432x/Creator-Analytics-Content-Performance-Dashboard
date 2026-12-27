"""Sync job lifecycle, error classification, and centralized error logging."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import AdminNotification, ApplicationError, SyncJob


def classify_provider_error(status_code: int | None, detail: str = "") -> str:
    text = (detail or "").lower()
    if status_code == 401 or "expired" in text or "invalid_token" in text or "rejected the access token" in text:
        return "access_token_expired"
    if status_code == 403 or "permission" in text or "scope" in text:
        return "missing_permission"
    if status_code == 429 or "rate limit" in text or "quota" in text:
        return "rate_limit_reached"
    if status_code in (504, 408) or "timeout" in text:
        return "network_timeout"
    if status_code in (400, 422, 502):
        return "invalid_api_response"
    return "database_write_failure" if "database" in text or "sqlite" in text else "provider_error"


def sanitize_error_message(message: str) -> str:
    return " ".join(str(message or "").split())[:500]


def start_sync_job(
    db: Session,
    *,
    user_id: int | None,
    social_account_id: int | None,
    platform: str,
    trigger_type: str = "manual",
) -> SyncJob:
    if social_account_id is not None:
        running = (
            db.query(SyncJob)
            .filter(
                SyncJob.social_account_id == social_account_id,
                SyncJob.status.in_(("pending", "running")),
            )
            .first()
        )
        if running is not None:
            raise HTTPException(
                status_code=409,
                detail=f"A sync job (#{running.id}) is already running for this {platform} account.",
            )
    job = SyncJob(
        user_id=user_id,
        social_account_id=social_account_id,
        platform=platform,
        trigger_type=trigger_type,
        status="running",
        started_at=datetime.now(timezone.utc),
    )
    db.add(job)
    db.flush()
    return job


def complete_sync_job(
    db: Session,
    job: SyncJob,
    *,
    status: str,
    records_processed: int = 0,
    records_failed: int = 0,
    error_category: str | None = None,
    error_details: str | None = None,
) -> SyncJob:
    job.status = status
    job.records_processed = max(0, int(records_processed or 0))
    job.records_failed = max(0, int(records_failed or 0))
    job.error_category = error_category
    job.error_details = sanitize_error_message(error_details) if error_details else None
    job.ended_at = datetime.now(timezone.utc)
    db.add(job)
    return job


def record_application_error(
    db: Session,
    *,
    severity: str,
    component: str,
    message: str,
    user_id: int | None = None,
    platform: str | None = None,
    correlation_id: str | None = None,
    error_category: str | None = None,
    notify_admin: bool = False,
) -> ApplicationError:
    safe_msg = sanitize_error_message(message)
    err = ApplicationError(
        severity=severity,
        component=component[:60],
        user_id=user_id,
        platform=platform[:30] if platform else None,
        correlation_id=correlation_id[:64] if correlation_id else None,
        error_category=error_category[:60] if error_category else None,
        message=safe_msg,
    )
    db.add(err)
    if notify_admin or severity in ("critical", "error"):
        db.add(
            AdminNotification(
                severity=severity,
                title=f"{component} {severity}: {platform or 'System'}",
                message=safe_msg[:300],
                category="error",
                related_user_id=user_id,
            )
        )
    return err
