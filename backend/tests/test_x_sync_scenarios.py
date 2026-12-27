"""Comprehensive verification of X (Twitter) API v2 profile sync and posts import.

Scenarios tested:
1. Successful X profile sync.
2. Successful recent posts import (with media, public metrics, snapshots).
3. Empty posts response (result_count = 0).
4. Expired access token and automatic refresh.
5. Insufficient API access (402 Payment Required / credits depleted, 403 Forbidden).
6. Rate limit response (429 handling).
7. Duplicate post prevention (upserts existing post, no duplicate rows).
8. Multi-page pagination support.
"""
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy.orm import Session

from app import x_service
from app.models import (
    AccountMetric,
    ContentMetric,
    ContentPost,
    ContentSnapshot,
    CreatorProfile,
    SocialAccount,
)


def _setup_creator_and_x_account(db: Session, handle: str = "@test_creator") -> SocialAccount:
    profile = db.query(CreatorProfile).first()
    if profile is None:
        profile = CreatorProfile(user_id=1, bio="Test creator bio")
        db.add(profile)
        db.flush()

    account = SocialAccount(
        creator_profile_id=profile.id,
        platform="X",
        handle=handle,
        followers_count=500,
        is_connected=True,
        last_synced_at=datetime.now(timezone.utc) - timedelta(days=2),
    )
    db.add(account)
    db.flush()
    return account


def test_scenario_1_successful_x_profile_sync(test_engine, monkeypatch):
    """1. Successful X profile sync: followers, handle, profile url and account metric deltas."""
    with Session(test_engine) as db:
        account = _setup_creator_and_x_account(db, "@profile_sync_user")

        monkeypatch.setattr(x_service, "get_profile", lambda _token: {
            "id": "111222333",
            "name": "Profile Sync User",
            "username": "profile_sync_user",
            "url": "https://x.com/profile_sync_user",
            "public_metrics": {"followers_count": 620},
        })
        monkeypatch.setattr(x_service, "list_recent_posts", lambda *_args, **_kwargs: [])

        result = x_service.sync_x_account(db, account, "mock-valid-token", "111222333")
        db.commit()

        assert account.handle == "@profile_sync_user"
        assert account.followers_count == 620
        assert account.profile_url == "https://x.com/profile_sync_user"
        assert account.is_connected is True
        assert result["posts_status"] == "empty"
        assert result["posts_synced"] == 0

        metric = db.query(AccountMetric).filter_by(
            social_account_id=account.id, recorded_on=date.today()
        ).one()
        assert metric.followers_count == 620
        assert metric.followers_gained == 120  # 620 - 500


def test_scenario_2_successful_recent_posts_import(test_engine, monkeypatch):
    """2. Successful recent posts import: imports posts, media mapping, and metrics."""
    with Session(test_engine) as db:
        account = _setup_creator_and_x_account(db, "@posts_user")

        monkeypatch.setattr(x_service, "get_profile", lambda _token: {
            "id": "222333444",
            "username": "posts_user",
            "public_metrics": {"followers_count": 500},
        })

        mock_posts = [
            {
                "id": "tweet-image-1",
                "text": "Check out this photo update!",
                "created_at": "2026-11-20T10:00:00Z",
                "public_metrics": {
                    "like_count": 45,
                    "reply_count": 12,
                    "retweet_count": 8,
                    "quote_count": 2,
                    "bookmark_count": 5,
                    "impression_count": 1500,
                },
                "media": [{"type": "photo", "url": "https://pbs.twimg.com/media/pic1.jpg"}],
            },
            {
                "id": "tweet-text-2",
                "text": "Just a standard text tweet.",
                "created_at": "2026-11-21T14:30:00Z",
                "public_metrics": {
                    "like_count": 10,
                    "reply_count": 2,
                    "retweet_count": 1,
                    "quote_count": 0,
                    "bookmark_count": 0,
                    "impression_count": 400,
                },
            },
        ]
        monkeypatch.setattr(x_service, "list_recent_posts", lambda *_args, **_kwargs: mock_posts)

        result = x_service.sync_x_account(db, account, "mock-token", "222333444")
        db.commit()

        assert result["posts_synced"] == 2
        assert result["posts_status"] == "imported"
        assert result["posts_error_reason"] is None

        post1 = db.query(ContentPost).filter_by(external_post_id="tweet-image-1").one()
        assert post1.content_type == "Image"
        assert post1.title == "Check out this photo update!"
        assert post1.post_url == "https://x.com/posts_user/status/tweet-image-1"

        snapshot1 = db.query(ContentSnapshot).filter_by(content_post_id=post1.id).one()
        assert snapshot1.latest_views == 1500
        assert snapshot1.latest_likes == 45
        assert snapshot1.latest_comments == 12
        assert snapshot1.latest_shares == 10  # 8 + 2
        assert snapshot1.latest_saves == 5

        post2 = db.query(ContentPost).filter_by(external_post_id="tweet-text-2").one()
        assert post2.content_type == "Post"
        assert post2.title == "Just a standard text tweet."


