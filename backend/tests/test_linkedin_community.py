import uuid
from contextlib import contextmanager
from datetime import date, datetime, timezone
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.models import AccountMetric, CreatorProfile, LinkedInCommunityCredential, SocialAccount, User
from app.services import linkedin as community


def _creator_profile(db: Session) -> CreatorProfile:
    user = db.query(User).filter_by(email="demo@creatoriq.dev").one()
    return db.query(CreatorProfile).filter_by(user_id=user.id).one()


@contextmanager
def _isolated_linkedin_account(test_engine, *, handle="LinkedIn Test", followers=179, member_id="member-123", profile_data=None):
    SessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    unique = uuid.uuid4().hex[:8]
    with SessionLocal() as db:
        profile = _creator_profile(db)
        account = SocialAccount(
            creator_profile_id=profile.id,
            platform="LinkedIn",
            handle=f"{handle}-{unique}",
            followers_count=followers,
            is_connected=True,
            profile_url="https://www.linkedin.com/",
            last_synced_at=datetime(2026, 11, 18, tzinfo=timezone.utc),
        )
        db.add(account)
        db.flush()
        row = LinkedInCommunityCredential(
            social_account_id=account.id,
            provider_account_id=member_id,
            encrypted_access_token="encrypted-access",
            encrypted_refresh_token=None,
            token_type="Bearer",
            scopes=["r_basicprofile", "r_1st_connections_size", "r_member_profileAnalytics"],
            expires_at=datetime(2099, 1, 1, tzinfo=timezone.utc),
            profile_data=dict(profile_data or {"member_id": member_id, "full_name": handle}),
        )
        db.add(row)
        db.commit()
        account_id = account.id
    try:
        yield account_id
    finally:
        with SessionLocal() as db:
            db.query(AccountMetric).filter(AccountMetric.social_account_id == account_id).delete(synchronize_session=False)
            db.query(LinkedInCommunityCredential).filter(LinkedInCommunityCredential.social_account_id == account_id).delete(synchronize_session=False)
            db.query(SocialAccount).filter(SocialAccount.id == account_id).delete(synchronize_session=False)
            db.commit()


def _mock_loaded_credential(member_id="member-123", profile_data=None, account_id=1):
    return SimpleNamespace(
        social_account_id=account_id,
        provider_account_id=member_id,
        access_token="community-access-token",
        refresh_token=None,
        token_type="Bearer",
        scopes=("r_basicprofile", "r_1st_connections_size", "r_member_profileAnalytics"),
        expires_at=datetime(2099, 1, 1, tzinfo=timezone.utc),
        profile_data=dict(profile_data or {"member_id": member_id, "full_name": "LinkedIn Demo"}),
    )


def test_community_authorization_uses_community_app(monkeypatch):
    monkeypatch.setattr(settings, "linkedin_community_client_id", "community-client")
    monkeypatch.setattr(settings, "linkedin_community_redirect_uri", "http://localhost:8001/api/integrations/linkedin/callback")
    monkeypatch.setattr(settings, "linkedin_community_oauth_scopes", "r_basicprofile r_1st_connections_size r_member_profileAnalytics r_member_social")

    url = community.build_community_authorization_url("secure-state")
    parsed = urlparse(url)
    query = parse_qs(parsed.query)

    assert parsed.scheme == "https"
    assert parsed.netloc == "www.linkedin.com"
    assert query["client_id"] == ["community-client"]
    assert query["redirect_uri"] == ["http://localhost:8001/api/integrations/linkedin/callback"]
    assert query["scope"] == ["r_basicprofile r_1st_connections_size r_member_profileAnalytics r_member_social"]
    assert query["state"] == ["secure-state"]


