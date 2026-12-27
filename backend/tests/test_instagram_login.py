from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import pytest
from cryptography.fernet import Fernet
from sqlalchemy.orm import Session

from app import instagram_service
from app.config import settings
from app.models import (
    AccountMetric,
    AudienceInsight,
    ContentMetric,
    ContentPost,
    ContentSnapshot,
    CreatorProfile,
    OAuthCredential,
    SocialAccount,
    User,
)
from app.oauth_storage import load_oauth_credential, save_oauth_credential
from app.routers import integrations


def _configure(monkeypatch):
    monkeypatch.setattr(settings, "meta_oauth_client_id", "2259234371304320")
    monkeypatch.setattr(settings, "meta_oauth_client_secret", "meta-app-secret")
    monkeypatch.setattr(
        settings,
        "instagram_api_config_id",
        instagram_service.INSTAGRAM_UNIFIED_LOGIN_CONFIG_ID,
    )
    monkeypatch.setattr(settings, "instagram_login_token_type", "system_user")
    monkeypatch.setattr(
        settings,
        "instagram_business_system_user_id",
        "61597175600672",
    )
    monkeypatch.setattr(settings, "instagram_expected_username", "")
    monkeypatch.setattr(
        settings,
        "instagram_redirect_uri",
        "https://parsley-washhouse-tasting.ngrok-free.dev/"
        "api/integrations/instagram/callback",
    )
    monkeypatch.setattr(
        settings,
        "facebook_oauth_authorize_url",
        "https://www.facebook.com",
    )
    monkeypatch.setattr(
        settings,
        "facebook_graph_api_base_url",
        "https://graph.facebook.com",
    )
    monkeypatch.setattr(settings, "meta_graph_api_version", "v26.0")


def _debug_token_payload(
    *,
    app_id="2259234371304320",
    is_valid=True,
    token_type="SYSTEM_USER",
    expires_at=0,
    scopes=None,
    user_id=None,
):
    data = {
        "is_valid": is_valid,
        "app_id": app_id,
        "type": token_type,
        "data_access_expires_at": 1,
        "scopes": scopes or ["instagram_basic", "instagram_manage_insights"],
    }
    if user_id is not None:
        data["user_id"] = user_id
    if expires_at is not None:
        data["expires_at"] = expires_at
    return {"data": data}


def test_authorization_url_uses_selected_unified_login_configuration(
    monkeypatch,
):
    _configure(monkeypatch)

    parsed = urlparse(
        instagram_service.build_authorization_url("csrf-state")
    )
    params = parse_qs(parsed.query)

    assert parsed.scheme == "https"
    assert parsed.netloc == "www.facebook.com"
    assert parsed.path == "/v26.0/dialog/oauth"
    assert params["client_id"] == ["2259234371304320"]
    assert params["config_id"] == ["28840514288982833"]
    assert params["redirect_uri"] == [settings.instagram_redirect_uri]
    assert params["response_type"] == ["code"]
    assert params["override_default_response_type"] == ["true"]
    assert params["state"] == ["csrf-state"]
    assert "scope" not in params
    assert "catalog_management" not in instagram_service.INSTAGRAM_PERMISSIONS


@pytest.mark.parametrize(
    ("config_id", "token_type"),
    [
        ("1156881000165967", "system_user"),
        ("28840514288982833", "user"),
    ],
)
def test_authorization_rejects_non_selected_configuration(
    monkeypatch,
    config_id,
    token_type,
):
    _configure(monkeypatch)
    monkeypatch.setattr(settings, "instagram_api_config_id", config_id)
    monkeypatch.setattr(settings, "instagram_login_token_type", token_type)

    with pytest.raises(instagram_service.InstagramProviderError):
        instagram_service.build_authorization_url("csrf-state")


def test_code_exchange_uses_meta_endpoint_once_for_suat(monkeypatch):
    _configure(monkeypatch)
    calls = []

    def fake_request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        return {
            "access_token": "system-user-token",
            "token_type": "bearer",
        }

    monkeypatch.setattr(instagram_service, "_request", fake_request)
    token = instagram_service.exchange_authorization_code("single-use-code")

    assert token["access_token"] == "system-user-token"
    assert len(calls) == 1
    assert calls[0][0:2] == (
        "GET",
        "https://graph.facebook.com/v26.0/oauth/access_token",
    )
    assert calls[0][2]["params"] == {
        "client_id": "2259234371304320",
        "client_secret": "meta-app-secret",
        "redirect_uri": settings.instagram_redirect_uri,
        "code": "single-use-code",
    }


