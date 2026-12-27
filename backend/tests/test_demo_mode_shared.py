"""Demo mode must serve the shared sample dataset to ANY signed-in creator.

Regression for: ``mode=demo`` previously read only the requesting creator's own
unconnected accounts, so every creator other than the seeded sample account saw
an empty dashboard in demo mode.
"""
from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.models import CreatorProfile, SocialAccount, User
from app.security import hash_password
from app.database import get_db

OTHER_EMAIL = "sample-mode@creatoriq.dev"


def _second_creator_with_connected_account(test_engine):
    """A creator whose only account is connected but has zero metrics."""
    TestingSessionLocal = sessionmaker(
        bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False,
    )
    with TestingSessionLocal() as db:
        existing = db.query(User).filter_by(email=OTHER_EMAIL).first()
        if existing is None:
            user = User(
                email=OTHER_EMAIL,
                full_name="Sample Mode Checker",
                hashed_password=hash_password("SampleMode@123"),
                role="creator",
                is_active=True,
            )
            db.add(user)
            db.flush()
            profile = CreatorProfile(user_id=user.id, display_name="Sample Mode")
            db.add(profile)
            db.flush()
            db.add(SocialAccount(
                creator_profile_id=profile.id,
                platform="YouTube",
                handle="@sample-mode",
                is_connected=True,
                last_synced_at=datetime.now(timezone.utc),
            ))
            db.commit()

    def override():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override
    return TestingSessionLocal


def _login(client: TestClient) -> str:
    response = client.post(
        "/api/auth/login",
        json={"email": OTHER_EMAIL, "password": "SampleMode@123"},
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def test_demo_mode_serves_sample_dataset_to_any_creator(test_engine):
    _second_creator_with_connected_account(test_engine)
    client = TestClient(app)
    headers = {"Authorization": f"Bearer {_login(client)}"}

    live = client.get("/api/analytics/content?days=30&mode=live", headers=headers).json()
    assert live["posts"] == [], "the second creator has no stored metrics"

    demo = client.get("/api/analytics/content?days=30&mode=demo", headers=headers).json()
    assert demo["posts"], "demo mode must surface the shared sample dataset"
    assert all(post["source"] == "demo" for post in demo["posts"])
    assert demo["data_source"] == "demo"


def test_demo_mode_covers_growth_forecast_and_audience(test_engine):
    _second_creator_with_connected_account(test_engine)
    client = TestClient(app)
    headers = {"Authorization": f"Bearer {_login(client)}"}

    growth = client.get("/api/analytics/growth?days=30&mode=demo", headers=headers).json()
    assert growth["days"], "sample dataset must fill the growth charts"
    assert any(
        day["views"] is not None for day in growth["days"]
    ), "sample metrics include daily views"

    forecast = client.get(
        "/api/analytics/forecast?days=30&horizon=7&mode=demo", headers=headers,
    ).json()
    assert forecast["available"] is True, "30 sample days exceed the 5-point threshold"
    assert len(forecast["forecast"]) == 7

    audience = client.get("/api/analytics/audience?mode=demo", headers=headers).json()
    assert audience["accounts"], "sample demographics must fill audience charts"
    assert all(account["source"] == "demo" for account in audience["accounts"])
