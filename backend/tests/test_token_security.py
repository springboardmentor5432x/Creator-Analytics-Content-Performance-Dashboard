from datetime import datetime, timedelta, timezone

import pytest
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.orm import Session

from app.config import Settings, settings
from app.models import CreatorProfile, OAuthCredential, SocialAccount, User
from app.oauth_storage import load_oauth_credential, save_oauth_credential
from app.routers.integrations import _new_state
from app.token_security import (
    TokenEncryptionConfigurationError,
    decrypt_token,
    encrypt_token,
    validate_encryption_key,
)


def test_token_encryption_round_trip_and_ciphertext_is_different():
    key = Fernet.generate_key().decode("ascii")
    plaintext = "sample-youtube-access-token"
    encrypted = encrypt_token(plaintext, key)
    assert encrypted != plaintext
    assert decrypt_token(encrypted, key) == plaintext


def test_encryption_rejects_empty_token():
    with pytest.raises(ValueError):
        encrypt_token("	", Fernet.generate_key().decode("ascii"))


def test_encryption_rejects_invalid_key():
    with pytest.raises(TokenEncryptionConfigurationError):
        encrypt_token("sample-token", "invalid-key")


def test_decryption_rejects_wrong_key():
    key = Fernet.generate_key().decode("ascii")
    wrong_key = Fernet.generate_key().decode("ascii")
    encrypted = encrypt_token("sample-token", key)
    with pytest.raises(InvalidToken):
        decrypt_token(encrypted, wrong_key)


@pytest.mark.parametrize("platform", ["Instagram", "Facebook"])
def test_meta_sync_maps_undecryptable_credentials_to_conflict(
    monkeypatch, platform
):
    from types import SimpleNamespace
    from unittest.mock import Mock

    from fastapi import HTTPException

    from app.routers import integrations

    db = Mock()
    monkeypatch.setattr(
        integrations,
        "_creator_profile",
        lambda *_args: SimpleNamespace(id=1),
    )

    def raise_invalid_token(*_args, **_kwargs):
        raise InvalidToken

    if platform == "Instagram":
        monkeypatch.setattr(
            integrations,
            "_instagram_connection",
            raise_invalid_token,
        )
        sync = integrations.sync_instagram
    else:
        db.query.return_value.filter_by.return_value.one_or_none.return_value = (
            SimpleNamespace(id=16)
        )
        monkeypatch.setattr(
            integrations,
            "load_oauth_credential",
            raise_invalid_token,
        )
        sync = integrations.sync_facebook

    with pytest.raises(HTTPException) as error:
        sync(16, db=db, user=SimpleNamespace())

    assert error.value.status_code == 409
    assert "OAUTH_TOKEN_ENCRYPTION_KEY" in error.value.detail
    db.rollback.assert_called_once_with()


def test_encryption_requires_a_configured_key():
    with pytest.raises(TokenEncryptionConfigurationError):
        encrypt_token("sample-token", "")


def test_settings_accepts_token_encryption_key_alias(monkeypatch):
    key = Fernet.generate_key().decode("ascii")
    monkeypatch.delenv("OAUTH_TOKEN_ENCRYPTION_KEY", raising=False)
    monkeypatch.setenv("TOKEN_ENCRYPTION_KEY", key)
    loaded = Settings(_env_file=None)
    assert loaded.oauth_token_encryption_key == key