def test_community_token_exchange_uses_form_data(monkeypatch):
    captured = {}

    class Response:
        status_code = 200
        is_error = False
        headers = {}
        content = b'{"access_token":"community-token","expires_in":3600}'

        def json(self):
            return {"access_token": "community-token", "expires_in": 3600}

    class Client:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def request(self, method, url, **kwargs):
            captured.update(method=method, url=url, kwargs=kwargs)
            return Response()

    monkeypatch.setattr(community.httpx, "Client", Client)
    monkeypatch.setattr(settings, "linkedin_community_client_id", "community-client")
    monkeypatch.setattr(settings, "linkedin_community_client_secret", "community-secret")
    monkeypatch.setattr(settings, "linkedin_community_redirect_uri", "http://localhost:8001/api/integrations/linkedin/callback")

    result = community.exchange_community_authorization_code("authorization-code")

    assert result["access_token"] == "community-token"
    assert captured["method"] == "POST"
    assert "json" not in captured["kwargs"]
    assert captured["kwargs"]["data"] == {
        "grant_type": "authorization_code",
        "code": "authorization-code",
        "client_id": "community-client",
        "client_secret": "community-secret",
        "redirect_uri": "http://localhost:8001/api/integrations/linkedin/callback",
    }


def test_community_profile_parsing_and_image(monkeypatch):
    monkeypatch.setattr(
        community,
        "_v2_request",
        lambda *args, **kwargs: {
            "id": "member-123",
            "localizedFirstName": "Alex",
            "localizedLastName": "Morgan",
            "localizedHeadline": "Creator",
            "profilePicture": {
                "displayImage~": {
                    "elements": [
                        {"identifiers": [{"identifier": "https://media.example/profile.jpg"}]}
                    ]
                }
            },
        },
    )

    profile = community.get_community_profile("community-token")

    assert profile["member_id"] == "member-123"
    assert profile["full_name"] == "Alex Morgan"
    assert profile["headline"] == "Creator"
    assert profile["profile_picture_url"] == "https://media.example/profile.jpg"


def test_rest_request_uses_linkedin_version_and_community_token(monkeypatch):
    captured = {}

    class Response:
        status_code = 200
        is_error = False
        content = b'{"elements": []}'
        headers = {"x-li-uuid": "corr-1"}

        def json(self):
            return {"elements": []}

    class Client:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url, params=None, headers=None):
            captured.update(url=url, params=params, headers=headers)
            return Response()

    monkeypatch.setattr(community.httpx, "Client", Client)
    monkeypatch.setattr(settings, "linkedin_community_api_version", "202610")
    monkeypatch.setattr(settings, "linkedin_community_api_base_url", "https://api.linkedin.com")

    community._rest_request("rest/memberCreatorPostAnalytics", "community-access-token", {"q": "me"})

    assert captured["url"] == "https://api.linkedin.com/rest/memberCreatorPostAnalytics?q=me"
    assert captured["headers"]["Authorization"] == "Bearer community-access-token"
    assert captured["headers"]["Linkedin-Version"] == "202610"
    assert captured["headers"]["X-Restli-Protocol-Version"] == "2.0.0"


def test_member_creator_analytics_requests_all_five_metrics_and_parses_variants(monkeypatch):
    calls = []

    def fake_rest(path, token, params=None):
        calls.append((path, token, dict(params or {})))
        metric = params["queryType"]
        payloads = {
            "IMPRESSION": {"elements": [{"metricType": "IMPRESSION", "count": 1200}]},
            "MEMBERS_REACHED": {"elements": [{"metricType": {"com.linkedin.voyager.analytics.MetricType": "MEMBERS_REACHED"}, "value": 900}]},
            "REACTION": {"elements": [{"count": 77}]},
            "COMMENT": {"elements": []},  # missing/empty -> None
            "RESHARE": {"count": 5},
        }
        return payloads[metric]

    monkeypatch.setattr(community, "_rest_request", fake_rest)
    result = community.get_member_creator_analytics("community-access-token")

    assert [c[2]["queryType"] for c in calls] == ["IMPRESSION", "MEMBERS_REACHED", "REACTION", "COMMENT", "RESHARE"]
    assert all(c[2]["q"] == "me" and c[2]["aggregation"] == "TOTAL" for c in calls)
    assert all(c[1] == "community-access-token" for c in calls)
    assert result["metrics"] == {
        "impressions": 1200,
        "members_reached": 900,
        "reactions": 77,
        "comments": None,
        "reshares": 5,
    }
    assert result["warnings"] == []