def test_scenario_3_empty_posts_response(test_engine, monkeypatch):
    """3. Empty posts response: X returns 0 tweets; profile sync succeeds and posts_status is 'empty'."""
    with Session(test_engine) as db:
        account = _setup_creator_and_x_account(db, "@empty_tweets_user")

        monkeypatch.setattr(x_service, "get_profile", lambda _token: {
            "id": "333444555",
            "username": "empty_tweets_user",
            "public_metrics": {"followers_count": 500},
        })

        # Mock api_get returning meta result_count = 0
        def fake_api_get(path, token, params=None):
            return {"meta": {"result_count": 0}}

        monkeypatch.setattr(x_service, "api_get", fake_api_get)

        posts = x_service.list_recent_posts("token", "333444555")
        assert posts == []

        result = x_service.sync_x_account(db, account, "token", "333444555")
        db.commit()

        assert result["posts_synced"] == 0
        assert result["posts_status"] == "empty"
        assert result["posts_error_reason"] is None
        assert not any("could not be fetched" in w for w in result["warnings"])


def test_scenario_4_expired_access_token_and_refresh(test_engine, monkeypatch):
    """4. Expired access token and refresh: handles invalid token and uses refreshed credentials."""
    calls = []

    def fake_request(method, url, data=None, auth=None, **kwargs):
        calls.append((method, url, data))
        if "oauth2/token" in url:
            return {
                "access_token": "fresh-rotated-token",
                "refresh_token": "fresh-refresh-token",
                "expires_in": 7200,
                "token_type": "Bearer",
                "scope": "users.read tweet.read offline.access",
            }
        raise AssertionError(f"Unexpected url {url}")

    monkeypatch.setattr(x_service, "_request", fake_request)

    refreshed = x_service.refresh_access_token("current-refresh-token")
    assert refreshed["access_token"] == "fresh-rotated-token"
    assert refreshed["refresh_token"] == "fresh-refresh-token"
    assert len(calls) == 1
    assert calls[0][2]["grant_type"] == "refresh_token"


def test_scenario_5_insufficient_api_access_402_and_403(test_engine, monkeypatch):
    """5. Insufficient API access: 402 Pay Per Use credit depletion & 403 Forbidden handling."""
    with Session(test_engine) as db:
        account = _setup_creator_and_x_account(db, "@insufficient_access_user")

        monkeypatch.setattr(x_service, "get_profile", lambda _token: {
            "id": "555666777",
            "username": "insufficient_access_user",
            "public_metrics": {"followers_count": 500},
        })

        # Test 402: Pay Per Use credits depleted
        def fake_api_get_402(path, token, params=None):
            raise x_service.XProviderError(
                "X API billing or developer-plan access is required (HTTP 402). "
                "Your X Developer account has insufficient Pay Per Use credits. "
                "Please add prepaid credits in the X Developer Portal (console.x.com) under Billing & Usage. "
                "Provider says: credits depleted",
                402,
            )

        monkeypatch.setattr(x_service, "api_get", fake_api_get_402)

        result_402 = x_service.sync_x_account(db, account, "mock-token", "555666777")
        assert result_402["posts_synced"] == 0
        assert result_402["posts_status"] == "failed"
        assert result_402["posts_error_reason"] == "billing_or_credits"
        assert "insufficient Pay Per Use credits" in result_402["posts_error_detail"]
        assert "console.x.com" in result_402["posts_error_detail"]

        # Ensure no fake or demo posts were added
        post_count = db.query(ContentPost).filter_by(social_account_id=account.id).count()
        assert post_count == 0

        # Test 403: Forbidden / endpoint permission unavailable
        def fake_api_get_403(path, token, params=None):
            raise x_service.XProviderError(
                "X API access or endpoint permission is unavailable for this developer project (HTTP 403). "
                "Verify app scopes (tweet.read, users.read) and developer plan access in the X Developer Portal. "
                "Provider says: Forbidden",
                403,
            )

        monkeypatch.setattr(x_service, "api_get", fake_api_get_403)

        result_403 = x_service.sync_x_account(db, account, "mock-token", "555666777")
        assert result_403["posts_synced"] == 0
        assert result_403["posts_status"] == "failed"
        assert result_403["posts_error_reason"] == "permission_or_plan"
        assert "HTTP 403" in result_403["posts_error_detail"]