def test_youtube_callback_persists_encrypted_tokens_and_sync_refreshes_on_401(
    test_engine, client, monkeypatch
):
    from app.routers import integrations as integrations_router

    key = Fernet.generate_key().decode("ascii")
    monkeypatch.setattr(settings, "oauth_token_encryption_key", key)
    monkeypatch.setattr(settings, "google_oauth_client_id", "yt-client")
    monkeypatch.setattr(settings, "google_oauth_client_secret", "yt-secret")
    validate_encryption_key()

    with Session(test_engine) as db:
        user = db.query(User).filter_by(email="demo@creatoriq.dev").one()
        user_id = user.id
        state = _new_state(db, user_id, "youtube")

    monkeypatch.setattr(
        integrations_router,
        "youtube_exchange_code",
        lambda code: {
            "access_token": "yt-initial-access",
            "refresh_token": "yt-refresh-secret",
            "expires_in": 3600,
            "token_type": "Bearer",
            "scope": "https://www.googleapis.com/auth/youtube.readonly",
        },
    )
    monkeypatch.setattr(
        integrations_router,
        "get_my_channel",
        lambda token: {
            "id": "UC-yt-callback-test",
            "snippet": {"customUrl": "@ytcallbacktest"},
            "statistics": {"subscriberCount": "42"},
        },
    )

    cb = client.get(
        f"/api/integrations/youtube/callback?code=auth-code&state={state}",
        follow_redirects=False,
    )
    assert cb.status_code == 303
    assert "integration=youtube_connected" in cb.headers["location"]

    with Session(test_engine) as db:
        profile = db.query(CreatorProfile).filter_by(user_id=user_id).one()
        account = (
            db.query(SocialAccount)
            .filter_by(creator_profile_id=profile.id, platform="YouTube", handle="@ytcallbacktest")
            .one()
        )
        raw_cred = db.query(OAuthCredential).filter_by(social_account_id=account.id).one()
        assert raw_cred.encrypted_access_token != "yt-initial-access"
        assert raw_cred.encrypted_refresh_token != "yt-refresh-secret"
        loaded = load_oauth_credential(db, social_account_id=account.id)
        assert loaded.access_token == "yt-initial-access"
        assert loaded.refresh_token == "yt-refresh-secret"
        account_id = account.id

    # Verify reactive 401 refresh preserves refresh_token when Google omits it.
    from app.youtube_service import YouTubeProviderError
    from tests.conftest import login

    creator_jwt = login(client, "demo@creatoriq.dev", "CreatorIQ@123")
    sync_tokens = []

    def fake_sync(db, acct, token):
        sync_tokens.append(token)
        if token == "yt-initial-access":
            raise YouTubeProviderError("expired", 401)
        return {"platform": "YouTube", "videos_synced": 0, "warnings": []}

    monkeypatch.setattr(integrations_router, "sync_youtube_account", fake_sync)
    monkeypatch.setattr(
        integrations_router,
        "youtube_refresh_token",
        lambda rt: {
            "access_token": "yt-refreshed-access",
            "expires_in": 3600,
            "token_type": "Bearer",
        },
    )

    sync_res = client.post(
        f"/api/integrations/youtube/sync/{account_id}",
        headers={"Authorization": f"Bearer {creator_jwt}"},
    )
    assert sync_res.status_code == 200, sync_res.text
    assert sync_tokens == ["yt-initial-access", "yt-refreshed-access"]

    with Session(test_engine) as db:
        reloaded = load_oauth_credential(db, social_account_id=account_id)
        assert reloaded.access_token == "yt-refreshed-access"
        assert reloaded.refresh_token == "yt-refresh-secret"
        db.query(OAuthCredential).filter_by(social_account_id=account_id).delete()
        db.query(SocialAccount).filter_by(id=account_id).delete()
        db.commit()


def test_youtube_upsert_reuses_own_fallback_channel_id_row_and_avoids_duplicates(
    test_engine, client, monkeypatch
):
    from app.routers import integrations as integrations_router

    key = Fernet.generate_key().decode("ascii")
    monkeypatch.setattr(settings, "oauth_token_encryption_key", key)
    monkeypatch.setattr(settings, "google_oauth_client_id", "yt-client")
    monkeypatch.setattr(settings, "google_oauth_client_secret", "yt-secret")

    with Session(test_engine) as db:
        other_user = User(
            email="other-yt-owner@creatoriq.dev",
            full_name="Other Creator",
            hashed_password="x",
            role="creator",
            is_active=True,
        )
        db.add(other_user)
        db.flush()
        other_profile = CreatorProfile(user_id=other_user.id, display_name="Other", niche="Tech")
        db.add(other_profile)
        db.flush()
        other_account = SocialAccount(
            creator_profile_id=other_profile.id,
            platform="YouTube",
            handle="@shared-yt-handle",
            followers_count=5,
            is_connected=True,
        )
        db.add(other_account)
        db.flush()

        demo_user = db.query(User).filter_by(email="demo@creatoriq.dev").one()
        demo_user_id = demo_user.id
        demo_profile = db.query(CreatorProfile).filter_by(user_id=demo_user_id).one()
        demo_profile_id = demo_profile.id
        fallback_row = SocialAccount(
            creator_profile_id=demo_profile_id,
            platform="YouTube",
            handle="UC-shared-channel-id",
            followers_count=0,
            is_connected=False,
        )
        db.add(fallback_row)
        db.commit()
        fallback_row_id = fallback_row.id
        other_account_id = other_account.id
        other_profile_id = other_profile.id
        other_user_id = other_user.id

    monkeypatch.setattr(
        integrations_router,
        "youtube_exchange_code",
        lambda code: {
            "access_token": f"yt-access-{code}",
            "refresh_token": "yt-refresh-token",
            "expires_in": 3600,
            "token_type": "Bearer",
        },
    )
    monkeypatch.setattr(
        integrations_router,
        "get_my_channel",
        lambda token: {
            "id": "UC-shared-channel-id",
            "snippet": {"customUrl": "@shared-yt-handle"},
            "statistics": {"subscriberCount": "19"},
        },
    )

    try:
        for code in ("first", "second"):
            with Session(test_engine) as db:
                state = _new_state(db, demo_user_id, "youtube")
            res = client.get(
                f"/api/integrations/youtube/callback?code={code}&state={state}",
                follow_redirects=False,
            )
            assert res.status_code == 303
            assert "integration=youtube_connected" in res.headers["location"]

        with Session(test_engine) as db:
            rows = (
                db.query(SocialAccount)
                .filter_by(
                    creator_profile_id=demo_profile_id,
                    platform="YouTube",
                    handle="UC-shared-channel-id",
                )
                .all()
            )
            assert len(rows) == 1
            assert rows[0].id == fallback_row_id
            assert rows[0].is_connected is True
            assert rows[0].followers_count == 19
            loaded = load_oauth_credential(db, social_account_id=fallback_row_id)
            assert loaded is not None
            assert loaded.access_token == "yt-access-second"
            assert loaded.refresh_token == "yt-refresh-token"

            # Syncing the fallback-handle account must not collide with the
            # other creator's active @shared-yt-handle row on customUrl update.
            from app import youtube_service
            from tests.conftest import login

            monkeypatch.setattr(
                youtube_service,
                "get_channel_by_id",
                lambda _token, _cid: {
                    "id": "UC-shared-channel-id",
                    "snippet": {"customUrl": "@shared-yt-handle"},
                    "statistics": {"subscriberCount": "25"},
                    "contentDetails": {"relatedPlaylists": {}},
                },
            )
            monkeypatch.setattr(
                youtube_service,
                "analytics_report",
                lambda _token, _params: {"columnHeaders": [], "rows": []},
            )

        creator_jwt = login(client, "demo@creatoriq.dev", "CreatorIQ@123")
        sync_res = client.post(
            f"/api/integrations/youtube/sync/{fallback_row_id}",
            headers={"Authorization": f"Bearer {creator_jwt}"},
        )
        assert sync_res.status_code == 200, sync_res.text
        assert sync_res.json()["handle"] == "UC-shared-channel-id"
        assert sync_res.json()["followers"] == 25
    finally:
        with Session(test_engine) as db:
            db.query(OAuthCredential).filter_by(social_account_id=fallback_row_id).delete()
            db.query(SocialAccount).filter_by(id=fallback_row_id).delete()
            db.query(SocialAccount).filter_by(id=other_account_id).delete()
            db.query(CreatorProfile).filter_by(id=other_profile_id).delete()
            db.query(User).filter_by(id=other_user_id).delete()
            db.commit()


