import os

# Must be set before the app is imported. Uses a throw-away PostgreSQL database.
os.environ.setdefault(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://postgres:Vsb%23Cse24@localhost:5432/creatoriq_test",
)
os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
os.environ["YOUTUBE_API_KEY"] = "test-key-not-real"
os.environ["JWT_SECRET_KEY"] = "test-secret-test-secret-test-secret-123"

SEED_PASSWORD_HASH = (
    "$argon2id$v=19$m=65536,t=3,p=4$DGb55eQvmegLEIWyLHl1mQ$lTKcJKgYush8fq1clRWPnuZNmadhz6kdWd7a/dlAE5U"
)

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.database import Base, engine
from app.main import app
from app.services.youtube import YouTubeClient, get_youtube_client

MRBEAST_ID = "UCX6OQ3DkcsbYNE6H8uQQuVA"
OTHER_ID = "UC" + "b" * 22
THIRD_ID = "UC" + "c" * 22


def _channel(cid, title, handle, subs=1000, hidden=False):
    return {
        "id": cid,
        "snippet": {"title": title, "customUrl": handle, "description": "desc",
                    "thumbnails": {"medium": {"url": f"https://img/{cid}.jpg"}}},
        "statistics": {"subscriberCount": str(subs), "hiddenSubscriberCount": hidden,
                       "viewCount": "5000000", "videoCount": "3"},
        "contentDetails": {"relatedPlaylists": {"uploads": "UU" + cid[2:]}},
    }


class FakeYouTube:
    """In-memory stand-in for the YouTube Data API v3 (HTTP level)."""

    def __init__(self):
        self.channels = {
            MRBEAST_ID: _channel(MRBEAST_ID, "MrBeast", "@MrBeast", 400_000_000),
            OTHER_ID: _channel(OTHER_ID, "MrBeast Gaming", "@MrBeastGaming", 40_000_000),
            THIRD_ID: _channel(THIRD_ID, "Hidden Subs", "@hidden", 0, hidden=True),
        }
        self.videos = {
            "UU" + MRBEAST_ID[2:]: [
                ("v1", "Big video", 1000, 90, 10),
                ("v2", "No likes video", 500, None, 5),
                ("v3", "Comments off", 200, 20, None),
            ],
            "UU" + THIRD_ID[2:]: [],
        }
        self.fail_with = None  # (status, reason, message)
        self.network_error = False
        self.requests = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.network_error:
            raise httpx.ConnectError("boom")
        if self.fail_with:
            status, reason, msg = self.fail_with
            return httpx.Response(status, json={"error": {"code": status, "message": msg,
                                                          "errors": [{"reason": reason}]}})
        p = dict(request.url.params)
        path = request.url.path.rsplit("/", 1)[-1]
        if path == "channels":
            if "id" in p:
                items = [self.channels[i] for i in p["id"].split(",") if i in self.channels]
            elif "forHandle" in p:
                h = p["forHandle"].lower()
                items = [c for c in self.channels.values()
                         if c["snippet"]["customUrl"].lower() == h]
            elif "forUsername" in p:
                items = []
            else:
                items = []
            return httpx.Response(200, json={"items": items})
        if path == "search":
            q = p["q"].lower()
            items = [{"id": {"channelId": c["id"]}} for c in self.channels.values()
                     if q in c["snippet"]["title"].lower()]
            return httpx.Response(200, json={"items": items})
        if path == "playlistItems":
            vids = self.videos.get(p["playlistId"], [])
            return httpx.Response(200, json={"items": [
                {"contentDetails": {"videoId": v[0]}} for v in vids]})
        if path == "videos":
            wanted = p["id"].split(",")
            allv = {v[0]: v for vs in self.videos.values() for v in vs}
            items = []
            for vid in wanted:
                if vid not in allv:
                    continue
                _, title, views, likes, comments = allv[vid]
                stats = {"viewCount": str(views)}
                if likes is not None:
                    stats["likeCount"] = str(likes)
                if comments is not None:
                    stats["commentCount"] = str(comments)
                items.append({"id": vid, "snippet": {
                    "title": title, "publishedAt": "2026-01-01T00:00:00Z",
                    "thumbnails": {"medium": {"url": f"https://img/{vid}.jpg"}}},
                    "statistics": stats})
            return httpx.Response(200, json={"items": items})
        return httpx.Response(404, json={})