def test_suat_validation_uses_debug_type_and_explicit_never_expiry(
    monkeypatch,
    caplog,
):
    _configure(monkeypatch)
    caplog.set_level("INFO", logger=instagram_service.__name__)
    seen = {}

    def fake_request(method, url, **kwargs):
        seen.update(method=method, url=url, params=kwargs["params"])
        return _debug_token_payload()

    monkeypatch.setattr(instagram_service, "_request", fake_request)
    validated = instagram_service.validate_system_user_token(
        {"access_token": "must-not-appear-in-logs"}
    )

    assert validated.token_type == "SYSTEM_USER"
    assert validated.expires_at is None
    assert set(validated.scopes) == {
        "instagram_basic",
        "instagram_manage_insights",
    }
    assert seen["method"] == "GET"
    assert seen["url"] == "https://graph.facebook.com/v26.0/debug_token"
    assert seen["params"] == {
        "input_token": "must-not-appear-in-logs",
        "access_token": "2259234371304320|meta-app-secret",
    }
    assert "actual_type=SYSTEM_USER" in caplog.text
    assert "expires_at_zero=True" in caplog.text
    assert "must-not-appear-in-logs" not in caplog.text
    assert "meta-app-secret" not in caplog.text


def test_suat_validation_preserves_debug_token_user_id(monkeypatch):
    _configure(monkeypatch)
    monkeypatch.setattr(
        instagram_service,
        "_request",
        lambda *args, **kwargs: _debug_token_payload(
            user_id="1000123456789",
        ),
    )

    validated = instagram_service.validate_system_user_token(
        {"access_token": "system-user-token"}
    )

    assert validated.user_id == "1000123456789"


def test_suat_validation_uses_finite_provider_expiration_when_returned(
    monkeypatch,
):
    _configure(monkeypatch)
    expires_at = int(
        (datetime.now(timezone.utc) + timedelta(days=30)).timestamp()
    )
    monkeypatch.setattr(
        instagram_service,
        "_request",
        lambda *args, **kwargs: _debug_token_payload(
            expires_at=expires_at,
        ),
    )

    validated = instagram_service.validate_system_user_token(
        {"access_token": "system-user-token"}
    )

    assert validated.expires_at == datetime.fromtimestamp(
        expires_at,
        timezone.utc,
    )


@pytest.mark.parametrize(
    ("payload", "message", "status_code"),
    [
        (_debug_token_payload(is_valid=False), "invalid", 401),
        (_debug_token_payload(app_id="other-app"), "app_id", 403),
        (_debug_token_payload(token_type="USER"), "expected SYSTEM_USER", 403),
        (
            _debug_token_payload(scopes=["public_profile"]),
            "instagram_basic",
            403,
        ),
        (
            _debug_token_payload(expires_at=None),
            "did not provide expires_at",
            502,
        ),
        (
            _debug_token_payload(expires_at="unknown"),
            "invalid expires_at",
            502,
        ),
    ],
)
def test_suat_validation_rejects_unverified_token_facts(
    monkeypatch,
    payload,
    message,
    status_code,
):
    _configure(monkeypatch)
    monkeypatch.setattr(
        instagram_service,
        "_request",
        lambda *args, **kwargs: payload,
    )

    with pytest.raises(
        instagram_service.InstagramProviderError,
        match=message,
    ) as exc_info:
        instagram_service.validate_system_user_token(
            {"access_token": "system-user-token"}
        )

    assert exc_info.value.status_code == status_code


def test_missing_access_token_cannot_be_validated(monkeypatch):
    _configure(monkeypatch)
    with pytest.raises(
        instagram_service.InstagramProviderError,
        match="requires an access token",
    ):
        instagram_service.validate_system_user_token({})


def test_meta_response_diagnostics_log_shape_without_values(caplog):
    caplog.set_level("INFO", logger=instagram_service.__name__)
    payload = {
        "access_token": "must-not-appear-in-logs",
        "token_type": "bearer",
        "expires_in": "3600",
    }

    instagram_service._log_meta_response_shape(
        "token exchange",
        200,
        payload,
    )

    assert "HTTP 200" in caplog.text
    assert "access_token_present=True" in caplog.text
    assert "expires_in_present=True" in caplog.text
    assert "expires_in_valid=True" in caplog.text
    assert "must-not-appear-in-logs" not in caplog.text


