from fastapi.testclient import TestClient

from app.models import ApplicationError, SyncJob


def _h(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_enterprise_admin_endpoints_enforce_rbac_and_work(client: TestClient, admin_token: str, creator_token: str, test_engine):
    # Non-admin must be rejected on all new admin endpoints
    for path in (
        "/api/admin/roles",
        "/api/admin/social-accounts",
        "/api/admin/sync-jobs",
        "/api/admin/system-health",
        "/api/admin/errors",
        "/api/admin/notifications",
        "/api/admin/security",
        "/api/admin/config",
    ):
        assert client.get(path, headers=_h(creator_token)).status_code == 403

    assert client.get("/api/admin/roles", headers=_h(admin_token)).status_code == 200
    assert client.get("/api/admin/social-accounts", headers=_h(admin_token)).status_code == 200
    assert client.get("/api/admin/system-health", headers=_h(admin_token)).json()["database_status"] == "healthy"
    assert client.get("/api/admin/security", headers=_h(admin_token)).status_code == 200

    cfg = client.put(
        "/api/admin/config",
        headers=_h(admin_token),
        json={"sync_interval_minutes": 30, "max_sync_retries": 4, "job_timeout_seconds": 45, "log_retention_days": 60, "maintenance_mode": False},
    )
    assert cfg.status_code == 200
    assert cfg.json()["sync_interval_minutes"] == 30

    from sqlalchemy.orm import Session
    with Session(test_engine) as db:
        job = SyncJob(platform="YouTube", status="failed", error_category="rate_limit_reached")
        err = ApplicationError(severity="error", component="youtube_sync", message="Rate limited", resolution_status="open")
        db.add_all([job, err])
        db.commit()
        job_id, err_id = job.id, err.id

    assert client.post(f"/api/admin/sync-jobs/{job_id}/retry", headers=_h(admin_token)).json()["status"] == "pending"
    assert client.post(f"/api/admin/sync-jobs/{job_id}/cancel", headers=_h(admin_token)).json()["status"] == "cancelled"
    assert client.patch(
        f"/api/admin/errors/{err_id}",
        headers=_h(admin_token),
        json={"resolution_status": "resolved", "resolution_note": "Cleared"},
    ).json()["resolution_status"] == "resolved"