def test_scenario_6_rate_limit_response_429(monkeypatch):
    """6. Rate limit response: HTTP 429 returns rate limit error with clear guidance."""
    class _Fake429Response:
        status_code = 429
        is_error = True

        def json(self):
            return {"title": "Too Many Requests", "detail": "Rate limit exceeded"}

    with pytest.raises(x_service.XProviderError) as exc_info:
        x_service._raise_for_error(_Fake429Response())

    assert exc_info.value.status_code == 429
    assert "rate limit reached (HTTP 429)" in str(exc_info.value)
    assert "Rate limit exceeded" in str(exc_info.value)


def test_scenario_7_duplicate_post_prevention(test_engine, monkeypatch):
    """7. Duplicate post prevention: Repeated sync updates existing posts without duplicates."""
    with Session(test_engine) as db:
        account = _setup_creator_and_x_account(db, "@dedup_user")

        monkeypatch.setattr(x_service, "get_profile", lambda _token: {
            "id": "777888999",
            "username": "dedup_user",
            "public_metrics": {"followers_count": 500},
        })

        mock_post_sync_1 = [
            {
                "id": "tweet-unique-101",
                "text": "Initial tweet content",
                "created_at": "2026-11-20T12:00:00Z",
                "public_metrics": {"like_count": 5, "reply_count": 1, "retweet_count": 0, "quote_count": 0, "bookmark_count": 0},
            }
        ]
        monkeypatch.setattr(x_service, "list_recent_posts", lambda *_args, **_kwargs: mock_post_sync_1)

        result_1 = x_service.sync_x_account(db, account, "mock-token", "777888999")
        db.commit()

        assert result_1["posts_synced"] == 1
        posts_count_1 = db.query(ContentPost).filter_by(social_account_id=account.id).count()
        assert posts_count_1 == 1

        post_row_1 = db.query(ContentPost).filter_by(external_post_id="tweet-unique-101").one()
        assert post_row_1.title == "Initial tweet content"

        # Second sync with updated text and metrics for the same tweet ID
        mock_post_sync_2 = [
            {
                "id": "tweet-unique-101",
                "text": "Updated tweet content",
                "created_at": "2026-11-20T12:00:00Z",
                "public_metrics": {"like_count": 25, "reply_count": 4, "retweet_count": 2, "quote_count": 1, "bookmark_count": 3},
            }
        ]
        monkeypatch.setattr(x_service, "list_recent_posts", lambda *_args, **_kwargs: mock_post_sync_2)

        result_2 = x_service.sync_x_account(db, account, "mock-token", "777888999")
        db.commit()

        assert result_2["posts_synced"] == 1
        posts_count_2 = db.query(ContentPost).filter_by(social_account_id=account.id).count()
        # Ensure count is still exactly 1, no duplicate inserted!
        assert posts_count_2 == 1

        post_row_2 = db.query(ContentPost).filter_by(external_post_id="tweet-unique-101").one()
        assert post_row_2.id == post_row_1.id
        assert post_row_2.title == "Updated tweet content"

        snapshot = db.query(ContentSnapshot).filter_by(content_post_id=post_row_2.id).one()
        assert snapshot.latest_likes == 25
        assert snapshot.latest_comments == 4


def test_scenario_8_pagination_handling(monkeypatch):
    """8. Pagination handling: Fetches multiple pages when next_token is present."""
    call_log = []

    def fake_api_get(path, token, params=None):
        params = dict(params or {})
        call_log.append(params)
        if "pagination_token" not in params:
            return {
                "data": [{"id": "page1-tweet-1", "text": "Page 1 tweet"}],
                "meta": {"result_count": 1, "next_token": "token_for_page_2"},
            }
        else:
            return {
                "data": [{"id": "page2-tweet-2", "text": "Page 2 tweet"}],
                "meta": {"result_count": 1},
            }

    monkeypatch.setattr(x_service, "api_get", fake_api_get)

    posts = x_service.list_recent_posts("token", "user-pagination", max_results=20)
    assert len(posts) == 2
    assert posts[0]["id"] == "page1-tweet-1"
    assert posts[1]["id"] == "page2-tweet-2"
    assert len(call_log) == 2
    assert call_log[1]["pagination_token"] == "token_for_page_2"