def test_client_business_id_uses_unified_login_me_field(monkeypatch):
    _configure(monkeypatch)
    seen = {}

    def fake_graph_get(path, access_token, params=None, **kwargs):
        seen.update(path=path, access_token=access_token, params=params)
        return {"client_business_id": "business-123"}

    monkeypatch.setattr(instagram_service, "graph_get", fake_graph_get)

    assert instagram_service.get_client_business_id("system-user-token") == (
        "business-123"
    )
    assert seen == {
        "path": "me",
        "access_token": "system-user-token",
        "params": {"fields": "client_business_id"},
    }


def test_api_visible_system_user_id_can_differ_from_business_manager_id(
    monkeypatch,
    caplog,
):
    _configure(monkeypatch)
    caplog.set_level("INFO", logger=instagram_service.__name__)
    seen = {}

    def fake_graph_get(path, access_token, params=None, **kwargs):
        seen.update(path=path, access_token=access_token, params=params)
        return {"id": "1000123456789"}

    monkeypatch.setattr(instagram_service, "graph_get", fake_graph_get)

    assert instagram_service.get_system_user_id(
        "system-user-token",
        "1000123456789",
    ) == (
        "1000123456789"
    )
    assert seen == {
        "path": "me",
        "access_token": "system-user-token",
        "params": {"fields": "id"},
    }
    assert "configured_business_manager_id=61597175600672" in caplog.text
    assert "api_visible_id=1000123456789" in caplog.text
    assert "debug_token_user_id=1000123456789" in caplog.text
    assert "api_matches_debug_token_user_id=True" in caplog.text
    assert "business_manager_id_matches_api_visible_id=False" in caplog.text


def test_api_visible_id_is_used_when_debug_user_id_differs(
    monkeypatch,
    caplog,
):
    _configure(monkeypatch)
    caplog.set_level("INFO", logger=instagram_service.__name__)
    monkeypatch.setattr(
        instagram_service,
        "graph_get",
        lambda *args, **kwargs: {"id": "1000123456789"},
    )

    assert instagram_service.get_system_user_id(
        "system-user-token",
        "1000098765432",
    ) == "1000123456789"
    assert "api_matches_debug_token_user_id=False" in caplog.text


def test_assigned_instagram_assets_preserve_ids_and_roles(monkeypatch):
    _configure(monkeypatch)
    calls = []

    def fake_graph_get(path, access_token, params=None, **kwargs):
        calls.append((path, access_token, params))
        return {
            "data": [
                {
                    "id": "17841400000000001",
                    "username": "creator_one",
                    "permitted_roles": ["MANAGE", "CREATE_CONTENT"],
                },
                {
                    "id": "17841400000000002",
                    "username": "creator_two",
                    "permitted_roles": ["MANAGE"],
                },
            ]
        }

    monkeypatch.setattr(instagram_service, "graph_get", fake_graph_get)

    accounts = instagram_service.list_assigned_instagram_accounts(
        "system-user-token",
        "1000123456789",
    )

    assert accounts == [
        {
            "id": "17841400000000001",
            "username": "creator_one",
            "permitted_roles": ["CREATE_CONTENT", "MANAGE"],
        },
        {
            "id": "17841400000000002",
            "username": "creator_two",
            "permitted_roles": ["MANAGE"],
        },
    ]
    assert calls == [
        (
            "1000123456789/assigned_instagram_accounts",
            "system-user-token",
            {
                "fields": "id,username,permitted_roles",
                "limit": 100,
            },
        )
    ]


def test_empty_assigned_instagram_assets_are_handled(monkeypatch):
    _configure(monkeypatch)
    calls = []

    def fake_graph_get(path, access_token, params=None, **kwargs):
        calls.append(path)
        return {"data": []}

    monkeypatch.setattr(instagram_service, "graph_get", fake_graph_get)

    assert instagram_service.list_assigned_instagram_accounts(
        "system-user-token",
        "1000123456789",
    ) == []
    assert calls == ["1000123456789/assigned_instagram_accounts"]


def test_assigned_asset_without_roles_fails_explicitly(monkeypatch):
    _configure(monkeypatch)
    monkeypatch.setattr(
        instagram_service,
        "graph_get",
        lambda *args, **kwargs: {
            "data": [
                {
                    "id": "17841400000000001",
                    "username": "creator_test",
                }
            ]
        },
    )

    with pytest.raises(
        instagram_service.InstagramProviderError,
        match="did not return permitted_roles",
    ):
        instagram_service.list_assigned_instagram_accounts(
            "system-user-token",
            "1000123456789",
        )


