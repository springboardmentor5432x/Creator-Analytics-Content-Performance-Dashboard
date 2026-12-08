from datetime import date, timedelta

import pytest

from app.database import SessionLocal
from app.models import YouTubeSnapshot, YouTubeConnection, YouTubeVideo
from app.services import youtube_sync as sync
from app.services.youtube import YouTubeError, parse_channel_input
from tests.conftest import MRBEAST_ID, OTHER_ID, THIRD_ID, make_user

BASE = "/api/social/youtube"


# ---------- input parsing -------------------------------------------------
@pytest.mark.parametrize("raw,kind,value", [
    ("https://www.youtube.com/@MrBeast", "handle", "MrBeast"),
    ("youtube.com/@MrBeast/videos", "handle", "MrBeast"),
    ("@MrBeast", "handle", "MrBeast"),
    (f"https://www.youtube.com/channel/{MRBEAST_ID}", "id", MRBEAST_ID),
    (MRBEAST_ID, "id", MRBEAST_ID),
    ("https://www.youtube.com/user/PewDiePie", "username", "PewDiePie"),
    ("https://www.youtube.com/c/SomeName", "search", "SomeName"),
    ("MrBeast", "search", "MrBeast"),
])
def test_parse(raw, kind, value):
    ref = parse_channel_input(raw)
    assert (ref.kind, ref.value) == (kind, value)


@pytest.mark.parametrize("raw", ["", "   ", "https://youtu.be/abc", "https://www.youtube.com/watch?v=x",
                                 "https://www.youtube.com/channel/notanid", "https://www.youtube.com/"])
def test_parse_rejects(raw):
    with pytest.raises(YouTubeError) as e:
        parse_channel_input(raw)
    assert e.value.code == "invalid_input"


# ---------- auth ----------------------------------------------------------
@pytest.mark.parametrize("method,path", [("get", "/channel"), ("get", "/analytics"), ("get", "/videos"),
                                         ("post", "/refresh"), ("delete", "/disconnect"),
                                         ("post", "/connect")])
def test_requires_jwt(client, method, path):
    assert getattr(client, method)(BASE + path).status_code == 401


def test_non_creator_forbidden(client):
    h = make_user(client, "agency@example.com", "agency")
    assert client.get(BASE + "/channel", headers=h).status_code == 403


def test_existing_auth_still_works(client, user_a):
    r = client.get("/api/auth/me", headers=user_a)
    assert r.status_code == 200 and r.json()["email"] == "a@example.com"
    assert client.get("/api/users/profile", headers=user_a).status_code == 200


# ---------- connect / resolve ---------------------------------------------
@pytest.mark.parametrize("query", [
    "@MrBeast", "https://www.youtube.com/@MrBeast", MRBEAST_ID,
    f"https://www.youtube.com/channel/{MRBEAST_ID}",
])
def test_connect_by_handle_url_id(client, user_a, query):
    r = client.post(BASE + "/connect", json={"query": query}, headers=user_a)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "connected"
    assert body["channel"]["channel_id"] == MRBEAST_ID
    assert body["channel"]["subscriber_count"] == 400_000_000


def test_name_with_multiple_matches_returns_candidates_then_select(client, user_a):
    r = client.post(BASE + "/connect", json={"query": "MrBeast"}, headers=user_a)
    assert r.status_code == 200
    assert r.json()["status"] == "choose"
    assert {c["channel_id"] for c in r.json()["candidates"]} == {MRBEAST_ID, OTHER_ID}
    assert client.get(BASE + "/channel", headers=user_a).json()["connected"] is False  # nothing saved yet
    r = client.post(BASE + "/connect", json={"channel_id": OTHER_ID}, headers=user_a)
    assert r.json()["status"] == "connected" and r.json()["channel"]["title"] == "MrBeast Gaming"


def test_name_single_match_connects(client, user_a):
    r = client.post(BASE + "/connect", json={"query": "Hidden"}, headers=user_a)
    assert r.json()["status"] == "connected"


def test_unknown_channel_is_404_not_found(client, user_a):
    r = client.post(BASE + "/connect", json={"query": "@doesnotexist"}, headers=user_a)
    assert r.status_code == 404 and r.json()["code"] == "channel_not_found"


def test_connect_persists_in_postgres(client, user_a):
    client.post(BASE + "/connect", json={"query": "@MrBeast"}, headers=user_a)
    with SessionLocal() as db:
        conn = db.query(YouTubeConnection).one()
        assert conn.channel_id == MRBEAST_ID
        assert db.query(YouTubeVideo).filter_by(connection_id=conn.id).count() == 3
        assert db.query(YouTubeSnapshot).filter_by(connection_id=conn.id).count() == 1


def test_connect_twice_conflict(client, user_a):
    client.post(BASE + "/connect", json={"query": "@MrBeast"}, headers=user_a)
    r = client.post(BASE + "/connect", json={"query": "@MrBeast"}, headers=user_a)
    assert r.status_code == 409


