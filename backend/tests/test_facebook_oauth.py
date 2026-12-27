from urllib.parse import parse_qs, urlparse
from uuid import uuid4

from cryptography.fernet import Fernet
from sqlalchemy.orm import Session

from app import facebook_service
from app.config import Settings, settings
from app.models import OAuthCredential, SocialAccount
from app.oauth_storage import load_oauth_credential
from app.routers import integrations


def _configure(monkeypatch):
    monkeypatch.setattr(settings, "meta_oauth_client_id", "meta-app-id")
    monkeypatch.setattr(settings, "meta_oauth_client_secret", "meta-app-secret")
    monkeypatch.setattr(settings, "facebook_oauth_config_id", "")
    monkeypatch.setattr(settings, "instagram_api_config_id", "")
    monkeypatch.setattr(
        settings,
        "facebook_oauth_redirect_uri",
        "http://localhost:8001/api/integrations/facebook/callback",
    )
    monkeypatch.setattr(settings, "meta_graph_api_version", "v26.0")


def test_facebook_authorization_url_uses_page_scopes_without_business_config(
    monkeypatch,
):
    _configure(monkeypatch)

    url = facebook_service.build_authorization_url("csrf-state")
    parsed = urlparse(url)
    params = parse_qs(parsed.query)

    assert parsed.scheme == "https"
    assert parsed.netloc == "www.facebook.com"
    assert parsed.path.endswith("/dialog/oauth")
    assert params["client_id"] == ["meta-app-id"]
    assert params["redirect_uri"] == [
        "http://localhost:8001/api/integrations/facebook/callback"
    ]
    assert params["scope"] == ["pages_show_list,pages_read_engagement"]
    assert params["state"] == ["csrf-state"]
    assert params["auth_type"] == ["rerequest"]
    assert "config_id" not in params


def test_facebook_permission_check_collects_only_relevant_grants_and_paginates(
    monkeypatch,
):
    _configure(monkeypatch)
    calls = []

    def fake_request(method, url, *, params):
        calls.append((method, url, params))
        if len(calls) == 1:
            return {
                "data": [
                    {"permission": "pages_show_list", "status": "granted"},
                    {"permission": "email", "status": "granted"},
                ],
                "paging": {"next": "https://graph.facebook.test/next"},
            }
        return {
            "data": [
                {"permission": "pages_read_engagement", "status": "declined"},
                {"permission": "business_management", "status": "granted"},
            ],
        }

    monkeypatch.setattr(facebook_service, "_request", fake_request)

    permissions = facebook_service.list_user_permissions("user-token")

    assert permissions == {
        "pages_show_list": "granted",
        "pages_read_engagement": "declined",
        "business_management": "granted",
    }
    assert calls[0][1].endswith("/me/permissions")
    assert calls[0][2] == {"access_token": "user-token"}
    assert calls[1][1] == "https://graph.facebook.test/next"
    assert calls[1][2] is None


def test_facebook_authorization_url_preserves_business_login_config(monkeypatch):
    _configure(monkeypatch)
    monkeypatch.setattr(settings, "facebook_oauth_config_id", "business-config")

    params = parse_qs(
        urlparse(facebook_service.build_authorization_url("csrf-state")).query
    )

    assert params["config_id"] == ["business-config"]
    assert params["override_default_response_type"] == ["true"]
    assert "scope" not in params


def test_facebook_provider_is_ready_without_business_login_config(monkeypatch):
    _configure(monkeypatch)
    monkeypatch.setattr(settings, "oauth_token_encryption_key", "test-fernet-key")
    monkeypatch.setattr(integrations, "validate_encryption_key", lambda: None)

    providers = integrations._provider_configuration_status()["providers"]
    facebook = next(provider for provider in providers if provider["id"] == "facebook")

    assert facebook["configured"] is True
    assert facebook["message"] == "Ready to connect."