def test_profile_uses_instagram_id_on_graph_facebook_host(monkeypatch):
    _configure(monkeypatch)
    seen = {}

    def fake_graph_get(path, access_token, params=None):
        seen.update(path=path, access_token=access_token, params=params)
        return {
            "id": "17841400000000001",
            "username": "creator_test",
            "followers_count": 123,
            "follows_count": 45,
            "media_count": 67,
        }

    monkeypatch.setattr(instagram_service, "graph_get", fake_graph_get)

    profile = instagram_service.get_profile(
        "system-user-token",
        "17841400000000001",
    )

    assert profile["id"] == "17841400000000001"
    assert seen["path"] == "17841400000000001"
    assert seen["access_token"] == "system-user-token"
    assert seen["params"]["fields"] == instagram_service.INSTAGRAM_PROFILE_FIELDS
    assert "account_type" not in seen["params"]["fields"]


def test_media_pagination_uses_facebook_graph_and_current_token(monkeypatch):
    _configure(monkeypatch)
    seen = {}

    def fake_graph_get(path, access_token, params=None):
        seen["first_path"] = path
        seen["first_params"] = params
        return {
            "data": [{"id": "media-1"}],
            "paging": {
                "next": (
                    "https://graph.facebook.com/v26.0/"
                    "17841400000000001/media?after=cursor-2"
                    "&access_token=must-not-be-reused"
                )
            },
        }

    def fake_request(method, url, **kwargs):
        seen["next_method"] = method
        seen["next_url"] = url
        seen["next_params"] = kwargs["params"]
        return {"data": [{"id": "media-2"}]}

    monkeypatch.setattr(instagram_service, "graph_get", fake_graph_get)
    monkeypatch.setattr(instagram_service, "_request", fake_request)

    items, truncated = instagram_service.list_media(
        "17841400000000001",
        "current-system-user-token",
    )

    assert [item["id"] for item in items] == ["media-1", "media-2"]
    assert truncated is False
    assert seen["first_path"] == "17841400000000001/media"
    assert seen["first_params"]["fields"] == instagram_service.INSTAGRAM_MEDIA_FIELDS
    assert seen["next_method"] == "GET"
    assert seen["next_url"] == (
        "https://graph.facebook.com/v26.0/17841400000000001/media"
    )
    assert seen["next_params"] == {
        "after": "cursor-2",
        "access_token": "current-system-user-token",
    }


def test_comments_and_reply_use_meta_comment_endpoints(monkeypatch):
    _configure(monkeypatch)
    graph_calls = []
    post_calls = []

    def fake_graph_get(path, access_token, params=None):
        graph_calls.append((path, access_token, params))
        if path == "ig-media-1/comments":
            return {
                "data": [{"id": "ig-comment-1", "text": "Great post"}]
            }
        return {
            "id": "ig-comment-1",
            "media": {"id": "ig-media-1"},
        }

    def fake_graph_post(path, access_token, data, **kwargs):
        post_calls.append((path, access_token, data))
        return {"id": "ig-reply-1"}

    monkeypatch.setattr(instagram_service, "graph_get", fake_graph_get)
    monkeypatch.setattr(instagram_service, "graph_post", fake_graph_post)

    comments, truncated = instagram_service.list_media_comments(
        "ig-media-1",
        "system-user-token",
    )
    reply = instagram_service.reply_to_comment(
        "ig-media-1",
        "ig-comment-1",
        "system-user-token",
        "Thank you!",
    )

    assert comments == [{"id": "ig-comment-1", "text": "Great post"}]
    assert truncated is False
    assert graph_calls[0] == (
        "ig-media-1/comments",
        "system-user-token",
        {
            "fields": "id,text,username,timestamp,like_count",
            "limit": 50,
        },
    )
    assert graph_calls[1] == (
        "ig-comment-1",
        "system-user-token",
        {"fields": "id,media{id}"},
    )
    assert post_calls == [
        (
            "ig-comment-1/replies",
            "system-user-token",
            {"message": "Thank you!"},
        )
    ]
    assert reply == {"id": "ig-reply-1"}