def test_member_creator_daily_impressions_approach_a_complete_date_range_and_parses_series(monkeypatch):
    calls = []

    class FixedDate(date):
        @classmethod
        def today(cls):
            return cls(2026, 11, 18)

    def fake_rest(path, token, params=None):
        calls.append((path, token, dict(params or {})))
        return {
            "elements": [
                {"dateRange": {"start": {"year": 2026, "month": 10, "day": 19}}, "count": 120},
                {"dateRange": {"start": {"year": 2026, "month": 11, "day": 18}}, "count": 95},
            ]
        }

    monkeypatch.setattr(community, "date", FixedDate)
    monkeypatch.setattr(community, "_rest_request", fake_rest)
    result = community.get_member_creator_daily_analytics("community-access-token", days=30)

    impression_calls = [c for c in calls if c[2].get("queryType") == "IMPRESSION"]
    assert len(impression_calls) == 1
    assert impression_calls[0][0] == "rest/memberCreatorPostAnalytics"
    params = impression_calls[0][2]
    # A. DAILY with an explicit, complete date range and pagination parameters.
    assert params["q"] == "me"
    assert params["aggregation"] == "DAILY"
    assert params["queryType"] == "IMPRESSION"
    assert params["dateRange"] == "(start:(year:2026,month:10,day:19),end:(year:2026,month:11,day:18))"
    assert params["start"] == 0
    assert params["count"] >= 30
    assert result["selected_approach"] == "A_complete_date_range"
    assert all(c[1] == "community-access-token" for c in calls)
    assert result["series"]["impressions"] == [
        {"date": "2026-10-19", "count": 120},
        {"date": "2026-11-18", "count": 95},
    ]
    # daily aggregation for supported metrics only; MEMBERS_REACHED must not be requested with DAILY
    assert [c[2]["queryType"] for c in calls] == ["IMPRESSION", "REACTION", "COMMENT", "RESHARE"]


def test_member_creator_daily_impressions_approach_b_fallback_without_daterange(monkeypatch):
    calls = []

    class FixedDate(date):
        @classmethod
        def today(cls):
            return cls(2026, 11, 18)

    def fake_rest(path, token, params=None):
        calls.append((path, token, dict(params or {})))
        # A fails (invalid param), B succeeds (lifetime daily data, no dateRange)
        if "dateRange" in (params or {}):
            raise community.LinkedInCommunityProviderError(
                "LinkedIn rejected the request. Provider says: Invalid param.",
                400,
                provider_message="Invalid param.",
                request_params=params,
            )
        return {"elements": [{"dateRange": {"start": {"year": 2026, "month": 11, "day": 18}}, "count": 42}]}

    monkeypatch.setattr(community, "date", FixedDate)
    monkeypatch.setattr(community, "_rest_request", fake_rest)
    result = community.get_member_creator_daily_analytics("community-access-token", days=30)

    impression_calls = [c for c in calls if c[2].get("queryType") == "IMPRESSION"]
    assert len(impression_calls) == 2  # A then B
    assert "dateRange" in impression_calls[0][2]
    assert "dateRange" not in impression_calls[1][2]
    assert impression_calls[1][2]["q"] == "me"
    assert impression_calls[1][2]["aggregation"] == "DAILY"
    assert impression_calls[1][2]["queryType"] == "IMPRESSION"
    assert impression_calls[1][2]["start"] == 0
    assert impression_calls[1][2]["count"] >= 30
    assert result["selected_approach"] == "B_no_date_range"
    assert result["series"]["impressions"] == [{"date": "2026-11-18", "count": 42}]