def test_dashboard_excludes_disconnected_live_accounts_and_includes_reconnected(
    test_engine, client
):
    from datetime import date
    from app.models import ContentMetric, ContentPost
    from tests.conftest import login

    with Session(test_engine) as db:
        user = User(
            email="disconnect-dash@creatoriq.dev",
            full_name="Disconnect Test",
            hashed_password="x",
            role="creator",
            is_active=True,
        )
        db.add(user)
        db.flush()
        profile = CreatorProfile(user_id=user.id, display_name="Disconnect", niche="Tech")
        db.add(profile)
        db.flush()
        acct = SocialAccount(
            creator_profile_id=profile.id,
            platform="YouTube",
            handle="@disconnect-test",
            followers_count=500,
            is_connected=True,
            last_synced_at=datetime.now(timezone.utc),
        )
        db.add(acct)
        db.flush()
        post = ContentPost(
            social_account_id=acct.id,
            external_post_id="vid-disconnect-1",
            title="Live video",
            content_type="Video",
        )
        db.add(post)
        db.flush()
        db.add(ContentMetric(
            content_post_id=post.id,
            recorded_on=date.today(),
            views=100,
            metrics_available=["views"],
        ))
        db.commit()
        user_id = user.id
        profile_id = profile.id
        acct_id = acct.id

    from app.security import create_access_token
    token = create_access_token(user_id, 0)
    headers = {"Authorization": f"Bearer {token}"}

    try:
        s1 = client.get("/api/dashboard/summary?days=7", headers=headers).json()
        assert s1["followers"] == 500
        assert s1["platforms_count"] == 1
        assert s1["posts_count"] == 1

        del_res = client.delete(f"/api/integrations/accounts/{acct_id}", headers=headers)
        assert del_res.status_code == 200

        s2 = client.get("/api/dashboard/summary?days=7", headers=headers).json()
        assert s2["followers"] == 0
        assert s2["platforms_count"] == 0
        assert s2["posts_count"] == 0
        assert s2["data_source"] == "none"

        with Session(test_engine) as db:
            db.get(SocialAccount, acct_id).is_connected = True
            db.commit()

        s3 = client.get("/api/dashboard/summary?days=7", headers=headers).json()
        assert s3["followers"] == 500
        assert s3["platforms_count"] == 1
    finally:
        with Session(test_engine) as db:
            db.query(SocialAccount).filter_by(id=acct_id).delete()
            db.query(CreatorProfile).filter_by(id=profile_id).delete()
            db.query(User).filter_by(id=user_id).delete()
            db.commit()