def test_reply_rejects_comment_from_different_media(monkeypatch):
    _configure(monkeypatch)
    monkeypatch.setattr(
        instagram_service,
        "graph_get",
        lambda *args, **kwargs: {
            "id": "ig-comment-1",
            "media": {"id": "another-media"},
        },
    )
    monkeypatch.setattr(
        instagram_service,
        "graph_post",
        lambda *args, **kwargs: pytest.fail(
            "Must not reply to a comment from another media item."
        ),
    )

    with pytest.raises(
        instagram_service.InstagramProviderError,
        match="does not belong",
    ):
        instagram_service.reply_to_comment(
            "ig-media-1",
            "ig-comment-1",
            "system-user-token",
            "Not authorized",
        )


def test_photo_publishing_uses_container_then_publish(monkeypatch):
    _configure(monkeypatch)
    calls = []

    def fake_graph_post(path, access_token, data, **kwargs):
        calls.append((path, access_token, data))
        if path.endswith("/media"):
            return {"id": "ig-container-1"}
        return {"id": "ig-published-media-1"}

    monkeypatch.setattr(instagram_service, "graph_post", fake_graph_post)

    published = instagram_service.publish_photo(
        "ig-user-1",
        "system-user-token",
        "https://cdn.example.test/photo.jpg",
        "Caption",
    )

    assert calls == [
        (
            "ig-user-1/media",
            "system-user-token",
            {
                "image_url": "https://cdn.example.test/photo.jpg",
                "caption": "Caption",
            },
        ),
        (
            "ig-user-1/media_publish",
            "system-user-token",
            {"creation_id": "ig-container-1"},
        ),
    ]
    assert published == {
        "container_id": "ig-container-1",
        "media_id": "ig-published-media-1",
    }


def test_photo_publishing_rejects_non_https_or_credential_urls(monkeypatch):
    _configure(monkeypatch)
    monkeypatch.setattr(
        instagram_service,
        "graph_post",
        lambda *args, **kwargs: pytest.fail(
            "Invalid image URL must not be sent to Meta."
        ),
    )
    for image_url in (
        "http://cdn.example.test/photo.jpg",
        "https://user:password@cdn.example.test/photo.jpg",
    ):
        with pytest.raises(
            instagram_service.InstagramProviderError,
            match="public HTTPS",
        ):
            instagram_service.publish_photo(
                "ig-user-1",
                "system-user-token",
                image_url,
            )


@pytest.mark.parametrize(
    "scope",
    ["instagram_manage_comments", "instagram_content_publish"],
)
def test_optional_instagram_features_require_granted_scope(scope):
    with pytest.raises(integrations.HTTPException) as exc_info:
        integrations._require_instagram_scope(
            SimpleNamespace(scopes=("instagram_basic",)),
            scope,
        )

    assert exc_info.value.status_code == 403
    assert scope in exc_info.value.detail


def _install_callback_mocks(monkeypatch, *, asset_ids=None):
    assets = asset_ids or [
        {
            "id": "17841400000000001",
            "username": "oauth_sync_test",
            "permitted_roles": ["MANAGE", "CREATE_CONTENT"],
        }
    ]
    monkeypatch.setattr(
        integrations,
        "instagram_exchange_code",
        lambda _code: {
            "access_token": "new-system-user-token",
            "token_type": "bearer",
        },
    )
    monkeypatch.setattr(
        integrations,
        "instagram_validate_token",
        lambda _data: instagram_service.ValidatedInstagramToken(
            token_type="SYSTEM_USER",
            scopes=(
                "instagram_basic",
                "instagram_manage_insights",
                "instagram_manage_comments",
                "instagram_content_publish",
            ),
            expires_at=None,
            user_id="1000123456789",
        ),
    )
    monkeypatch.setattr(
        integrations,
        "instagram_get_client_business_id",
        lambda _token: "client-business-123",
    )
    monkeypatch.setattr(
        integrations,
        "instagram_get_system_user_id",
        lambda _token, debug_user_id: debug_user_id,
    )

    def list_assigned_accounts(_token, system_user_id):
        assert system_user_id == "1000123456789"
        return assets

    monkeypatch.setattr(
        integrations,
        "instagram_list_assigned_accounts",
        list_assigned_accounts,
    )

    def get_profile(_token, instagram_user_id):
        asset = next(row for row in assets if row["id"] == instagram_user_id)
        return {
            "id": instagram_user_id,
            "username": asset["username"],
            "followers_count": 145,
            "follows_count": 31,
            "media_count": 1,
        }

    monkeypatch.setattr(integrations, "instagram_get_profile", get_profile)