def test_member_creator_daily_impressions_both_fail_preserves_status_provider_and_error_details(monkeypatch):
    class FixedDate(date):
        @classmethod
        def today(cls):
            return cls(2026, 11, 18)

    def fake_rest(path, token, params=None):
        raise community.LinkedInCommunityProviderError(
            "LinkedIn rejected the request. Provider says: Invalid param. errorDetails: {'inputErrors':[{'code':'INVALID_PARAM'}]}",
            400,
            error_details={"inputErrors": [{"code": "INVALID_PARAM"}]},
            provider_message="Invalid param.",
            request_params=params,
        )

    monkeypatch.setattr(community, "date", FixedDate)
    monkeypatch.setattr(community, "_rest_request", fake_rest)
    result = community.get_member_creator_daily_analytics("community-access-token", days=30)

    assert result["selected_approach"] is None
    assert result["series"]["impressions"] == []
    # preserve actual HTTP status, provider message and errorDetails; do not hide original provider error
    joined = "\n".join(result["warnings"])
    assert "HTTP 400" in joined
    assert "Invalid param" in joined
    assert "errorDetails" in joined
    assert "A_complete_date_range" in joined and "B_no_date_range" in joined
    assert result["attempts"] and len([a for a in result["attempts"] if a["queryType"] == "IMPRESSION"]) == 2
    assert result["attempts"][0]["http_status"] == 400
    assert result["attempts"][0]["provider_message"] == "Invalid param."


def test_rest_request_url_encodes_daterange_via_httpx(monkeypatch):
    captured = {}

    class Response:
        status_code = 200
        is_error = False
        headers = {}
        content = b'{"elements":[]}'

        def json(self):
            return {"elements": []}

    class Client:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url, params=None, headers=None):
            # record final request as _rest_request built it
            req = community.httpx.Request("GET", url, params=params, headers=headers)
            captured["url"] = str(req.url)
            captured["headers"] = dict(headers or {})
            return Response()

    monkeypatch.setattr(community.httpx, "Client", Client)
    params = {
        "q": "me",
        "queryType": "IMPRESSION",
        "aggregation": "DAILY",
        "dateRange": "(start:(year:2026,month:10,day:19),end:(year:2026,month:11,day:18))",
    }
    community._rest_request("rest/memberCreatorPostAnalytics", "token", params)

    url = captured["url"]
    assert "dateRange=" in url
    # Rest.li 2.0 dateRange keeps literal tuple delimiters required by LinkedIn API
    assert "dateRange=(start:(year:2026,month:10,day:19),end:(year:2026,month:11,day:18))" in url
    assert "q=me" in url and "queryType=IMPRESSION" in url and "aggregation=DAILY" in url
    assert captured["headers"].get("Authorization") == "Bearer token"  # header only, never logged by us
    assert captured["headers"].get("Linkedin-Version") == community.settings.linkedin_community_api_version
    assert captured["headers"].get("X-Restli-Protocol-Version") == "2.0.0"


def test_connections_count_url_encodes_person_urn(monkeypatch):
    captured = {}

    def fake_v2(method, path, **kwargs):
        captured["path"] = path
        return {"firstDegreeSize": 210}

    monkeypatch.setattr(community, "_v2_request", fake_v2)
    count = community.get_connections_count("token", "wQvny-Y_rF")
    assert count == 210
    assert captured["path"] == "v2/connections/urn%3Ali%3Aperson%3AwQvny-Y_rF"


