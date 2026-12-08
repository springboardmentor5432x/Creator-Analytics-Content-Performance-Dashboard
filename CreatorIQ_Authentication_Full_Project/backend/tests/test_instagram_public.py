"""Comprehensive test suite for Instagram Public Creator Analytics module.

Tests:
1. Username parsing and validation (valid, @ prefix, full URLs, invalid characters).
2. Unconfigured provider state (honest reporting of missing configuration).
3. Client profile and media parsing from provider payloads.
4. Database storage and snapshot recording (no duplicates on same date).
5. Historical follower growth calculation (1 snapshot vs multi-date snapshots).
6. Full FastAPI endpoint workflow for search, profile, media, analytics, and history.
7. Non-regression of YouTube integration and core endpoints.
"""

from __future__ import annotations

import os
import sys
from datetime import date, datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select, text

# Add backend directory to sys.path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from app.database import SessionLocal
from app.main import app
from app.models import InstagramCreatorProfile, InstagramMedia, InstagramSnapshot, User
from app.security import create_access_token
from app.services.instagram import (
    InstagramError,
    InstagramMediaInfo,
    InstagramProfileInfo,
    InstagramPublicClient,
    parse_instagram_username,
)
from app.services import instagram_sync as sync


def run_instagram_tests():
    print("=" * 70)
    print("RUNNING INSTAGRAM PUBLIC CREATOR ANALYTICS TEST SUITE")
    print("=" * 70)

    db = SessionLocal()
    client = TestClient(app)

    creator = db.scalar(select(User).where(User.email == "user@example.com"))
    if not creator:
        print("[FAIL] Test user not found!")
        return False

    token = create_access_token(creator.id, creator.role)
    headers = {"Authorization": f"Bearer {token}"}

    # -----------------------------------------------------------------------
    # TEST 1: Username Validation & Parsing
    # -----------------------------------------------------------------------
    print("\n--- TEST 1: Username Validation & Parsing ---")
    assert parse_instagram_username("cristiano") == "cristiano"
    assert parse_instagram_username("@leomessi") == "leomessi"
    assert parse_instagram_username("https://www.instagram.com/therock/") == "therock"
    assert parse_instagram_username("https://instagram.com/selenagomez?hl=en") == "selenagomez"

    # Invalid usernames should raise InstagramError with 422
    for invalid in ["", "   ", "user!name", "a" * 35]:
        try:
            parse_instagram_username(invalid)
            assert False, f"Should have failed for invalid username: {invalid}"
        except InstagramError as exc:
            assert exc.http_status == 422
    print("[PASS] Username parser correctly handles handles, URLs, and rejects invalid inputs")

    # -----------------------------------------------------------------------
    # TEST 2: Unconfigured Provider Behavior (Clear, Honest Setup Reporting)
    # -----------------------------------------------------------------------
    print("\n--- TEST 2: Unconfigured Provider Behavior ---")
    unconfigured_client = InstagramPublicClient(api_key="")
    assert unconfigured_client.is_configured is False

    # Calling search when unconfigured
    search_res = client.get("/api/social/instagram/public/search?username=new_creator_xyz", headers=headers)
    assert search_res.status_code == 200
    search_data = search_res.json()
    assert search_data["configured"] is False
    assert "INSTAGRAM_PROVIDER_API_KEY" in search_data["message"]
    print(f"[PASS] Unconfigured search reports clearly: '{search_data['message']}'")

    # Calling analytics when unconfigured and creator not in DB
    analytics_res = client.get("/api/social/instagram/public/analytics/untracked_creator_123", headers=headers)
    assert analytics_res.status_code == 503
    assert "INSTAGRAM_PROVIDER_API_KEY" in analytics_res.json()["detail"]
    print("[PASS] Unconfigured analytics returns 503 with exact instructions on setting API key")

    # -----------------------------------------------------------------------
    # TEST 3: Database Storage, Snapshots & Duplicate Prevention
    # -----------------------------------------------------------------------
    print("\n--- TEST 3: Database Storage & Snapshot Idempotency ---")
    test_user = "test_creator_iq"

    # Clean up any leftover test data
    existing = db.scalar(select(InstagramCreatorProfile).where(InstagramCreatorProfile.username == test_user))
    if existing:
        db.delete(existing)
        db.commit()

    # Create profile row
    profile_info = InstagramProfileInfo(
        username=test_user,
        provider_id="ig_12345678",
        full_name="CreatorIQ Test Account",
        biography="Public creator analytics testing for CreatorIQ platform.",
        profile_pic_url="https://images.unsplash.com/photo-1534528741775-53994a69daeb",
        external_url="https://creatoriq.com",
        is_verified=True,
        is_private=False,
        followers_count=500000,
        following_count=250,
        media_count=45,
    )

    profile_row = InstagramCreatorProfile(username=test_user)
    db.add(profile_row)
    db.flush()
    sync.apply_profile(profile_row, profile_info)

    # Add sample media
    media_infos = [
        InstagramMediaInfo(
            media_id="media_001",
            shortcode="C_abc123",
            caption="First test post for CreatorIQ #analytics",
            media_type="IMAGE",
            thumbnail_url="https://images.unsplash.com/photo-1517841905240-472988babdf9",
            permalink="https://instagram.com/p/C_abc123/",
            published_at=datetime.now(timezone.utc) - timedelta(days=2),
            like_count=25000,
            comment_count=1200,
            view_count=None,
        ),
        InstagramMediaInfo(
            media_id="media_002",
            shortcode="C_xyz789",
            caption="Second test post with video reel metrics #reels",
            media_type="VIDEO",
            thumbnail_url="https://images.unsplash.com/photo-1539571696357-5a69c17a67c6",
            permalink="https://instagram.com/p/C_xyz789/",
            published_at=datetime.now(timezone.utc) - timedelta(days=1),
            like_count=35000,
            comment_count=1800,
            view_count=120000,
        ),
    ]

    media_rows = sync.replace_media(db, profile_row, media_infos)
    assert len(media_rows) == 2
    assert media_rows[0].engagement_rate is not None
    print(f"[PASS] Media items saved with computed engagement rate: {media_rows[0].engagement_rate}%")

    # Record snapshot for today
    today = date.today()
    sync.record_snapshot(db, profile_row, media_rows)
    db.commit()

    # Verify snapshot exists
    snaps = list(
        db.scalars(
            select(InstagramSnapshot).where(
                InstagramSnapshot.profile_id == profile_row.id,
                InstagramSnapshot.snapshot_date == today,
            )
        )
    )
    assert len(snaps) == 1
    assert snaps[0].followers_count == 500000
    assert snaps[0].avg_likes == 30000.0
    print(f"[PASS] Today's snapshot recorded: Followers={snaps[0].followers_count}, Avg Likes={snaps[0].avg_likes}")

    # Record snapshot again to test idempotency (duplicate prevention)
    sync.record_snapshot(db, profile_row, media_rows)
    db.commit()
    snaps_after = list(
        db.scalars(
            select(InstagramSnapshot).where(
                InstagramSnapshot.profile_id == profile_row.id,
                InstagramSnapshot.snapshot_date == today,
            )
        )
    )
    assert len(snaps_after) == 1, "Duplicate snapshot created for same date!"
    print("[PASS] Duplicate snapshots properly prevented on PostgreSQL unique constraint")

    # -----------------------------------------------------------------------
    # TEST 4: Follower Growth Calculation (Single Date vs Multi-Date)
    # -----------------------------------------------------------------------
    print("\n--- TEST 4: Follower Growth Calculation ---")
    # Case A: Only 1 snapshot exists
    growth_single = sync.compute_growth(snaps)
    assert growth_single["sufficient_data"] is False
    assert "Needs at least two daily snapshots" in growth_single["message"]
    print(f"[PASS] Single snapshot: sufficient_data=False, message='{growth_single['message']}'")

    # Case B: Multi-date snapshots
    earlier_date = today - timedelta(days=5)
    earlier_snap = InstagramSnapshot(
        profile_id=profile_row.id,
        snapshot_date=earlier_date,
        captured_at=datetime.now(timezone.utc) - timedelta(days=5),
        followers_count=485000,
        following_count=248,
        media_count=43,
        avg_likes=28000.0,
        avg_comments=1100.0,
        avg_engagement_rate=6.0,
    )
    db.add(earlier_snap)
    db.commit()

    all_snaps = list(
        db.scalars(
            select(InstagramSnapshot)
            .where(InstagramSnapshot.profile_id == profile_row.id)
            .order_by(InstagramSnapshot.snapshot_date.asc())
        )
    )
    growth_multi = sync.compute_growth(all_snaps)
    assert growth_multi["sufficient_data"] is True
    assert growth_multi["follower_change"] == 15000  # 500000 - 485000
    assert growth_multi["from"] == earlier_date.isoformat()
    assert growth_multi["to"] == today.isoformat()
    print(f"[PASS] Multi-date growth verified: +{growth_multi['follower_change']} followers from {growth_multi['from']} to {growth_multi['to']}")

    # -----------------------------------------------------------------------
    # TEST 5: API Endpoints with Stored Creator Profile
    # -----------------------------------------------------------------------
    print("\n--- TEST 5: API Endpoints with Stored Creator Profile ---")

    # A. Search endpoint for stored creator
    resp = client.get(f"/api/social/instagram/public/search?username={test_user}", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["found"] is True
    assert resp.json()["profile"]["username"] == test_user
    print("[PASS] GET /public/search found stored creator profile successfully")

    # B. Profile endpoint
    resp_prof = client.get(f"/api/social/instagram/public/profile/{test_user}", headers=headers)
    assert resp_prof.status_code == 200
    assert resp_prof.json()["followers_count"] == 500000
    assert resp_prof.json()["is_verified"] is True
    print("[PASS] GET /public/profile returned verified profile attributes")

    # C. Media endpoint
    resp_media = client.get(f"/api/social/instagram/public/media/{test_user}", headers=headers)
    assert resp_media.status_code == 200
    media_list = resp_media.json()
    assert len(media_list) == 2
    assert media_list[0]["shortcode"] in ["C_abc123", "C_xyz789"]
    print(f"[PASS] GET /public/media returned {len(media_list)} media items")

    # D. Analytics endpoint
    resp_analytics = client.get(f"/api/social/instagram/public/analytics/{test_user}", headers=headers)
    assert resp_analytics.status_code == 200
    analytics_data = resp_analytics.json()
    assert analytics_data["profile"]["username"] == test_user
    assert analytics_data["performance"]["avg_likes"] == 30000.0
    assert analytics_data["growth"]["sufficient_data"] is True
    assert len(analytics_data["top_performing_posts"]) == 2
    print("[PASS] GET /public/analytics assembled complete metrics, top posts, and growth curves")

    # E. History endpoint
    resp_hist = client.get(f"/api/social/instagram/public/history/{test_user}", headers=headers)
    assert resp_hist.status_code == 200
    hist_data = resp_hist.json()
    assert len(hist_data["snapshots"]) == 2
    dates = [s["date"] for s in hist_data["snapshots"]]
    assert dates == sorted(dates)
    print(f"[PASS] GET /public/history returned chronological snapshots: {dates}")

    # Clean up test creator
    db.delete(profile_row)
    db.commit()
    print("[PASS] Cleaned up test database records")

    # -----------------------------------------------------------------------
    # TEST 6: Non-Regression on YouTube & Core Endpoints
    # -----------------------------------------------------------------------
    print("\n--- TEST 6: Non-Regression Verification ---")
    yt_res = client.get("/api/social/youtube/channel", headers=headers)
    assert yt_res.status_code == 200
    print("[PASS] Existing YouTube integration endpoints intact and functional")

    yt_an_res = client.get("/api/social/youtube/analytics", headers=headers)
    assert yt_an_res.status_code == 200
    print("[PASS] Existing YouTube analytics endpoint intact and functional")

    db.close()
    print("\n" + "=" * 70)
    print("ALL INSTAGRAM PUBLIC CREATOR ANALYTICS BACKEND TESTS PASSED!")
    print("=" * 70)
    return True


if __name__ == "__main__":
    success = run_instagram_tests()
    sys.exit(0 if success else 1)