def test_callback_persists_multiple_assigned_assets_and_syncs(
    client,
    creator_token,
    test_engine,
    monkeypatch,
):
    _configure(monkeypatch)
    monkeypatch.setattr(
        settings,
        "oauth_token_encryption_key",
        Fernet.generate_key().decode(),
    )
    monkeypatch.setattr(integrations, "validate_encryption_key", lambda: None)
    assets = [
        {
            "id": "17841400000000001",
            "username": "oauth_sync_test",
            "permitted_roles": ["MANAGE", "CREATE_CONTENT"],
        },
        {
            "id": "17841400000000002",
            "username": "second_creator",
            "permitted_roles": ["MANAGE"],
        },
    ]
    _install_callback_mocks(monkeypatch, asset_ids=assets)
    headers = {"Authorization": f"Bearer {creator_token}"}

    connect = client.get(
        "/api/integrations/instagram/connect",
        headers=headers,
    )
    assert connect.status_code == 200
    auth_params = parse_qs(urlparse(connect.json()["authorization_url"]).query)
    assert auth_params["config_id"] == ["28840514288982833"]
    assert auth_params["override_default_response_type"] == ["true"]
    assert "scope" not in auth_params

    callback = client.get(
        "/api/integrations/instagram/callback",
        params={
            "code": "single-use-code",
            "state": auth_params["state"][0],
        },
        follow_redirects=False,
    )
    assert callback.status_code == 303
    assert "instagram_connected" in callback.headers["location"]

    with Session(test_engine) as db:
        accounts = (
            db.query(SocialAccount)
            .filter(
                SocialAccount.platform == "Instagram",
                SocialAccount.handle.in_(
                    ["@oauth_sync_test", "@second_creator"]
                ),
            )
            .order_by(SocialAccount.handle)
            .all()
        )
        assert len(accounts) == 2
        account_ids = [account.id for account in accounts]
        for account in accounts:
            credential = load_oauth_credential(
                db,
                social_account_id=account.id,
            )
            assert credential.provider_account_id in {
                "17841400000000001",
                "17841400000000002",
            }
            assert credential.access_token == "new-system-user-token"
            assert credential.token_type == "SYSTEM_USER"
            assert credential.expires_at is None
            assert credential.provider_metadata == {
                "config_id": "28840514288982833",
                "client_business_id": "client-business-123",
                "permitted_roles": (
                    ["MANAGE", "CREATE_CONTENT"]
                    if credential.provider_account_id == "17841400000000001"
                    else ["MANAGE"]
                ),
                "expiration_policy": "never",
            }
            stored = (
                db.query(OAuthCredential)
                .filter_by(social_account_id=account.id)
                .one()
            )
            assert stored.encrypted_access_token != "new-system-user-token"

    expected_token = "new-system-user-token"
    seen_requests = []

    def fake_graph_request(method, url, **kwargs):
        params = kwargs.get("params") or {}
        seen_requests.append((method, url, params))
        assert params["access_token"] == expected_token
        if url.endswith("/v26.0/17841400000000001"):
            return {
                "id": "17841400000000001",
                "username": "oauth_sync_test",
                "followers_count": 145,
                "follows_count": 31,
                "media_count": 1,
            }
        if url.endswith("/v26.0/17841400000000001/media"):
            return {
                "data": [
                    {
                        "id": "17841400000000099",
                        "media_type": "VIDEO",
                        "media_product_type": "REELS",
                        "caption": "First post",
                        "permalink": "https://www.instagram.com/reel/example/",
                        "timestamp": "2026-11-20T12:00:00+00:00",
                        "like_count": 20,
                        "comments_count": 3,
                    }
                ]
            }
        if url.endswith("/v26.0/17841400000000099/insights"):
            return {
                "data": [
                    {"name": "reach", "values": [{"value": 500}]},
                    {"name": "saved", "values": [{"value": 12}]},
                    {"name": "shares", "values": [{"value": 4}]},
                    {"name": "views", "values": [{"value": 800}]},
                ]
            }
        raise AssertionError(f"Unexpected Instagram endpoint: {url}")

    monkeypatch.setattr(instagram_service, "_request", fake_graph_request)
    sync = client.post(
        f"/api/integrations/instagram/sync/{account_ids[0]}",
        headers=headers,
    )
    assert sync.status_code == 200, sync.text
    assert sync.json()["provider_account_id"] == "17841400000000001"
    assert sync.json()["posts_synced"] == 1
    assert sync.json()["auth_method"] == "instagram_api_unified_login"
    assert all(
        url.startswith("https://graph.facebook.com/v26.0/")
        for _, url, _ in seen_requests
    )

    monkeypatch.setattr(
        integrations,
        "instagram_list_media_comments",
        lambda _media_id, _token: (
            [{"id": "17841400000000101", "text": "Real comment"}],
            False,
        ),
    )
    comments = client.get(
        f"/api/integrations/instagram/accounts/{account_ids[0]}/"
        "media/17841400000000099/comments",
        headers=headers,
    )
    assert comments.status_code == 200
    assert comments.json()["comments"] == [
        {"id": "17841400000000101", "text": "Real comment"}
    ]

    monkeypatch.setattr(
        integrations,
        "instagram_reply_to_comment",
        lambda *args: {"id": "reply-1"},
    )
    reply = client.post(
        f"/api/integrations/instagram/accounts/{account_ids[0]}/"
        "media/17841400000000099/comments/17841400000000101/replies",
        headers=headers,
        json={"message": "Thanks!"},
    )
    assert reply.status_code == 200
    assert reply.json()["reply"] == {"id": "reply-1"}

    monkeypatch.setattr(
        integrations,
        "instagram_publish_photo",
        lambda *args: {
            "container_id": "container-1",
            "media_id": "published-1",
        },
    )
    published = client.post(
        f"/api/integrations/instagram/accounts/{account_ids[0]}/"
        "publish/photo",
        headers=headers,
        json={
            "image_url": "https://cdn.example.test/photo.jpg",
            "caption": "Test post",
        },
    )
    assert published.status_code == 200
    assert published.json()["media_id"] == "published-1"

    with Session(test_engine) as db:
        post = (
            db.query(ContentPost)
            .filter_by(external_post_id="17841400000000099")
            .one()
        )
        snapshot = (
            db.query(ContentSnapshot)
            .filter_by(content_post_id=post.id)
            .one()
        )
        assert post.title == "First post"
        assert snapshot.latest_views == 800
        assert snapshot.latest_reach == 500
        db.query(ContentMetric).filter_by(content_post_id=post.id).delete()
        db.query(ContentSnapshot).filter_by(content_post_id=post.id).delete()
        db.query(ContentPost).filter_by(id=post.id).delete()
        db.query(AccountMetric).filter(
            AccountMetric.social_account_id.in_(account_ids)
        ).delete(synchronize_session=False)
        db.query(AudienceInsight).filter(
            AudienceInsight.social_account_id.in_(account_ids)
        ).delete(synchronize_session=False)
        db.query(OAuthCredential).filter(
            OAuthCredential.social_account_id.in_(account_ids)
        ).delete(synchronize_session=False)
        db.query(SocialAccount).filter(
            SocialAccount.id.in_(account_ids)
        ).delete(synchronize_session=False)
        db.commit()