def test_member_post_listing_paginates_and_fetches_per_post_analytics(monkeypatch):
    calls = []

    def fake_rest(path, token, params=None):
        calls.append((path, dict(params or {})))
        if path == "rest/posts":
            if params.get("start") == 0:
                return {
                    "paging": {"start": 0, "count": 2, "total": 3},
                    "elements": [
                        {"id": "urn:li:share:101", "commentary": "Post 1", "createdAt": 1796000000000},
                        {"id": "urn:li:ugcPost:102", "commentary": "Post 2", "createdAt": 1796001000000},
                    ],
                }
            return {
                "paging": {"start": 2, "count": 2, "total": 3},
                "elements": [
                    {"id": "urn:li:share:103", "commentary": "Post 3", "createdAt": 1796002000000},
                ],
            }
        if path == "rest/memberCreatorPostAnalytics":
            return {"elements": [{"count": 10}]}
        raise AssertionError(f"Unexpected path {path}")

    monkeypatch.setattr(community, "_rest_request", fake_rest)
    result = community.get_member_posts("token", "member-123", count=2, max_posts=10)
    assert result["post_list_access_status"] == "authorized"
    assert result["posts_count"] == 3
    assert [p["id"] for p in result["posts"]] == ["urn:li:share:101", "urn:li:ugcPost:102", "urn:li:share:103"]
    assert result["posts"][0]["analytics"]["impressions"] == 10
    entity_params = [p["entity"] for path, p in calls if path == "rest/memberCreatorPostAnalytics"]
    assert "(share:urn%3Ali%3Ashare%3A101)" in entity_params
    assert "(ugcPost:urn%3Ali%3AugcPost%3A102)" in entity_params



def test_member_post_listing_restricted_returns_not_zero():
    def fake_rest(path, token, params=None):
        raise community.LinkedInCommunityProviderError("LinkedIn API permission or product access is missing.", 403)

    original = community._rest_request
    community._rest_request = fake_rest
    try:
        result = community.get_member_posts("t", "member-123")
    finally:
        community._rest_request = original

    assert result["post_list_access_status"] == "restricted"
    assert result["posts_count"] is None
    assert result["posts"] == []
    assert "approved r_member_social" in result["warning"]


def test_member_post_listing_member_permission_error_returns_restricted(monkeypatch):
    def fake_rest(path, token, params=None):
        raise community.LinkedInCommunityProviderError(
            "LinkedIn rejected the request.",
            400,
            provider_message="Member permissions must be used when using member as author",
        )

    monkeypatch.setattr(community, "_rest_request", fake_rest)
    result = community.get_member_posts("t", "member-123")

    assert result["post_list_access_status"] == "restricted"
    assert result["posts_count"] is None
    assert result["posts"] == []
    assert "approved r_member_social" in result["warning"]


def test_member_post_listing_authorized_empty_returns_zero():
    original = community._rest_request
    community._rest_request = lambda *a, **k: {"elements": []}
    try:
        result = community.get_member_posts("t", "member-123")
    finally:
        community._rest_request = original
    assert result["post_list_access_status"] == "authorized"
    assert result["posts_count"] == 0
    assert result["posts"] == []