@pytest.fixture(scope="session", autouse=True)
def _schema():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    # Seed the registered creator (user id=1) that agency flow tests rely on.
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, full_name, email, password_hash, role, is_active, "
                "bio, social_links, theme_preference, email_notifications, created_at) "
                "VALUES (1, 'string', 'user@example.com', :ph, 'creator', true, NULL, NULL, "
                "'system', true, now()) ON CONFLICT (id) DO NOTHING"
            ),
            {"ph": SEED_PASSWORD_HASH},
        )
        conn.execute(
            text(
                "INSERT INTO youtube_connections (id, user_id, channel_id, title, custom_url, "
                "description, thumbnail_url, uploads_playlist_id, subscriber_count, "
                "subscribers_hidden, view_count, video_count, connected_at, last_refreshed_at, "
                "last_refresh_error) "
                "VALUES (2, 1, 'UCk3JZr7eS3pg5AGEvBdEvFg', 'Village Cooking Channel', NULL, NULL, "
                "NULL, NULL, 31000000, false, NULL, NULL, now(), NULL, NULL) ON CONFLICT (id) DO NOTHING"
            )
        )
        # Sync ID sequences after explicit-id inserts.
        conn.execute(
            text("SELECT setval(pg_get_serial_sequence('users', 'id'), (SELECT MAX(id) FROM users))")
        )
        conn.execute(
            text(
                "SELECT setval(pg_get_serial_sequence('youtube_connections', 'id'), "
                "(SELECT MAX(id) FROM youtube_connections))"
            )
        )
        # Seed YouTube videos for connection id=2 so campaign/analytics metrics are real.
        conn.execute(
            text(
                "INSERT INTO youtube_videos (id, connection_id, video_id, title, thumbnail_url, "
                "published_at, view_count, like_count, comment_count, fetched_at) VALUES "
                "(53, 2, '9NdF4gOmG80', 'Chicken Potato Rolls', NULL, '2026-01-01T00:00:00Z', "
                "4788185, 59594, 1117, now()), "
                "(54, 2, 'ExPY9WzYRM8', 'Drumstick Mutton Curry', NULL, '2026-01-02T00:00:00Z', "
                "17211243, 116353, 2051, now()), "
                "(55, 2, 'esiJtNpOqBk', 'Mud Chicken', NULL, '2026-01-03T00:00:00Z', "
                "13144159, 93052, 1810, now()) ON CONFLICT DO NOTHING"
            )
        )
        conn.execute(
            text(
                "SELECT setval(pg_get_serial_sequence('youtube_videos', 'id'), "
                "(SELECT MAX(id) FROM youtube_videos))"
            )
        )
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(autouse=True)
def _clean_tables():
    with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            if table.name in ("users", "youtube_connections", "youtube_videos"):
                continue
            conn.execute(table.delete())
    yield


@pytest.fixture
def fake():
    return FakeYouTube()


@pytest.fixture
def client(fake):
    app.dependency_overrides[get_youtube_client] = lambda: YouTubeClient(
        transport=httpx.MockTransport(fake.handler)
    )
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def make_user(client, email, role="creator"):
    r = client.post("/api/auth/register", json={
        "full_name": "Test User", "email": email, "password": "Passw0rdTest", "role": role})
    if r.status_code != 201:
        assert r.status_code == 409, r.text
    r = client.post("/api/auth/login", data={"username": email, "password": "Passw0rdTest"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def user_a(client):
    auth = make_user(client, "a@example.com")
    client.delete("/api/social/youtube/disconnect", headers=auth)
    return auth


@pytest.fixture
def user_b(client):
    auth = make_user(client, "b@example.com")
    client.delete("/api/social/youtube/disconnect", headers=auth)
    return auth