def test_callback_connects_only_the_configured_instagram_asset(
    client,
    creator_token,
    test_engine,
    monkeypatch,
):
    _configure(monkeypatch)
    monkeypatch.setattr(settings, "instagram_expected_username", "creatoriqdemo")
    monkeypatch.setattr(
        settings,
        "oauth_token_encryption_key",
        Fernet.generate_key().decode(),
    )
    monkeypatch.setattr(integrations, "validate_encryption_key", lambda: None)
    assets = [
        {
            "id": "17841400000000001",
            "username": "another_account",
            "permitted_roles": ["MANAGE"],
        },
        {
            "id": "17841400000000002",
            "username": "creatoriqdemo",
            "permitted_roles": ["MANAGE"],
        },
    ]
    _install_callback_mocks(monkeypatch, asset_ids=assets)
    headers = {"Authorization": f"Bearer {creator_token}"}

    connect = client.get(
        "/api/integrations/instagram/connect",
        headers=headers,
    )
    auth_params = parse_qs(urlparse(connect.json()["authorization_url"]).query)
    callback = client.get(
        "/api/integrations/instagram/callback",
        params={
            "code": "single-use-code",
            "state": auth_params["state"][0],
        },
        follow_redirects=False,
    )

    assert callback.status_code == 303
    assert "instagram_connected" in callback.headers["location"]

    with Session(test_engine) as db:
        account = (
            db.query(SocialAccount)
            .filter_by(platform="Instagram", handle="@creatoriqdemo")
            .one()
        )
        credential = load_oauth_credential(
            db,
            social_account_id=account.id,
        )
        assert credential.provider_account_id == "17841400000000002"
        assert (
            db.query(SocialAccount)
            .filter_by(platform="Instagram", handle="@another_account")
            .count()
            == 0
        )
        db.query(OAuthCredential).filter_by(
            social_account_id=account.id
        ).delete()
        db.delete(account)
        db.commit()