def test_sync_community_runs_aggregates_when_post_list_forbidden(client, creator_token, test_engine, monkeypatch):
    with _isolated_linkedin_account(test_engine, member_id="member-123", followers=50) as account_id:
        monkeypatch.setattr("app.routers.integrations.load_linkedin_community_credential", lambda db, social_account_id: _mock_loaded_credential("member-123", account_id=social_account_id))
        monkeypatch.setattr("app.routers.integrations.save_linkedin_community_credential", lambda db, **kwargs: None)
        monkeypatch.setattr("app.routers.integrations.get_community_profile", lambda token: {"member_id": "member-123", "full_name": f"Alex Morgan {account_id}", "headline": "Creator", "profile_picture_url": "https://img"})

        calls = {"metrics": 0, "posts": 0}

        def fake_metrics(token):
            calls["metrics"] += 1
            assert token == "community-access-token"
            return {"metrics": {"impressions": 321, "members_reached": 210, "reactions": 45, "comments": 12, "reshares": 3}, "warnings": []}

        def fake_posts(token, member_id):
            calls["posts"] += 1
            return {"post_list_access_status": "restricted", "posts_count": None, "posts": [], "warning": "Individual personal post retrieval requires additional LinkedIn API permission. Your aggregate creator analytics are still available."}

        monkeypatch.setattr("app.routers.integrations.get_member_creator_analytics", fake_metrics)
        monkeypatch.setattr("app.routers.integrations.get_member_creator_daily_analytics", lambda token, days=30: {"series": {}, "warnings": [], "start": "2026-10-20", "end": "2026-11-18"})
        monkeypatch.setattr("app.routers.integrations.get_member_posts", fake_posts)
        monkeypatch.setattr("app.routers.integrations.get_connections_count", lambda token, member_id: 500)
        monkeypatch.setattr("app.routers.integrations.get_member_follower_count", lambda token: 179)
        monkeypatch.setattr("app.routers.integrations.get_organization_analytics", lambda token: [])

        res = client.post("/api/integrations/linkedin/community/sync", headers={"Authorization": f"Bearer {creator_token}"})
        assert res.status_code == 200, res.text
        data = res.json()
        assert calls["metrics"] == 1 and calls["posts"] == 1
        assert data["analytics"] == {"impressions": 321, "members_reached": 210, "reactions": 45, "comments": 12, "reshares": 3}
        assert data["followers"] == 179
        assert data["post_list_access_status"] == "restricted"
        assert data["posts_count"] is None
        assert data["posts"] == []


def test_sync_community_reports_genuine_empty_post_list_as_zero(client, creator_token, test_engine, monkeypatch):
    with _isolated_linkedin_account(test_engine, member_id="member-123") as account_id:
        monkeypatch.setattr("app.routers.integrations.load_linkedin_community_credential", lambda db, social_account_id: _mock_loaded_credential("member-123", account_id=social_account_id))
        monkeypatch.setattr("app.routers.integrations.save_linkedin_community_credential", lambda db, **kwargs: None)
        monkeypatch.setattr("app.routers.integrations.get_community_profile", lambda token: {"member_id": "member-123", "full_name": f"Alex Morgan {account_id}", "headline": "Creator", "profile_picture_url": None})
        monkeypatch.setattr("app.routers.integrations.get_member_creator_analytics", lambda token: {"metrics": {"impressions": 10, "members_reached": 8, "reactions": 1, "comments": 0, "reshares": 0}, "warnings": []})
        monkeypatch.setattr("app.routers.integrations.get_member_creator_daily_analytics", lambda token, days=30: {"series": {}, "warnings": [], "start": "2026-10-20", "end": "2026-11-18"})
        monkeypatch.setattr("app.routers.integrations.get_member_posts", lambda token, member_id: {"post_list_access_status": "authorized", "posts_count": 0, "posts": [], "warning": None})
        monkeypatch.setattr("app.routers.integrations.get_connections_count", lambda token, member_id: 10)
        monkeypatch.setattr("app.routers.integrations.get_member_follower_count", lambda token: 20)
        monkeypatch.setattr("app.routers.integrations.get_organization_analytics", lambda token: [])

        res = client.post("/api/integrations/linkedin/community/sync", headers={"Authorization": f"Bearer {creator_token}"})
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["post_list_access_status"] == "authorized"
        assert data["posts_count"] == 0
        assert data["posts"] == []


