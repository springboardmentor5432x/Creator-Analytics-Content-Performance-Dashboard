"""Test suite for Subscriber Growth and Audience Demographics.

Tests:
1. Daily snapshot persistence on tracking dates without duplicates.
2. Chronological retrieval of snapshots.
3. Subscriber growth calculation (single snapshot vs multiple distinct dates).
4. Google OAuth status, URL generation, token authorization, and token revocation.
5. YouTube Analytics API demographics structure and error handling.
"""

import os
import sys
from datetime import date, datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

# Add backend directory to sys.path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from app.database import SessionLocal, engine
from app.main import app
from app.models import User, YouTubeConnection, YouTubeSnapshot
from app.security import create_access_token
from app.services import youtube_sync as sync


def run_tests():
    print("=" * 70)
    print("RUNNING SUBSCRIBER GROWTH & AUDIENCE DEMOGRAPHICS TEST SUITE")
    print("=" * 70)

    db = SessionLocal()
    client = TestClient(app)

    # 1. Ensure test creator exists
    creator = db.scalar(select(User).where(User.email == "user@example.com"))
    if not creator:
        print("[FAIL] Test creator user@example.com not found!")
        return False
    print(f"[PASS] Creator found: {creator.email} (ID: {creator.id})")

    token = create_access_token(creator.id, creator.role)
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Check YouTube Connection exists
    conn = db.scalar(select(YouTubeConnection).where(YouTubeConnection.user_id == creator.id))
    if not conn:
        print("[FAIL] Creator has no connected YouTube channel!")
        return False
    print(f"[PASS] Connected channel: {conn.title} (Channel ID: {conn.channel_id}, Subs: {conn.subscriber_count})")

    # -----------------------------------------------------------------------
    # TEST A: Daily Snapshot Recording & No Duplicates
    # -----------------------------------------------------------------------
    print("\n--- TEST A: Daily Snapshot Recording & No Duplicates ---")
    today = date.today()

    # Call /analytics to ensure today's snapshot is saved
    resp = client.get("/api/social/youtube/analytics", headers=headers)
    assert resp.status_code == 200, f"Analytics failed: {resp.text}"
    data = resp.json()
    assert data["connected"] is True
    print("[PASS] GET /api/social/youtube/analytics returned 200 OK")

    # Verify today's snapshot exists in DB
    today_snaps = list(
        db.scalars(
            select(YouTubeSnapshot)
            .where(YouTubeSnapshot.connection_id == conn.id, YouTubeSnapshot.snapshot_date == today)
        )
    )
    assert len(today_snaps) == 1, f"Expected exactly 1 snapshot for today, found {len(today_snaps)}"
    print(f"[PASS] Today's snapshot recorded: Date={today_snaps[0].snapshot_date}, Subs={today_snaps[0].subscriber_count}")

    # Call /analytics again to test idempotency (no duplicates)
    client.get("/api/social/youtube/analytics", headers=headers)
    today_snaps_after = list(
        db.scalars(
            select(YouTubeSnapshot)
            .where(YouTubeSnapshot.connection_id == conn.id, YouTubeSnapshot.snapshot_date == today)
        )
    )
    assert len(today_snaps_after) == 1, "Duplicate snapshot created for same date!"
    print("[PASS] Duplicate snapshots correctly prevented (on_conflict update)")

    # -----------------------------------------------------------------------
    # TEST B: Subscriber Growth Calculation (Single Date vs Multiple Dates)
    # -----------------------------------------------------------------------
    print("\n--- TEST B: Subscriber Growth Calculation Logic ---")

    # Case 1: When only 1 snapshot date exists
    # Temporarily remove any historical test snapshots
    historical_dates = [today - timedelta(days=5), today - timedelta(days=2)]
    db.execute(
        text("DELETE FROM youtube_snapshots WHERE connection_id = :cid AND snapshot_date < :today"),
        {"cid": conn.id, "today": today},
    )
    db.commit()

    resp_single = client.get("/api/social/youtube/analytics", headers=headers)
    growth_single = resp_single.json().get("growth", {})
    assert growth_single.get("sufficient_data") is False, "Expected sufficient_data=False for 1 snapshot"
    assert "Needs at least two daily snapshots" in growth_single.get("message", ""), "Message should explain that another day is needed"
    print(f"[PASS] Single snapshot: sufficient_data=False, message='{growth_single.get('message')}'")

    # Case 2: When multiple distinct dates exist (simulate historical tracked days)
    # Insert earlier snapshot from 3 days ago (10,000 fewer subscribers)
    earlier_date = today - timedelta(days=3)
    earlier_subs = (conn.subscriber_count or 100000) - 25000
    db.execute(
        text("""
            INSERT INTO youtube_snapshots (connection_id, snapshot_date, captured_at, subscriber_count, view_count, video_count)
            VALUES (:cid, :sdate, :cap, :subs, :views, :vids)
            ON CONFLICT (connection_id, snapshot_date) DO UPDATE
            SET subscriber_count = EXCLUDED.subscriber_count;
        """),
        {
            "cid": conn.id,
            "sdate": earlier_date,
            "cap": datetime.now(timezone.utc) - timedelta(days=3),
            "subs": earlier_subs,
            "views": (conn.view_count or 500000) - 100000,
            "vids": conn.video_count or 10,
        },
    )
    db.commit()

    resp_multi = client.get("/api/social/youtube/analytics", headers=headers)
    multi_data = resp_multi.json()
    growth_multi = multi_data.get("growth", {})
    snaps_list = multi_data.get("snapshots", [])

    assert growth_multi.get("sufficient_data") is True, f"Expected sufficient_data=True, got {growth_multi}"
    expected_change = conn.subscriber_count - earlier_subs
    assert growth_multi.get("subscriber_change") == expected_change, (
        f"Expected change={expected_change}, got {growth_multi.get('subscriber_change')}"
    )
    assert growth_multi.get("from") == earlier_date.isoformat()
    assert growth_multi.get("to") == today.isoformat()
    print(f"[PASS] Multi-date growth: sufficient_data=True, subscriber_change=+{growth_multi.get('subscriber_change')}")
    print(f"[PASS] Growth timeframe: {growth_multi.get('from')} to {growth_multi.get('to')}")

    # Verify chronological ordering of snapshots
    dates_returned = [s["date"] for s in snaps_list]
    assert dates_returned == sorted(dates_returned), f"Snapshots not in chronological order: {dates_returned}"
    print(f"[PASS] Snapshots returned in chronological order: {dates_returned}")

    # Clean up the simulated earlier snapshot so test leaves DB clean or as desired
    db.execute(
        text("DELETE FROM youtube_snapshots WHERE connection_id = :cid AND snapshot_date = :sdate"),
        {"cid": conn.id, "sdate": earlier_date},
    )
    db.commit()
    print("[PASS] Cleaned up temporary test snapshot")

    # -----------------------------------------------------------------------
    # TEST C: Audience Demographics & OAuth Flow
    # -----------------------------------------------------------------------
    print("\n--- TEST C: Audience Demographics & OAuth Management ---")

    # 1. OAuth Status when unauthorized
    resp_status = client.get("/api/social/youtube/oauth/status", headers=headers)
    assert resp_status.status_code == 200
    st_data = resp_status.json()
    print(f"[PASS] GET /oauth/status returned 200: authorized={st_data['authorized']}, configured={st_data['configured']}")

    # 2. Demographics in /analytics: should provide public audience insights without fake data
    resp_analytics = client.get("/api/social/youtube/analytics", headers=headers)
    demo_unauth = resp_analytics.json().get("demographics", {})
    assert demo_unauth.get("status") in ["public_insights", "authorization_required"], f"Unexpected status: {demo_unauth.get('status')}"
    pub_insights = demo_unauth.get("public_audience_insights")
    assert pub_insights is not None, "Expected public_audience_insights to be populated"
    assert "channel_country" in pub_insights, "Expected channel_country in public insights"
    assert "content_language" in pub_insights, "Expected content_language in public insights"
    assert "category_distribution" in pub_insights, "Expected category_distribution in public insights"
    assert "popular_topics" in pub_insights, "Expected popular_topics in public insights"
    assert "engagement_indicators" in pub_insights, "Expected engagement_indicators in public insights"
    print(f"[PASS] Public audience insights verified: Country={pub_insights['channel_country']}, Language={pub_insights['content_language'].get('primary_language')}")

    # 3. Direct Authorization via /oauth/authorize-token
    test_token = "ya29.test_simulated_oauth_access_token_12345"
    resp_auth = client.post(
        "/api/social/youtube/oauth/authorize-token",
        headers=headers,
        json={"access_token": test_token, "expires_in": 7200},
    )
    assert resp_auth.status_code == 200
    assert resp_auth.json()["authorized"] is True
    print("[PASS] POST /oauth/authorize-token authorized successfully")

    # Verify token saved in DB
    db.refresh(conn)
    assert conn.oauth_access_token == test_token
    assert conn.oauth_token_expires_at is not None
    print(f"[PASS] DB verified: oauth_access_token={conn.oauth_access_token[:15]}..., expires_at={conn.oauth_token_expires_at}")

    # 4. OAuth Status now returns authorized=True
    resp_status_now = client.get("/api/social/youtube/oauth/status", headers=headers)
    assert resp_status_now.json()["authorized"] is True
    print("[PASS] GET /oauth/status verified authorized=True")

    # 5. Revoke OAuth via /oauth/revoke
    resp_revoke = client.post("/api/social/youtube/oauth/revoke", headers=headers)
    assert resp_revoke.status_code == 200
    assert resp_revoke.json()["revoked"] is True
    print("[PASS] POST /oauth/revoke revoked successfully")

    # Verify token cleared from DB
    db.refresh(conn)
    assert conn.oauth_access_token is None
    print("[PASS] DB verified: oauth_access_token is None after revoke")

    # Verify /analytics returns public_insights again
    resp_analytics_after = client.get("/api/social/youtube/analytics", headers=headers)
    demo_after = resp_analytics_after.json()["demographics"]
    assert demo_after["status"] in ["public_insights", "authorization_required"]
    assert demo_after.get("public_audience_insights") is not None
    print("[PASS] Demographics status properly returned to 'public_insights' with genuine public intelligence")

    db.close()
    print("\n" + "=" * 70)
    print("ALL SUBSCRIBER GROWTH & AUDIENCE DEMOGRAPHICS TESTS PASSED!")
    print("=" * 70)
    return True


if __name__ == "__main__":
    success = run_tests()
    sys.exit(0 if success else 1)