def test_callback_rejects_assigned_assets_that_do_not_match_username(
    client,
    creator_token,
    test_engine,
    monkeypatch,
):
    _configure(monkeypatch)
    monkeypatch.setattr(settings, "instagram_expected_username", "creatoriqdemo")
    _install_callback_mocks(
        monkeypatch,
        asset_ids=[
            {
                "id": "17841400000000001",
                "username": "another_account",
                "permitted_roles": ["MANAGE"],
            }
        ],
    )
    headers = {"Authorization": f"Bearer {creator_token}"}

    connect = client.get(
        "/api/integrations/instagram/connect",
        headers=headers,
    )
    auth_params = parse_qs(urlparse(connect.json()["authorization_url"]).query)
    callback = client.get(
        "/api/integrations/instagram/callback",
        params={
            "code": "single-use-code",
            "state": auth_params["state"][0],
        },
        follow_redirects=False,
    )

    assert callback.status_code == 303
    assert "provider_error" in callback.headers["location"]
    assert "creatoriqdemo" in callback.headers["location"]
    with Session(test_engine) as db:
        assert (
            db.query(SocialAccount)
            .filter_by(platform="Instagram", handle="@another_account")
            .count()
            == 0
        )


def test_failed_token_validation_preserves_existing_credential(
    client,
    creator_token,
    test_engine,
    monkeypatch,
):
    _configure(monkeypatch)
    encryption_key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "oauth_token_encryption_key", encryption_key)
    monkeypatch.setattr(integrations, "validate_encryption_key", lambda: None)
    with Session(test_engine) as db:
        user = db.query(User).filter_by(email="demo@creatoriq.dev").one()
        profile = db.query(CreatorProfile).filter_by(user_id=user.id).one()
        account = SocialAccount(
            creator_profile_id=profile.id,
            platform="Instagram",
            handle="@stale_token_test",
            is_connected=True,
        )
        db.add(account)
        db.flush()
        save_oauth_credential(
            db,
            social_account_id=account.id,
            access_token="existing-encrypted-token",
            provider_account_id="17841400000000009",
            token_type="SYSTEM_USER",
            scopes=["instagram_basic"],
            provider_metadata={
                "config_id": "28840514288982833",
                "client_business_id": "client-business-123",
                "expiration_policy": "never",
            },
        )
        existing_ciphertext = (
            db.query(OAuthCredential)
            .filter_by(social_account_id=account.id)
            .one()
            .encrypted_access_token
        )
        account_id = account.id
        db.commit()

    monkeypatch.setattr(
        integrations,
        "instagram_exchange_code",
        lambda _code: {"access_token": "new-user-token"},
    )

    def reject_user_token(_token_data):
        raise instagram_service.InstagramProviderError(
            "Meta debug_token token type mismatch: expected SYSTEM_USER, "
            "received USER.",
            403,
        )

    monkeypatch.setattr(
        integrations,
        "instagram_validate_token",
        reject_user_token,
    )
    headers = {"Authorization": f"Bearer {creator_token}"}
    connect = client.get(
        "/api/integrations/instagram/connect",
        headers=headers,
    )
    auth_params = parse_qs(urlparse(connect.json()["authorization_url"]).query)
    callback = client.get(
        "/api/integrations/instagram/callback",
        params={
            "code": "single-use-code",
            "state": auth_params["state"][0],
        },
        follow_redirects=False,
    )

    assert callback.status_code == 303
    assert "provider_error" in callback.headers["location"]
    with Session(test_engine) as db:
        credential = load_oauth_credential(
            db,
            social_account_id=account_id,
        )
        stored = (
            db.query(OAuthCredential)
            .filter_by(social_account_id=account_id)
            .one()
        )
        assert credential.access_token == "existing-encrypted-token"
        assert stored.encrypted_access_token == existing_ciphertext
        db.query(OAuthCredential).filter_by(
            social_account_id=account_id
        ).delete()
        db.query(SocialAccount).filter_by(id=account_id).delete()
        db.commit()