def test_instagram_provider_uses_meta_credentials_and_its_own_config(monkeypatch):
    _configure(monkeypatch)
    monkeypatch.setattr(settings, "instagram_api_config_id", "")
    monkeypatch.setattr(settings, "oauth_token_encryption_key", "test-fernet-key")
    monkeypatch.setattr(integrations, "validate_encryption_key", lambda: None)

    providers = integrations._provider_configuration_status()["providers"]
    by_id = {provider["id"]: provider for provider in providers}

    assert by_id["facebook"]["configured"] is True
    assert by_id["instagram"]["configured"] is False
    assert "INSTAGRAM_API_CONFIG_ID" in by_id["instagram"]["message"]


def test_provider_setup_messages_name_missing_meta_environment_variables(
    monkeypatch,
):
    _configure(monkeypatch)
    monkeypatch.setattr(settings, "meta_oauth_client_id", "")
    monkeypatch.setattr(settings, "meta_oauth_client_secret", "")
    monkeypatch.setattr(settings, "instagram_api_config_id", "")
    monkeypatch.setattr(integrations, "validate_encryption_key", lambda: None)

    providers = integrations._provider_configuration_status()["providers"]
    by_id = {provider["id"]: provider for provider in providers}

    assert "META_OAUTH_CLIENT_ID" in by_id["facebook"]["message"]
    assert "META_OAUTH_CLIENT_SECRET" in by_id["facebook"]["message"]
    assert "META_APP_ID" in by_id["instagram"]["message"]
    assert "META_APP_SECRET" in by_id["instagram"]["message"]
    assert "INSTAGRAM_API_CONFIG_ID" in by_id["instagram"]["message"]


def test_facebook_env_legacy_names_are_supported(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            (
                "FB_APP_ID=legacy-app-id",
                "FB_APP_SECRET=legacy-app-secret",
                "FB_REDIRECT_URI=https://example.test/facebook/callback",
            )
        ),
        encoding="utf-8",
    )

    configured = Settings(_env_file=env_file)

    assert configured.meta_oauth_client_id == "legacy-app-id"
    assert configured.meta_oauth_client_secret == "legacy-app-secret"
    assert configured.facebook_oauth_redirect_uri == (
        "https://example.test/facebook/callback"
    )


def test_instagram_config_id_env_remains_separate_from_facebook(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            (
                "META_APP_ID=meta-app-id",
                "META_APP_SECRET=meta-app-secret",
                "FACEBOOK_OAUTH_CONFIG_ID=facebook-config-id",
                "INSTAGRAM_API_CONFIG_ID=28840514288982833",
                "INSTAGRAM_LOGIN_TOKEN_TYPE=system_user",
                "INSTAGRAM_REDIRECT_URI=https://example.test/instagram/callback",
            )
        ),
        encoding="utf-8",
    )

    configured = Settings(_env_file=env_file)

    assert configured.meta_oauth_client_id == "meta-app-id"
    assert configured.meta_oauth_client_secret == "meta-app-secret"
    assert configured.facebook_oauth_config_id == "facebook-config-id"
    assert configured.instagram_api_config_id == "28840514288982833"
    assert configured.instagram_login_token_type == "system_user"
    assert configured.instagram_redirect_uri == (
        "https://example.test/instagram/callback"
    )