# ---------- isolation -----------------------------------------------------
def test_users_only_see_own_channel(client, user_a, user_b):
    client.post(BASE + "/connect", json={"query": "@MrBeast"}, headers=user_a)
    assert client.get(BASE + "/channel", headers=user_b).json() == {"connected": False, "channel": None}
    assert client.get(BASE + "/analytics", headers=user_b).json()["connected"] is False
    assert client.get(BASE + "/videos", headers=user_b).status_code == 404
    assert client.post(BASE + "/refresh", headers=user_b).status_code == 404
    assert client.delete(BASE + "/disconnect", headers=user_b).status_code == 404
    assert client.get(BASE + "/channel", headers=user_a).json()["connected"] is True  # untouched


def test_same_channel_cannot_be_connected_by_two_users(client, user_a, user_b):
    client.post(BASE + "/connect", json={"query": "@MrBeast"}, headers=user_a)
    r = client.post(BASE + "/connect", json={"query": "@MrBeast"}, headers=user_b)
    assert r.status_code == 409 and "another CreatorIQ account" in r.json()["detail"]


# ---------- data: videos / analytics / missing metrics --------------------
def test_videos_and_missing_metrics(client, user_a):
    client.post(BASE + "/connect", json={"query": "@MrBeast"}, headers=user_a)
    r = client.get(BASE + "/videos?sort=views", headers=user_a).json()
    assert r["total"] == 3
    by = {v["video_id"]: v for v in r["items"]}
    assert by["v1"]["engagement_rate"] == 10.0  # (90+10)/1000*100
    assert by["v2"]["like_count"] is None and by["v2"]["engagement_rate"] is None
    assert by["v3"]["comment_count"] is None and by["v3"]["engagement_rate"] is None
    assert [v["video_id"] for v in r["items"]] == ["v1", "v2", "v3"]


def test_video_search_sort_paginate(client, user_a):
    client.post(BASE + "/connect", json={"query": "@MrBeast"}, headers=user_a)
    r = client.get(BASE + "/videos?q=likes", headers=user_a).json()
    assert [v["video_id"] for v in r["items"]] == ["v2"]
    r = client.get(BASE + "/videos?sort=engagement&page_size=1", headers=user_a).json()
    assert r["total"] == 3 and r["items"][0]["video_id"] == "v1"
    r = client.get(BASE + "/videos?sort=views&order=asc&page=2&page_size=2", headers=user_a).json()
    assert [v["video_id"] for v in r["items"]] == ["v1"]


def test_analytics_scope_and_totals(client, user_a):
    client.post(BASE + "/connect", json={"query": "@MrBeast"}, headers=user_a)
    a = client.get(BASE + "/analytics", headers=user_a).json()
    t = a["video_totals"]
    assert t["videos_counted"] == 3 and "not all-time" in t["scope"]
    assert t["views"] == 1700 and t["likes"] == 110 and t["comments"] == 15
    assert t["likes_videos_with_data"] == 2 and t["comments_videos_with_data"] == 2
    assert a["engagement"]["videos_included"] == 1 and a["engagement"]["average_rate"] == 10.0
    assert a["demographics"]["status"] == "authorization_required"
    assert a["growth"]["sufficient_data"] is False


def test_hidden_subscribers_are_null_not_zero(client, user_a):
    r = client.post(BASE + "/connect", json={"query": "@hidden"}, headers=user_a).json()
    assert r["channel"]["subscriber_count"] is None and r["channel"]["subscribers_hidden"] is True
    a = client.get(BASE + "/analytics", headers=user_a).json()
    assert a["video_totals"]["videos_counted"] == 0 and a["video_totals"]["likes"] is None


# ---------- refresh + snapshots -------------------------------------------
def test_refresh_updates_records_and_no_duplicate_snapshot_same_day(client, user_a, fake):
    client.post(BASE + "/connect", json={"query": "@MrBeast"}, headers=user_a)
    fake.channels[MRBEAST_ID]["statistics"]["subscriberCount"] = "401000000"
    fake.videos["UU" + MRBEAST_ID[2:]][0] = ("v1", "Big video (renamed)", 2000, 190, 10)
    r = client.post(BASE + "/refresh", headers=user_a)
    assert r.status_code == 200 and r.json()["channel"]["subscriber_count"] == 401_000_000
    v = client.get(BASE + "/videos?sort=views", headers=user_a).json()["items"][0]
    assert v["title"] == "Big video (renamed)" and v["view_count"] == 2000
    client.post(BASE + "/refresh", headers=user_a)
    with SessionLocal() as db:
        snaps = db.query(YouTubeSnapshot).all()
        assert len(snaps) == 1 and snaps[0].subscriber_count == 401_000_000
        assert db.query(YouTubeVideo).count() == 3  # upserted, not duplicated


def test_growth_after_second_day(client, user_a, fake, monkeypatch):
    client.post(BASE + "/connect", json={"query": "@MrBeast"}, headers=user_a)
    tomorrow = date.today() + timedelta(days=1)
    monkeypatch.setattr(sync, "utc_today", lambda: tomorrow)
    fake.channels[MRBEAST_ID]["statistics"]["subscriberCount"] = "400000500"
    client.post(BASE + "/refresh", headers=user_a)
    g = client.get(BASE + "/analytics", headers=user_a).json()
    assert len(g["snapshots"]) == 2
    assert g["growth"]["sufficient_data"] is True and g["growth"]["subscriber_change"] == 500