def test_sync_community_partial_metric_failure_does_not_break_sync(client, creator_token, test_engine, monkeypatch):
    with _isolated_linkedin_account(test_engine, member_id="member-123") as account_id:
        monkeypatch.setattr("app.routers.integrations.load_linkedin_community_credential", lambda db, social_account_id: _mock_loaded_credential("member-123", account_id=social_account_id))
        monkeypatch.setattr("app.routers.integrations.save_linkedin_community_credential", lambda db, **kwargs: None)
        monkeypatch.setattr("app.routers.integrations.get_community_profile", lambda token: {"member_id": "member-123", "full_name": f"Alex Morgan {account_id}", "headline": "Creator", "profile_picture_url": None})
        monkeypatch.setattr("app.routers.integrations.get_member_creator_analytics", lambda token: {"metrics": {"impressions": 321, "members_reached": None, "reactions": 45, "comments": None, "reshares": 3}, "warnings": ["members_reached: LinkedIn API rate limit reached. Retry later.", "comments: timeout"]})
        monkeypatch.setattr("app.routers.integrations.get_member_creator_daily_analytics", lambda token, days=30: {"series": {"impressions": []}, "warnings": ["daily_reactions: 429"], "start": "2026-10-20", "end": "2026-11-18"})
        monkeypatch.setattr("app.routers.integrations.get_member_posts", lambda token, member_id: {"post_list_access_status": "restricted", "posts_count": None, "posts": [], "warning": "Individual personal post retrieval requires additional LinkedIn API permission. Your aggregate creator analytics are still available."})
        monkeypatch.setattr("app.routers.integrations.get_connections_count", lambda token, member_id: None)
        monkeypatch.setattr("app.routers.integrations.get_member_follower_count", lambda token: 179)
        monkeypatch.setattr("app.routers.integrations.get_organization_analytics", lambda token: [])

        res = client.post("/api/integrations/linkedin/community/sync", headers={"Authorization": f"Bearer {creator_token}"})
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["analytics"]["impressions"] == 321
        assert data["analytics"]["members_reached"] is None
        assert data["followers"] == 179
        assert data["post_list_access_status"] == "restricted"
        assert data["posts_count"] is None
        assert data["warnings"]  # partial failures reported, but sync succeeded


def test_accounts_api_surfaces_linkedin_community_without_false_zero_posts(client, creator_token, test_engine):
    profile_state = {
        "member_id": "member-123",
        "full_name": "Kamalesh S",
        "headline": "Creator",
        "connections_count": 500,
        "analytics_totals": {"impressions": 321, "members_reached": 210, "reactions": 45, "comments": 12, "reshares": 3},
        "post_list_access_status": "restricted",
        "posts_count": None,
        "personal_posts": [],
        "warnings": ["Individual personal post retrieval requires additional LinkedIn API permission. Your aggregate creator analytics are still available."],
        "last_synced_at": "2026-11-18T00:00:00+00:00",
    }
    with _isolated_linkedin_account(test_engine, followers=179, member_id="member-123", profile_data=profile_state) as account_id:
        res = client.get("/api/integrations/accounts", headers={"Authorization": f"Bearer {creator_token}"})
        assert res.status_code == 200, res.text
        accounts = res.json()["accounts"]
        linkedin = next(a for a in accounts if a["id"] == account_id)
        assert linkedin["followers_count"] == 179
        assert linkedin["post_count"] is None
        assert linkedin["post_list_access_status"] == "restricted"
        assert linkedin["linkedin_community"]["analytics"]["impressions"] == 321
        assert linkedin["linkedin_community"]["analytics"]["members_reached"] == 210
        assert linkedin["linkedin_community"]["profile"]["full_name"] == "Kamalesh S"


def test_community_status_returns_stored_aggregates_and_no_false_zero(client, creator_token, test_engine):
    profile_state = {
        "member_id": "member-123",
        "full_name": "Kamalesh S",
        "headline": "Creator",
        "connections_count": 500,
        "followers": 179,
        "analytics_totals": {"impressions": 321, "members_reached": 210, "reactions": 45, "comments": 12, "reshares": 3},
        "post_list_access_status": "restricted",
        "posts_count": None,
        "personal_posts": [],
        "warnings": ["Individual personal post retrieval requires additional LinkedIn API permission. Your aggregate creator analytics are still available."],
        "last_synced_at": "2026-11-18T00:00:00+00:00",
    }
    with _isolated_linkedin_account(test_engine, followers=179, member_id="member-123", profile_data=profile_state):
        res = client.get("/api/integrations/linkedin/community/status", headers={"Authorization": f"Bearer {creator_token}"})
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["connected"] is True
        assert data["analytics"]["impressions"] == 321
        assert data["followers"] == 179
        assert data["post_list_access_status"] == "restricted"
        assert data["posts_count"] is None