def test_facebook_callback_persists_unique_pages_and_redirects_to_frontend(
    client,
    creator_token,
    test_engine,
    monkeypatch,
):
    _configure(monkeypatch)
    monkeypatch.setattr(settings, "frontend_base_url", "http://localhost:5173")
    monkeypatch.setattr(
        settings,
        "oauth_token_encryption_key",
        Fernet.generate_key().decode(),
    )
    monkeypatch.setattr(integrations, "validate_encryption_key", lambda: None)
    page_id = f"facebook-page-{uuid4().hex}"
    page = {
        "id": page_id,
        "name": "John Snow Page",
        "access_token": "page-access-token",
        "fan_count": 123,
        "link": "https://facebook.com/johnsnow",
    }
    exchange_calls = []

    def exchange_code(code):
        exchange_calls.append(code)
        return {"access_token": "user-access-token"}

    monkeypatch.setattr(integrations, "facebook_exchange_code", exchange_code)
    monkeypatch.setattr(
        integrations,
        "facebook_list_permissions",
        lambda access_token: {
            "pages_show_list": "granted",
            "pages_read_engagement": "granted",
            "business_management": "declined",
        },
    )
    monkeypatch.setattr(
        integrations,
        "facebook_list_pages",
        lambda access_token: [page, page],
    )
    headers = {"Authorization": f"Bearer {creator_token}"}

    for code in ("first-code", "second-code"):
        connect = client.get(
            "/api/integrations/facebook/connect",
            headers=headers,
        )
        auth_params = parse_qs(urlparse(connect.json()["authorization_url"]).query)
        callback = client.get(
            "/api/integrations/facebook/callback",
            params={"code": code, "state": auth_params["state"][0]},
            follow_redirects=False,
        )

        assert callback.status_code == 303
        assert callback.headers["location"] == (
            "http://localhost:5173/?integration=facebook_connected"
        )

    assert exchange_calls == ["first-code", "second-code"]
    accounts_response = client.get(
        "/api/integrations/accounts",
        headers=headers,
    )
    assert accounts_response.status_code == 200
    page_accounts = [
        account
        for account in accounts_response.json()["accounts"]
        if account["platform"] == "Facebook"
        and account["handle"] == "John Snow Page"
    ]
    assert len(page_accounts) == 1
    assert page_accounts[0]["is_connected"] is True

    with Session(test_engine) as db:
        account = db.query(SocialAccount).filter_by(
            platform="Facebook",
            handle="John Snow Page",
        ).one()
        credential_row = db.query(OAuthCredential).filter_by(
            social_account_id=account.id,
        ).one()
        assert "page-access-token" not in credential_row.encrypted_access_token
        credential = load_oauth_credential(
            db,
            social_account_id=account.id,
        )
        assert credential.provider_account_id == page_id
        assert credential.access_token == "page-access-token"


def test_facebook_callback_reports_missing_pages_show_list_permission(
    client,
    creator_token,
    monkeypatch,
):
    _configure(monkeypatch)
    monkeypatch.setattr(settings, "frontend_base_url", "http://localhost:5173")
    monkeypatch.setattr(settings, "facebook_oauth_config_id", "business-login-config")
    monkeypatch.setattr(integrations, "facebook_exchange_code", lambda _code: {
        "access_token": "user-access-token",
    })
    monkeypatch.setattr(
        integrations,
        "facebook_list_permissions",
        lambda _token: {"pages_show_list": "declined"},
    )
    page_calls = []
    monkeypatch.setattr(
        integrations,
        "facebook_list_pages",
        lambda token: page_calls.append(token) or [],
    )
    headers = {"Authorization": f"Bearer {creator_token}"}
    connect = client.get(
        "/api/integrations/facebook/connect",
        headers=headers,
    )
    auth_params = parse_qs(urlparse(connect.json()["authorization_url"]).query)

    callback = client.get(
        "/api/integrations/facebook/callback",
        params={
            "code": "facebook-code",
            "state": auth_params["state"][0],
        },
        follow_redirects=False,
    )

    location = urlparse(callback.headers["location"])
    result = parse_qs(location.query)
    assert result["reason"] == ["pages_permission_missing"]
    assert "pages_show_list=declined" in result["detail"][0]
    assert "configured Facebook Login configuration" in result["detail"][0]
    assert page_calls == ["user-access-token"]