def test_removed_videos_are_dropped_on_refresh(client, user_a, fake):
    client.post(BASE + "/connect", json={"query": "@MrBeast"}, headers=user_a)
    fake.videos["UU" + MRBEAST_ID[2:]] = fake.videos["UU" + MRBEAST_ID[2:]][:1]
    client.post(BASE + "/refresh", headers=user_a)
    assert client.get(BASE + "/videos", headers=user_a).json()["total"] == 1


def test_disconnect_removes_everything(client, user_a):
    client.post(BASE + "/connect", json={"query": "@MrBeast"}, headers=user_a)
    assert client.delete(BASE + "/disconnect", headers=user_a).json() == {"disconnected": True}
    with SessionLocal() as db:
        assert db.query(YouTubeConnection).count() == 0
        assert db.query(YouTubeVideo).count() == 0
        assert db.query(YouTubeSnapshot).count() == 0
    assert client.get(BASE + "/channel", headers=user_a).json()["connected"] is False


def test_snapshot_job_updates_all_without_duplicates(client, user_a, user_b, fake):
    from app import snapshot_job
    from app.services.youtube import YouTubeClient
    import httpx
    client.post(BASE + "/connect", json={"query": "@MrBeast"}, headers=user_a)
    client.post(BASE + "/connect", json={"query": "@hidden"}, headers=user_b)
    yt = YouTubeClient(transport=httpx.MockTransport(fake.handler))
    assert snapshot_job.run(yt) == {"updated": 2, "failed": 0}
    assert snapshot_job.run(yt) == {"updated": 2, "failed": 0}
    with SessionLocal() as db:
        assert db.query(YouTubeSnapshot).count() == 2


# ---------- error handling ------------------------------------------------
@pytest.mark.parametrize("failure,status,code", [
    ((403, "quotaExceeded", "quota"), 429, "quota_exceeded"),
    ((400, "keyInvalid", "API key not valid. Please pass a valid API key."), 503, "invalid_api_key"),
    ((403, "accessNotConfigured", "API not enabled"), 503, "api_not_enabled"),
    ((403, "forbidden", "referer blocked"), 503, "api_key_restricted"),
    ((500, "backendError", "oops"), 502, "upstream_error"),
])
def test_upstream_errors_are_specific(client, user_a, fake, failure, status, code):
    fake.fail_with = failure
    r = client.post(BASE + "/connect", json={"query": "@MrBeast"}, headers=user_a)
    assert r.status_code == status and r.json()["code"] == code
    assert "not found" not in r.json()["detail"].lower()
    assert "test-key-not-real" not in r.text


def test_network_failure(client, user_a, fake):
    fake.network_error = True
    r = client.post(BASE + "/connect", json={"query": "@MrBeast"}, headers=user_a)
    assert r.status_code == 503 and r.json()["code"] == "network_error"


def test_missing_api_key(client, user_a, monkeypatch):
    from app.main import app
    from app.services.youtube import YouTubeClient, get_youtube_client
    app.dependency_overrides[get_youtube_client] = lambda: YouTubeClient(api_key="")
    r = client.post(BASE + "/connect", json={"query": "@MrBeast"}, headers=user_a)
    assert r.status_code == 503 and r.json()["code"] == "not_configured"


def test_api_key_sent_in_header_not_url(client, user_a, fake):
    client.post(BASE + "/connect", json={"query": "@MrBeast"}, headers=user_a)
    assert fake.requests
    for req in fake.requests:
        assert "key=" not in str(req.url) and "test-key-not-real" not in str(req.url)
        assert req.headers["x-goog-api-key"] == "test-key-not-real"


def test_refresh_failure_records_error_and_keeps_data(client, user_a, fake):
    client.post(BASE + "/connect", json={"query": "@MrBeast"}, headers=user_a)
    fake.fail_with = (403, "quotaExceeded", "quota")
    r = client.post(BASE + "/refresh", headers=user_a)
    assert r.status_code == 429
    ch = client.get(BASE + "/channel", headers=user_a).json()["channel"]
    assert "quota" in ch["last_refresh_error"].lower()
    assert client.get(BASE + "/videos", headers=user_a).json()["total"] == 3
    fake.fail_with = None
    client.post(BASE + "/refresh", headers=user_a)
    assert client.get(BASE + "/channel", headers=user_a).json()["channel"]["last_refresh_error"] is None


def test_engagement_formula():
    assert sync.engagement_rate(1000, 90, 10) == 10.0
    assert sync.engagement_rate(0, 1, 1) is None
    assert sync.engagement_rate(None, 1, 1) is None
    assert sync.engagement_rate(100, None, 1) is None
    assert sync.engagement_rate(100, 1, None) is None
    assert sync.engagement_rate(100, 0, 0) == 0.0