def test_existing_linkedin_app_connect_route_still_works(client, creator_token, monkeypatch):
    # Existing App 1 login/connect flow must remain operational.
    monkeypatch.setattr(settings, "linkedin_client_id", "app1-client")
    monkeypatch.setattr(settings, "linkedin_client_secret", "app1-secret")
    res = client.get("/api/integrations/linkedin/connect", headers={"Authorization": f"Bearer {creator_token}"})
    assert res.status_code == 200, res.text
    assert "authorization_url" in res.json()


def test_community_callback_runs_initial_sync_and_populates_analytics(client, test_engine, monkeypatch):
    from app.routers import integrations as integrations_router
    from cryptography.fernet import Fernet

    key = Fernet.generate_key().decode("ascii")
    monkeypatch.setattr(settings, "oauth_token_encryption_key", key)
    monkeypatch.setattr(settings, "linkedin_community_client_id", "comm-client")
    monkeypatch.setattr(settings, "linkedin_community_client_secret", "comm-secret")

    SessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    with SessionLocal() as db:
        user = db.query(User).filter_by(email="demo@creatoriq.dev").one()
        state = integrations_router._new_state(db, user.id, "linkedin_community")

    monkeypatch.setattr(
        integrations_router,
        "exchange_community_authorization_code",
        lambda code: {"access_token": "comm-tok", "expires_in": 3600, "scope": "r_basicprofile r_member_postAnalytics"},
    )
    monkeypatch.setattr(
        integrations_router,
        "get_community_profile",
        lambda token: {"member_id": "cb-member-1", "full_name": "Callback Tester", "headline": "SDE", "profile_picture_url": None},
    )
    monkeypatch.setattr(
        integrations_router,
        "get_member_creator_analytics",
        lambda token: {"metrics": {"impressions": 2658, "members_reached": 582, "reactions": 71, "comments": 6, "reshares": 0}, "warnings": []},
    )
    monkeypatch.setattr(
        integrations_router,
        "get_member_creator_daily_analytics",
        lambda token, days=30: {"series": {}, "warnings": [], "start": "2026-11-01", "end": "2026-12-01"},
    )
    monkeypatch.setattr(
        integrations_router,
        "get_member_posts",
        lambda token, member_id: {"post_list_access_status": "restricted", "posts_count": None, "posts": [], "warning": "restricted"},
    )
    monkeypatch.setattr(integrations_router, "get_connections_count", lambda token, member_id: 210)
    monkeypatch.setattr(integrations_router, "get_member_follower_count", lambda token: 211)
    monkeypatch.setattr(integrations_router, "get_organization_analytics", lambda token: [])

    res = client.get(
        f"/api/integrations/linkedin/community/callback?code=cb-code&state={state}",
        follow_redirects=False,
    )
    assert res.status_code == 303
    assert "integration=linkedin_connected" in res.headers["location"]

    with SessionLocal() as db:
        cred = db.query(LinkedInCommunityCredential).filter_by(provider_account_id="cb-member-1").one()
        assert cred.profile_data["analytics_totals"]["impressions"] == 2658
        assert cred.profile_data["post_list_access_status"] == "restricted"
        assert cred.profile_data["connections_count"] == 210
        acct_id = cred.social_account_id
        db.query(AccountMetric).filter(AccountMetric.social_account_id == acct_id).delete(synchronize_session=False)
        db.query(LinkedInCommunityCredential).filter(LinkedInCommunityCredential.social_account_id == acct_id).delete(synchronize_session=False)
        db.query(SocialAccount).filter(SocialAccount.id == acct_id).delete(synchronize_session=False)
        db.commit()