def test_facebook_callback_distinguishes_empty_pages_from_missing_permission(
    client,
    creator_token,
    monkeypatch,
):
    _configure(monkeypatch)
    monkeypatch.setattr(settings, "frontend_base_url", "http://localhost:5173")
    monkeypatch.setattr(integrations, "facebook_exchange_code", lambda _code: {
        "access_token": "user-access-token",
    })
    monkeypatch.setattr(
        integrations,
        "facebook_list_permissions",
        lambda _token: {
            "pages_show_list": "granted",
            "pages_read_engagement": "granted",
            "business_management": "declined",
        },
    )
    monkeypatch.setattr(integrations, "facebook_list_pages", lambda _token: [])
    headers = {"Authorization": f"Bearer {creator_token}"}
    connect = client.get(
        "/api/integrations/facebook/connect",
        headers=headers,
    )
    auth_params = parse_qs(urlparse(connect.json()["authorization_url"]).query)

    callback = client.get(
        "/api/integrations/facebook/callback",
        params={
            "code": "facebook-code",
            "state": auth_params["state"][0],
        },
        follow_redirects=False,
    )

    location = urlparse(callback.headers["location"])
    result = parse_qs(location.query)
    assert result["reason"] == ["no_managed_pages"]
    assert "pages_show_list but /me/accounts returned 0 Pages" in result["detail"][0]
    assert "business_management status=declined" in result["detail"][0]
    assert "does not establish that business_management is required" in result["detail"][0]


def test_facebook_page_list_requests_tasks_and_keeps_pages_without_tokens(
    monkeypatch,
):
    _configure(monkeypatch)
    calls = []

    def fake_request(method, url, *, params):
        calls.append((method, url, params))
        return {
            "data": [
                {"id": "page-id", "name": "Page without token", "tasks": ["ANALYZE"]},
            ],
        }

    monkeypatch.setattr(facebook_service, "_request", fake_request)

    pages = facebook_service.list_managed_pages("user-access-token")

    assert pages == [
        {"id": "page-id", "name": "Page without token", "tasks": ["ANALYZE"]},
    ]
    assert calls[0][2]["fields"].startswith("id,name,tasks,")
    assert calls[0][2]["limit"] == 100


def test_facebook_callback_provider_failure_redirects_with_readable_error(
    client,
    creator_token,
    monkeypatch,
):
    _configure(monkeypatch)
    monkeypatch.setattr(settings, "frontend_base_url", "http://localhost:5173")
    monkeypatch.setattr(integrations, "validate_encryption_key", lambda: None)

    def reject_code(_code):
        raise facebook_service.FacebookProviderError(
            "Facebook rejected the authorization code.",
            502,
            provider_status_code=400,
            provider_code=190,
            provider_subcode=123,
        )

    monkeypatch.setattr(integrations, "facebook_exchange_code", reject_code)
    headers = {"Authorization": f"Bearer {creator_token}"}
    connect = client.get(
        "/api/integrations/facebook/connect",
        headers=headers,
    )
    auth_params = parse_qs(urlparse(connect.json()["authorization_url"]).query)

    callback = client.get(
        "/api/integrations/facebook/callback",
        params={
            "code": "invalid-code",
            "state": auth_params["state"][0],
        },
        follow_redirects=False,
    )

    assert callback.status_code == 303
    location = urlparse(callback.headers["location"])
    result = parse_qs(location.query)
    assert location.scheme == "http"
    assert location.netloc == "localhost:5173"
    assert result["integration"] == ["facebook_error"]
    assert result["reason"] == ["provider_error"]
    assert "Facebook rejected the authorization code." in result["detail"][0]
    assert "HTTP 400; Meta error 190; subcode 123" in result["detail"][0]


def test_facebook_callback_invalid_state_redirects_to_frontend(client, monkeypatch):
    monkeypatch.setattr(settings, "frontend_base_url", "http://localhost:5173")

    callback = client.get(
        "/api/integrations/facebook/callback",
        params={"code": "unused-code", "state": "not-a-valid-state"},
        follow_redirects=False,
    )

    assert callback.status_code == 303
    location = urlparse(callback.headers["location"])
    result = parse_qs(location.query)
    assert location.netloc == "localhost:5173"
    assert result["integration"] == ["facebook_error"]
    assert result["reason"] == ["invalid_state"]


def test_facebook_callback_internal_state_error_still_redirects_to_frontend(
    client,
    monkeypatch,
):
    monkeypatch.setattr(settings, "frontend_base_url", "http://localhost:5173")

    def fail_state_validation(*_args, **_kwargs):
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(integrations, "_consume_state", fail_state_validation)
    callback = client.get(
        "/api/integrations/facebook/callback",
        params={"code": "unused-code", "state": "present-state"},
        follow_redirects=False,
    )

    assert callback.status_code == 303
    location = urlparse(callback.headers["location"])
    result = parse_qs(location.query)
    assert location.netloc == "localhost:5173"
    assert result["integration"] == ["facebook_error"]
    assert result["reason"] == ["connection_failed"]
    assert "Could not validate" in result["detail"][0]


def test_facebook_connect_exposes_configured_redirect_uri(
    client,
    creator_token,
    monkeypatch,
):
    _configure(monkeypatch)
    monkeypatch.setattr(integrations, "validate_encryption_key", lambda: None)

    response = client.get(
        "/api/integrations/facebook/connect",
        headers={"Authorization": f"Bearer {creator_token}"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["redirect_uri"] == (
        "http://localhost:8001/api/integrations/facebook/callback"
    )
    assert "authorization_url" in payload


def test_facebook_code_exchange_skips_fb_exchange_for_system_user_tokens(
    monkeypatch,
):
    _configure(monkeypatch)
    calls = []

    def fake_request(method, url, *, params=None, **_kwargs):
        calls.append((method, url, params))
        if url.endswith("/oauth/access_token"):
            return {"access_token": "suat-token", "token_type": "bearer"}
        if url.endswith("/debug_token"):
            return {
                "data": {
                    "is_valid": True,
                    "app_id": "meta-app-id",
                    "type": "SYSTEM_USER",
                    "user_id": "61597175600672",
                    "expires_at": 0,
                    "scopes": ["pages_show_list", "pages_read_engagement"],
                    "granular_scopes": [
                        {"scope": "pages_show_list", "target_ids": ["page-123"]}
                    ],
                }
            }
        raise AssertionError(f"Unexpected request URL: {url}")

    monkeypatch.setattr(facebook_service, "_request", fake_request)

    result = facebook_service.exchange_authorization_code("suat-code")

    assert result["access_token"] == "suat-token"
    assert result["token_type"] == "SYSTEM_USER"
    assert result["debug_token"]["granular_scopes"] == {
        "pages_show_list": ["page-123"]
    }
    assert sum(1 for _, u, _ in calls if u.endswith("/oauth/access_token")) == 1


def test_facebook_code_exchange_extends_user_token_and_revalidates(monkeypatch):
    _configure(monkeypatch)
    calls = []

    def fake_request(method, url, *, params=None, **_kwargs):
        calls.append((method, url, params))
        if url.endswith("/oauth/access_token"):
            if params.get("grant_type") == "fb_exchange_token":
                return {"access_token": "long-user-token", "expires_in": 5184000}
            return {"access_token": "short-user-token"}
        if url.endswith("/debug_token"):
            return {
                "data": {
                    "is_valid": True,
                    "app_id": "meta-app-id",
                    "type": "USER",
                    "user_id": "122114435085530913",
                    "expires_at": 1800000000,
                    "scopes": ["pages_show_list", "pages_read_engagement"],
                }
            }
        raise AssertionError(f"Unexpected request URL: {url}")

    monkeypatch.setattr(facebook_service, "_request", fake_request)

    result = facebook_service.exchange_authorization_code("user-code")

    assert result["access_token"] == "long-user-token"
    assert result["token_type"] == "USER"
    assert result["debug_token"]["user_id"] == "122114435085530913"
    assert sum(1 for _, u, _ in calls if u.endswith("/oauth/access_token")) == 2
    assert sum(1 for _, u, _ in calls if u.endswith("/debug_token")) == 2


def test_facebook_discovery_uses_assigned_pages_for_system_user_tokens(
    monkeypatch,
):
    _configure(monkeypatch)

    def fake_request(method, url, *, params=None, **_kwargs):
        if url.endswith("/me/accounts"):
            return {"data": []}
        if url.endswith("/61597175600672/assigned_pages"):
            return {
                "data": [
                    {
                        "id": "1526707880516594",
                        "name": "Demouser",
                        "permitted_tasks": ["ANALYZE", "MANAGE"],
                    }
                ]
            }
        if url.endswith("/1526707880516594"):
            return {
                "id": "1526707880516594",
                "name": "Demouser",
                "access_token": "resolved-page-token",
                "fan_count": 42,
                "link": "https://www.facebook.com/1526707880516594",
            }
        raise AssertionError(f"Unexpected request URL: {url}")

    monkeypatch.setattr(facebook_service, "_request", fake_request)

    discovery = facebook_service.discover_managed_pages(
        "suat-token",
        token_debug={
            "token_type": "SYSTEM_USER",
            "user_id": "61597175600672",
            "scopes": ["pages_show_list", "pages_read_engagement"],
            "granular_scopes": {},
        },
        identity={"id": "61597175600672", "name": "System User"},
        permissions={"pages_show_list": "granted"},
    )

    assert len(discovery["pages"]) == 1
    assert discovery["pages"][0]["id"] == "1526707880516594"
    assert discovery["pages"][0]["access_token"] == "resolved-page-token"
    assert discovery["pages"][0]["tasks"] == ["ANALYZE", "MANAGE"]
    assert discovery["diagnostics"]["sources_by_page_id"] == {
        "1526707880516594": "61597175600672/assigned_pages"
    }


def test_facebook_discovery_uses_granular_target_ids_when_me_accounts_empty(
    monkeypatch,
):
    _configure(monkeypatch)

    def fake_request(method, url, *, params=None, **_kwargs):
        if url.endswith("/me/accounts"):
            return {"data": []}
        if url.endswith("/999888777"):
            return {
                "id": "999888777",
                "name": "Business Suite Page",
                "tasks": ["ANALYZE", "CREATE_CONTENT"],
                "access_token": "granular-page-token",
                "fan_count": 10,
            }
        raise AssertionError(f"Unexpected request URL: {url}")

    monkeypatch.setattr(facebook_service, "_request", fake_request)

    discovery = facebook_service.discover_managed_pages(
        "user-token",
        token_debug={
            "token_type": "USER",
            "user_id": "122114435085530913",
            "scopes": ["pages_show_list", "pages_read_engagement"],
            "granular_scopes": {"pages_show_list": ["999888777"]},
        },
        identity={"id": "122114435085530913", "name": "Demo User"},
        permissions={
            "pages_show_list": "granted",
            "business_management": "declined",
        },
    )

    assert len(discovery["pages"]) == 1
    assert discovery["pages"][0]["id"] == "999888777"
    assert discovery["pages"][0]["access_token"] == "granular-page-token"
    assert discovery["diagnostics"]["sources_by_page_id"] == {
        "999888777": "granular_scopes"
    }


def test_facebook_discovery_checks_businesses_only_when_business_management_granted(
    monkeypatch,
):
    _configure(monkeypatch)

    def fake_request(method, url, *, params=None, **_kwargs):
        if url.endswith("/me/accounts"):
            return {"data": []}
        if url.endswith("/me/businesses"):
            return {"data": [{"id": "biz-1", "name": "CreatorIQ Biz"}]}
        if url.endswith("/biz-1/owned_pages"):
            return {
                "data": [
                    {
                        "id": "biz-page-1",
                        "name": "Owned Business Page",
                        "access_token": "biz-page-token",
                        "tasks": ["ANALYZE", "MANAGE"],
                    }
                ]
            }
        if url.endswith("/biz-1/client_pages"):
            return {"data": []}
        raise AssertionError(f"Unexpected request URL: {url}")

    monkeypatch.setattr(facebook_service, "_request", fake_request)

    discovery = facebook_service.discover_managed_pages(
        "user-token",
        token_debug={
            "token_type": "USER",
            "user_id": "122114435085530913",
            "scopes": [
                "pages_show_list",
                "pages_read_engagement",
                "business_management",
            ],
            "granular_scopes": {},
        },
        identity={"id": "122114435085530913", "name": "Demo User"},
        permissions={
            "pages_show_list": "granted",
            "business_management": "granted",
        },
    )

    assert [page["id"] for page in discovery["pages"]] == ["biz-page-1"]
    assert discovery["diagnostics"]["sources_by_page_id"] == {
        "biz-page-1": "business/owned_pages"
    }


def test_facebook_callback_with_debug_token_and_identity_persists_metadata(
    client,
    creator_token,
    test_engine,
    monkeypatch,
):
    _configure(monkeypatch)
    monkeypatch.setattr(settings, "frontend_base_url", "http://localhost:5173")
    monkeypatch.setattr(
        settings,
        "oauth_token_encryption_key",
        Fernet.generate_key().decode(),
    )
    monkeypatch.setattr(integrations, "validate_encryption_key", lambda: None)

    page_id = f"fb-meta-{uuid4().hex}"
    monkeypatch.setattr(
        integrations,
        "facebook_exchange_code",
        lambda _code: {
            "access_token": "long-user-token",
            "token_type": "USER",
            "debug_token": {
                "is_valid": True,
                "app_id": "meta-app-id",
                "token_type": "USER",
                "user_id": "122114435085530913",
                "expires_at": 0,
                "scopes": ["pages_show_list", "pages_read_engagement"],
                "granular_scopes": {"pages_show_list": [page_id]},
            },
        },
    )
    monkeypatch.setattr(
        integrations,
        "facebook_list_permissions",
        lambda _tok: {
            "pages_show_list": "granted",
            "pages_read_engagement": "granted",
            "business_management": "declined",
        },
    )
    monkeypatch.setattr(
        integrations,
        "facebook_get_identity",
        lambda _tok, token_type=None: {
            "id": "122114435085530913",
            "name": "Demo Creator",
            "client_business_id": "",
        },
    )
    monkeypatch.setattr(
        integrations,
        "facebook_discover_pages",
        lambda _tok, **_kwargs: {
            "pages": [
                {
                    "id": page_id,
                    "name": "Demouser Verified",
                    "tasks": ["ANALYZE", "MANAGE"],
                    "access_token": "real-page-token",
                    "fan_count": 5,
                    "link": f"https://www.facebook.com/{page_id}",
                }
            ],
            "diagnostics": {
                "checked_endpoints": ["/me/accounts"],
                "me_accounts_count": 1,
                "granular_target_ids": [page_id],
                "sources_by_page_id": {page_id: "me/accounts"},
                "edge_errors": {},
                "target_errors": {},
            },
        },
    )

    headers = {"Authorization": f"Bearer {creator_token}"}
    connect = client.get("/api/integrations/facebook/connect", headers=headers)
    state = parse_qs(urlparse(connect.json()["authorization_url"]).query)["state"][0]
    callback = client.get(
        "/api/integrations/facebook/callback",
        params={"code": "real-code", "state": state},
        follow_redirects=False,
    )

    assert callback.status_code == 303
    assert callback.headers["location"] == (
        "http://localhost:5173/?integration=facebook_connected"
    )

    with Session(test_engine) as db:
        account = db.query(SocialAccount).filter_by(
            platform="Facebook",
            handle="Demouser Verified",
        ).one()
        cred = load_oauth_credential(db, social_account_id=account.id)
        assert cred.provider_account_id == page_id
        assert cred.access_token == "real-page-token"
        assert cred.provider_metadata["auth_token_type"] == "USER"
        assert cred.provider_metadata["authenticated_user_id"] == "122114435085530913"
        assert cred.provider_metadata["tasks"] == ["ANALYZE", "MANAGE"]
        assert cred.provider_metadata["discovery_source"] == "me/accounts"



