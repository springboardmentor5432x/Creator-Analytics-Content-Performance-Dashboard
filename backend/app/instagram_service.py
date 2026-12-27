
"""Instagram Graph API adapter for Instagram API with Unified Login."""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import parse_qsl, urlencode, urlsplit

import httpx

from app.config import settings
from app.models import (
    AccountMetric,
    AudienceInsight,
    ContentMetric,
    ContentPost,
    ContentSnapshot,
    SocialAccount,
)

logger = logging.getLogger(__name__)

# Permissions are selected in the Meta configuration and verified after login.
INSTAGRAM_PERMISSIONS = (
    "instagram_basic",
    "instagram_manage_insights",
    "instagram_manage_comments",
    "instagram_content_publish",
)
INSTAGRAM_UNIFIED_LOGIN_CONFIG_ID = "28840514288982833"
INSTAGRAM_UNIFIED_LOGIN_TOKEN_TYPE = "SYSTEM_USER"
INSTAGRAM_PROFILE_FIELDS = (
    "id,username,name,biography,website,followers_count,"
    "follows_count,media_count,profile_picture_url"
)
INSTAGRAM_MEDIA_FIELDS = (
    "id,media_type,media_product_type,permalink,timestamp,caption,"
    "like_count,comments_count"
)
MAX_MEDIA_PAGES = 20
MEDIA_PAGE_SIZE = 50
MAX_COMMENT_PAGES = 20


class InstagramProviderError(RuntimeError):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class ValidatedInstagramToken:
    token_type: str
    scopes: tuple[str, ...]
    expires_at: datetime | None
    user_id: str | None = None


def _require_unified_login_configuration() -> None:
    config_id = str(settings.instagram_api_config_id or "").strip()
    token_type = str(settings.instagram_login_token_type or "").strip().lower()
    if config_id != INSTAGRAM_UNIFIED_LOGIN_CONFIG_ID:
        raise InstagramProviderError(
            "Instagram is configured for a different Meta login "
            "configuration. Set INSTAGRAM_API_CONFIG_ID to "
            f"{INSTAGRAM_UNIFIED_LOGIN_CONFIG_ID} and reconnect.",
            503,
        )
    if token_type != "system_user":
        raise InstagramProviderError(
            "Instagram Unified Login requires the configured "
            "System-user access token mode. Set "
            "INSTAGRAM_LOGIN_TOKEN_TYPE=system_user.",
            503,
        )


def _is_explicit_zero(value) -> bool:
    if value is None or isinstance(value, bool):
        return False
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return False
    return number.is_finite() and number == 0


def _positive_seconds(value) -> float | None:
    if value is None or isinstance(value, bool):
        return None

    try:
        seconds = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return None

    if not seconds.is_finite() or seconds <= 0:
        return None
    parsed_seconds = float(seconds)
    return parsed_seconds if math.isfinite(parsed_seconds) else None


def _log_meta_response_shape(
    context: str,
    status_code: int,
    payload: dict,
) -> None:
    response = payload if isinstance(payload, dict) else {}
    data = response.get("data")
    if isinstance(data, list):
        nested = next(
            (item for item in data if isinstance(item, dict)),
            {},
        )
        data_item_count = len(data)
    elif isinstance(data, dict):
        nested = data
        data_item_count = None
    else:
        nested = response
        data_item_count = None

    data_fields = (
        sorted(nested)
        if isinstance(data, (dict, list))
        else []
    )
    data_field_types = (
        {key: type(value).__name__ for key, value in nested.items()}
        if isinstance(data, (dict, list))
        else {}
    )
    logger.info(
        "Meta %s response: HTTP %s; fields=%s; field_types=%s; "
        "data_fields=%s; data_field_types=%s; data_item_count=%s; "
        "access_token_present=%s; "
        "expires_in_present=%s; expires_in_valid=%s; "
        "expires_at_present=%s",
        context,
        status_code,
        sorted(response),
        {key: type(value).__name__ for key, value in response.items()},
        data_fields,
        data_field_types,
        data_item_count,
        bool(nested.get("access_token")),
        "expires_in" in nested,
        _positive_seconds(nested.get("expires_in")) is not None,
        "expires_at" in nested,
    )


def build_authorization_url(state: str) -> str:
    """Build the selected Unified Login authorization URL."""

    _require_unified_login_configuration()

    if not settings.meta_oauth_client_id:
        raise InstagramProviderError(
            "Meta App ID is missing. Set META_APP_ID in backend/.env.",
            503,
        )

    if not settings.meta_oauth_client_secret:
        raise InstagramProviderError(
            "Meta App Secret is missing. Set META_APP_SECRET in backend/.env.",
            503,
        )

    logger.info(
        "Instagram OAuth configuration: config_id=%s expected_token_type=%s",
        settings.instagram_api_config_id,
        settings.instagram_login_token_type.strip().upper(),
    )

    params = {
        "client_id": settings.meta_oauth_client_id,
        "redirect_uri": settings.instagram_redirect_uri,
        "response_type": "code",
        "config_id": settings.instagram_api_config_id,
        "state": state,
        "override_default_response_type": "true",
    }

    return (
        f"{settings.facebook_oauth_authorize_url.rstrip('/')}/"
        f"{settings.meta_graph_api_version}/dialog/oauth?"
        f"{urlencode(params)}"
    )


def _request(
    method: str,
    url: str,
    *,
    params=None,
    data=None,
    json=None,
    bearer=None,
    diagnostic_context: str | None = None,
) -> dict:
    headers = (
        {"Authorization": f"Bearer {bearer}"}
        if bearer
        else {}
    )

    try:
        with httpx.Client(
            timeout=settings.http_timeout_seconds
        ) as client:
            response = client.request(
                method,
                url,
                params=params,
                data=data,
                json=json,
                headers=headers,
            )

    except httpx.RequestError as exc:
        raise InstagramProviderError(
            "Could not reach the Instagram API. Check connectivity and retry.",
            502,
        ) from exc

    if response.is_error:
        status_code = response.status_code

        provider_message = ""

        try:
            error_payload = response.json()
        except ValueError:
            error_payload = {}

        if diagnostic_context:
            _log_meta_response_shape(
                diagnostic_context,
                status_code,
                error_payload,
            )

        if isinstance(error_payload, dict):
            provider_message = str(
                error_payload.get("error_message")
                or (error_payload.get("error") or {}).get("message")
                or ""
            ).strip()

        if status_code == 401:
            message, code = (
                "Instagram rejected the integration token. "
                "Reconnect the account.",
                401,
            )
        elif status_code == 403:
            message, code = (
                "Instagram permission/API access is unavailable. "
                "Check the Instagram Login permissions and app access level.",
                403,
            )
        elif status_code == 429:
            message, code = (
                "Instagram API rate limit reached. Retry later.",
                429,
            )
        else:
            message, code = (
                f"Instagram API request failed (HTTP {status_code}).",
                502,
            )

        if provider_message:
            message = f"{message} {provider_message[:300]}"
        # Include endpoint path for diagnosis (no auth params/tokens).
        message = f"{message} [endpoint: {url}]"

        raise InstagramProviderError(message, code)

    try:
        result = response.json()
    except ValueError as exc:
        if diagnostic_context:
            _log_meta_response_shape(
                diagnostic_context,
                response.status_code,
                {},
            )
        raise InstagramProviderError(
            "Instagram API returned invalid JSON.",
            502,
        ) from exc

    if diagnostic_context:
        _log_meta_response_shape(
            diagnostic_context,
            response.status_code,
            result,
        )

    if isinstance(result, dict) and (
        result.get("error") or result.get("error_type")
    ):
        error = result.get("error") or {}
        error_code = int(
            error.get("code")
            or result.get("code")
            or 0
        )

        status_code = (
            401 if error_code in (190, 102)
            else 403 if error_code in (10, 200)
            else 502
        )

        provider_message = str(
            error.get("message")
            or result.get("error_message")
            or ""
        ).strip()

        message = (
            "Instagram rejected this request. "
            "Check the granted permissions and app access level."
        )

        if provider_message:
            message = f"{message} {provider_message[:300]}"
        message = f"{message} [endpoint: {url}]"

        raise InstagramProviderError(message, status_code)

    return result


def graph_get(
    path: str,
    access_token: str,
    params: dict | None = None,
    *,
    diagnostic_context: str | None = None,
) -> dict:
    url = (
        f"{settings.facebook_graph_api_base_url.rstrip('/')}/"
        f"{settings.meta_graph_api_version}/"
        f"{path.lstrip('/')}"
    )

    request_params = {
        **(params or {}),
        "access_token": access_token,
    }

    return _request(
        "GET",
        url,
        params=request_params,
        diagnostic_context=diagnostic_context,
    )


def graph_post(
    path: str,
    access_token: str,
    data: dict,
    *,
    diagnostic_context: str | None = None,
) -> dict:
    url = (
        f"{settings.facebook_graph_api_base_url.rstrip('/')}/"
        f"{settings.meta_graph_api_version}/"
        f"{path.lstrip('/')}"
    )
    return _request(
        "POST",
        url,
        params={"access_token": access_token},
        json=data,
        diagnostic_context=diagnostic_context,
    )


def _unwrap_payload(payload: dict) -> dict:
    """Unwrap Meta endpoints that return a single object in ``data``."""

    if not isinstance(payload, dict):
        return {}

    data = payload.get("data")

    if isinstance(data, list) and len(data) == 1 and isinstance(data[0], dict):
        return data[0]

    return payload


def exchange_authorization_code(code: str) -> dict:
    """Exchange one Unified Login authorization code for a SUAT."""

    _require_unified_login_configuration()
    if not code:
        raise InstagramProviderError(
            "Meta did not return an authorization code.",
            400,
        )

    token_url = (
        f"{settings.facebook_graph_api_base_url.rstrip('/')}/"
        f"{settings.meta_graph_api_version}/oauth/access_token"
    )
    initial_token = _unwrap_payload(
        _request(
            "GET",
            token_url,
            params={
                "client_id": settings.meta_oauth_client_id,
                "client_secret": settings.meta_oauth_client_secret,
                "redirect_uri": settings.instagram_redirect_uri,
                "code": code,
            },
            diagnostic_context="Instagram authorization-code exchange",
        )
    )
    initial_access_token = initial_token.get("access_token")
    if not initial_access_token:
        raise InstagramProviderError(
            "Facebook Login for Business did not return an access token.",
            502,
        )
    return initial_token


def validate_system_user_token(token_data: dict) -> ValidatedInstagramToken:
    """Validate the exchanged token, permissions, app, type, and expiry."""

    _require_unified_login_configuration()
    access_token = str(token_data.get("access_token") or "").strip()
    if not access_token:
        raise InstagramProviderError(
            "Meta token validation requires an access token.",
            502,
        )
    app_access_token = (
        f"{settings.meta_oauth_client_id}|"
        f"{settings.meta_oauth_client_secret}"
    )
    debug_url = (
        f"{settings.facebook_graph_api_base_url.rstrip('/')}/"
        f"{settings.meta_graph_api_version}/debug_token"
    )
    response = _request(
        "GET",
        debug_url,
        params={
            "input_token": access_token,
            "access_token": app_access_token,
        },
        diagnostic_context="Instagram debug_token",
    )
    debug_data = response.get("data")
    if not isinstance(debug_data, dict):
        raise InstagramProviderError(
            "Meta debug_token did not return token metadata.",
            502,
        )

    expected_type = INSTAGRAM_UNIFIED_LOGIN_TOKEN_TYPE
    token_type = str(debug_data.get("type") or "").strip().upper()
    app_id_matches = str(debug_data.get("app_id") or "") == str(
        settings.meta_oauth_client_id
    )
    logger.info(
        "Meta debug_token validation: config_id=%s expected_type=%s "
        "actual_type=%s app_id_match=%s token_valid=%s "
        "expires_at_present=%s expires_at_zero=%s",
        settings.instagram_api_config_id,
        expected_type,
        token_type or "missing",
        app_id_matches,
        debug_data.get("is_valid") is True,
        debug_data.get("expires_at") is not None,
        _is_explicit_zero(debug_data.get("expires_at")),
    )

    if debug_data.get("is_valid") is not True:
        raise InstagramProviderError(
            "Meta debug_token reports that the Instagram access token is "
            "invalid. Reconnect the account.",
            401,
        )

    if not app_id_matches:
        raise InstagramProviderError(
            "Meta debug_token app_id does not match the configured Meta app.",
            403,
        )

    if token_type != expected_type:
        raise InstagramProviderError(
            "Meta debug_token token type mismatch: "
            f"expected {expected_type or 'unconfigured'}, "
            f"received {token_type or 'missing'}.",
            403,
        )

    debug_scopes = set()
    scopes = debug_data.get("scopes")
    if isinstance(scopes, list):
        debug_scopes.update(
            str(scope) for scope in scopes if scope
        )
    granular_scopes = debug_data.get("granular_scopes")
    if isinstance(granular_scopes, list):
        debug_scopes.update(
            str(item["scope"])
            for item in granular_scopes
            if isinstance(item, dict) and item.get("scope")
        )

    missing_permissions = {"instagram_basic"} - debug_scopes
    if missing_permissions:
        raise InstagramProviderError(
            "Meta debug_token permissions are missing: "
            + ", ".join(sorted(missing_permissions))
            + ". Reconnect with the Instagram configuration's required "
            "permissions.",
            403,
        )

    raw_expires_at = debug_data.get("expires_at")
    if raw_expires_at is None:
        raise InstagramProviderError(
            "Meta debug_token did not provide expires_at. The token "
            "expiration cannot be determined safely.",
            502,
        )

    if _is_explicit_zero(raw_expires_at):
        expires_at = None
        expiration_policy = "never"
    else:
        expires_at_value = _positive_seconds(raw_expires_at)
        if expires_at_value is None:
            raise InstagramProviderError(
                "Meta debug_token returned an invalid expires_at value.",
                502,
            )
        try:
            expires_at = datetime.fromtimestamp(
                expires_at_value,
                tz=timezone.utc,
            )
        except (OverflowError, OSError, ValueError) as exc:
            raise InstagramProviderError(
                "Meta debug_token expires_at is invalid.",
                502,
            ) from exc

        if expires_at <= datetime.now(timezone.utc):
            raise InstagramProviderError(
                "Meta debug_token reports that the Instagram access token "
                "has expired. Reconnect the account.",
                401,
            )
        expiration_policy = "expires_at"

    if not debug_scopes:
        raise InstagramProviderError(
            "Meta debug_token did not return granted Instagram "
            "permissions. Reconnect the account.",
            403,
        )

    logger.info(
        "Validated Instagram Unified Login token: config_id=%s "
        "token_type=%s expiration_policy=%s permission_count=%s",
        settings.instagram_api_config_id,
        token_type,
        expiration_policy,
        len(debug_scopes),
    )
    return ValidatedInstagramToken(
        token_type=token_type,
        scopes=tuple(sorted(debug_scopes)),
        expires_at=expires_at,
        user_id=(
            str(debug_data.get("user_id")).strip()
            if debug_data.get("user_id") is not None
            else None
        ),
    )


def get_client_business_id(access_token: str) -> str:
    """Get the business ID required to manage a Unified Login SUAT."""

    payload = _unwrap_payload(
        graph_get(
            "me",
            access_token,
            {"fields": "client_business_id"},
            diagnostic_context="Instagram client business ID",
        )
    )
    business_id = str(payload.get("client_business_id") or "").strip()
    if not business_id:
        raise InstagramProviderError(
            "Meta did not return client_business_id for the Instagram "
            "Unified Login token.",
            502,
        )
    return business_id


def get_system_user_id(
    access_token: str,
    debug_token_user_id: str | None = None,
) -> str:
    """Resolve the API-visible ID and compare it with available token IDs."""

    _require_unified_login_configuration()
    payload = _unwrap_payload(
        graph_get(
            "me",
            access_token,
            {"fields": "id"},
            diagnostic_context="Instagram System User identity",
        )
    )
    system_user_id = str(payload.get("id") or "").strip()
    if not system_user_id.isdigit():
        raise InstagramProviderError(
            "Meta did not return a numeric API-visible System User ID.",
            502,
        )
    business_system_user_id = str(
        settings.instagram_business_system_user_id or ""
    ).strip()
    debug_token_user_id = str(debug_token_user_id or "").strip()
    debug_user_id_matches = (
        system_user_id == debug_token_user_id
        if debug_token_user_id
        else None
    )
    business_id_matches = (
        system_user_id == business_system_user_id
        if business_system_user_id
        else None
    )
    logger.info(
        "Instagram System User identity: configured_business_manager_id=%s "
        "api_visible_id=%s debug_token_user_id=%s "
        "api_matches_debug_token_user_id=%s "
        "business_manager_id_matches_api_visible_id=%s",
        business_system_user_id or "not_configured",
        system_user_id,
        debug_token_user_id or "not_available",
        debug_user_id_matches,
        business_id_matches,
    )
    if debug_token_user_id and not debug_user_id_matches:
        logger.warning(
            "Instagram System User IDs differ: "
            "api_matches_debug_token_user_id=False"
        )
    return system_user_id


def list_assigned_instagram_accounts(
    access_token: str,
    system_user_id: str,
) -> list[dict]:
    """List Instagram assets shared with the Unified Login integration."""

    _require_unified_login_configuration()
    system_user_id = str(system_user_id or "").strip()
    if not system_user_id.isdigit():
        raise InstagramProviderError(
            "Assigned Instagram account discovery requires the API-visible "
            "System User ID returned by Meta.",
            403,
        )
    path = f"{system_user_id}/assigned_instagram_accounts"
    context = "Instagram assigned asset discovery"
    payload = graph_get(
        path,
        access_token,
        {
            "fields": "id,username,permitted_roles",
            "limit": 100,
        },
        diagnostic_context=context,
    )
    items = list(payload.get("data") or [])
    next_url = (payload.get("paging") or {}).get("next")
    while next_url:
        payload = _next_graph_page(
            next_url,
            access_token,
            diagnostic_context=context,
        )
        items.extend(payload.get("data") or [])
        next_url = (payload.get("paging") or {}).get("next")

    accounts = []
    seen_ids = set()
    for item in items:
        if not isinstance(item, dict):
            raise InstagramProviderError(
                "Meta returned an invalid assigned Instagram asset.",
                502,
            )
        account_id = str(item.get("id") or "").strip()
        roles = item.get("permitted_roles")
        if not account_id:
            raise InstagramProviderError(
                "Meta returned an assigned Instagram asset without an ID.",
                502,
            )
        if not isinstance(roles, list):
            raise InstagramProviderError(
                "Meta did not return permitted_roles for assigned Instagram "
                f"asset {account_id}.",
                502,
            )
        normalized_roles = sorted(
            {
                str(role).strip()
                for role in roles
                if str(role).strip()
            }
        )
        if not normalized_roles:
            raise InstagramProviderError(
                f"Meta returned no permitted roles for Instagram asset "
                f"{account_id}.",
                403,
            )
        if account_id in seen_ids:
            continue
        accounts.append(
            {
                "id": account_id,
                "username": str(item.get("username") or ""),
                "permitted_roles": normalized_roles,
            }
        )
        seen_ids.add(account_id)

    logger.info(
        "Instagram assigned asset discovery completed: asset_count=%s "
        "role_names=%s",
        len(accounts),
        sorted(
            {
                role
                for account in accounts
                for role in account["permitted_roles"]
            }
        ),
    )
    return accounts


def get_profile(access_token: str, instagram_user_id: str) -> dict:
    """Read an Instagram professional profile through Facebook Graph API."""

    profile = _unwrap_payload(
        graph_get(
            instagram_user_id,
            access_token,
            {"fields": INSTAGRAM_PROFILE_FIELDS},
        )
    )
    if not profile.get("id"):
        raise InstagramProviderError(
            "Instagram profile response did not contain its account ID.",
            502,
        )
    return profile


def _next_graph_page(
    next_url: str,
    access_token: str,
    *,
    diagnostic_context: str | None = None,
) -> dict:
    parsed = urlsplit(next_url)
    base = urlsplit(settings.facebook_graph_api_base_url)
    expected_prefix = f"/{settings.meta_graph_api_version}/"

    if (
        parsed.scheme != "https"
        or parsed.netloc != base.netloc
        or not parsed.path.startswith(expected_prefix)
    ):
        raise InstagramProviderError(
            "Meta returned an invalid Instagram pagination URL.",
            502,
        )

    params = dict(parse_qsl(parsed.query, keep_blank_values=True))
    params.pop("access_token", None)
    params["access_token"] = access_token
    url = f"{settings.facebook_graph_api_base_url.rstrip('/')}{parsed.path}"
    return _request(
        "GET",
        url,
        params=params,
        diagnostic_context=diagnostic_context,
    )


def list_media(
    instagram_user_id: str,
    access_token: str,
) -> tuple[list[dict], bool]:
    """Read pages of the authenticated user's Instagram media."""

    payload = graph_get(
        f"{instagram_user_id}/media",
        access_token,
        {
            "fields": INSTAGRAM_MEDIA_FIELDS,
            "limit": MEDIA_PAGE_SIZE,
        },
    )
    items = list(payload.get("data") or [])
    next_url = (payload.get("paging") or {}).get("next")
    pages_read = 1

    while next_url and pages_read < MAX_MEDIA_PAGES:
        payload = _next_graph_page(next_url, access_token)
        items.extend(payload.get("data") or [])
        next_url = (payload.get("paging") or {}).get("next")
        pages_read += 1

    return items, bool(next_url)


def list_media_comments(
    instagram_media_id: str,
    access_token: str,
) -> tuple[list[dict], bool]:
    """Read comments from media owned by an assigned Instagram account."""

    fields = "id,text,username,timestamp,like_count"
    payload = graph_get(
        f"{instagram_media_id}/comments",
        access_token,
        {"fields": fields, "limit": 50},
    )
    comments = list(payload.get("data") or [])
    next_url = (payload.get("paging") or {}).get("next")
    pages_read = 1
    while next_url and pages_read < MAX_COMMENT_PAGES:
        payload = _next_graph_page(next_url, access_token)
        comments.extend(payload.get("data") or [])
        next_url = (payload.get("paging") or {}).get("next")
        pages_read += 1
    return comments, bool(next_url)


def reply_to_comment(
    instagram_media_id: str,
    instagram_comment_id: str,
    access_token: str,
    message: str,
) -> dict:
    """Reply only when Meta confirms the comment belongs to this media."""

    comment = _unwrap_payload(
        graph_get(
            instagram_comment_id,
            access_token,
            {"fields": "id,media{id}"},
        )
    )
    media = comment.get("media")
    if (
        str(comment.get("id") or "") != instagram_comment_id
        or not isinstance(media, dict)
        or str(media.get("id") or "") != instagram_media_id
    ):
        raise InstagramProviderError(
            "The Instagram comment does not belong to the selected media.",
            404,
        )
    return graph_post(
        f"{instagram_comment_id}/replies",
        access_token,
        {"message": message},
    )


def publish_photo(
    instagram_user_id: str,
    access_token: str,
    image_url: str,
    caption: str = "",
) -> dict:
    """Publish a single JPEG hosted at a public HTTPS URL."""

    parsed_image_url = urlsplit(image_url)
    if (
        parsed_image_url.scheme != "https"
        or not parsed_image_url.netloc
        or parsed_image_url.username
        or parsed_image_url.password
    ):
        raise InstagramProviderError(
            "Instagram publishing requires a public HTTPS image URL.",
            400,
        )
    container = _unwrap_payload(
        graph_post(
            f"{instagram_user_id}/media",
            access_token,
            {"image_url": image_url, "caption": caption},
        )
    )
    container_id = str(container.get("id") or "").strip()
    if not container_id:
        raise InstagramProviderError(
            "Meta did not return an Instagram media container ID.",
            502,
        )
    published = _unwrap_payload(
        graph_post(
            f"{instagram_user_id}/media_publish",
            access_token,
            {"creation_id": container_id},
        )
    )
    media_id = str(published.get("id") or "").strip()
    if not media_id:
        raise InstagramProviderError(
            "Meta did not return a published Instagram media ID.",
            502,
        )
    return {"container_id": container_id, "media_id": media_id}


def _int(value) -> int:
    try:
        return max(0, int(float(value or 0)))
    except (TypeError, ValueError):
        return 0


def _insight_values(payload: dict) -> dict:
    output = {}

    for item in payload.get("data", []) or []:
        name = item.get("name")
        value = item.get("total_value", {}).get("value")

        if value is None:
            values = item.get("values") or []
            if values:
                value = values[-1].get("value")

        if name is not None and value is not None:
            output[name] = _int(value)

    return output


def sync_instagram_account(
    db,
    account,
    access_token: str,
    instagram_user_id: str | None = None,
    granted_permissions: list[str] | tuple[str, ...] | None = None,
) -> dict:
    """Fetch Instagram profile, media and available insights."""

    if not instagram_user_id:
        raise InstagramProviderError(
            "Instagram account ID is missing. Reconnect the account.",
            409,
        )

    profile = get_profile(access_token, instagram_user_id)

    user_id = str(profile["id"])
    if str(instagram_user_id) != user_id:
        raise InstagramProviderError(
            "The saved Instagram account ID does not match the profile. "
            "Reconnect the Instagram account.",
            409,
        )
    username = (
        profile.get("username")
        or account.handle.lstrip("@")
    )

    old_followers = account.followers_count or 0
    previously_synced = bool(
        account.is_connected and account.last_synced_at
    )

    followers_value = profile.get("followers_count")
    followers_available = followers_value is not None

    current_followers = (
        _int(followers_value)
        if followers_available
        else old_followers
    )

    candidate_handle = f"@{username.lstrip('@')}"[:120]
    handle_conflict = False
    if candidate_handle != account.handle:
        handle_owner = (
            db.query(SocialAccount.id)
            .filter(
                SocialAccount.platform == "Instagram",
                SocialAccount.handle == candidate_handle,
                SocialAccount.id != account.id,
            )
            .first()
        )
        handle_conflict = handle_owner is not None
        if not handle_conflict:
            account.handle = candidate_handle

    account.profile_url = (
        f"https://www.instagram.com/{username.lstrip('@')}/"
    )
    account.followers_count = current_followers
    account.is_connected = True

    now = datetime.now(timezone.utc)
    account.last_synced_at = now

    media_items, pagination_truncated = list_media(
        user_id,
        access_token,
    )
    warnings = (
        [
            f"Instagram media pagination stopped after {MAX_MEDIA_PAGES} "
            "pages; sync again later to continue."
        ]
        if pagination_truncated
        else []
    )
    if handle_conflict:
        warnings.append(
            "The Instagram username is already used by another connected "
            "account; the existing account handle was retained."
        )
    synced_count = 0
    media_insights_available = False
    insight_permission_missing = (
        granted_permissions is not None
        and "instagram_manage_insights" not in granted_permissions
    )
    insight_warning = insight_permission_missing

    for item in media_items:
        media_id = str(item.get("id") or "")

        if not media_id:
            continue

        post = (
            db.query(ContentPost)
            .filter_by(external_post_id=media_id)
            .one_or_none()
        )

        if post is not None and post.social_account_id != account.id:
            warnings.append(
                "Media item linked to another account was skipped."
            )
            continue

        if post is None:
            post = ContentPost(
                social_account_id=account.id,
                external_post_id=media_id,
                title=(
                    item.get("caption")
                    or item.get("media_product_type")
                    or item.get("media_type")
                    or "Instagram media"
                )[:250],
                content_type=str(
                    item.get("media_product_type")
                    or item.get("media_type")
                    or "Post"
                ),
            )

            db.add(post)
            db.flush()

        else:
            post.title = (
                item.get("caption")
                or item.get("media_product_type")
                or item.get("media_type")
                or "Instagram media"
            )[:250]

            post.content_type = str(
                item.get("media_product_type")
                or item.get("media_type")
                or post.content_type
            )

        post.post_url = item.get("permalink")
        post.published_at = None

        if item.get("timestamp"):
            try:
                post.published_at = datetime.fromisoformat(
                    str(item["timestamp"]).replace("Z", "+00:00")
                )
            except ValueError:
                pass

        raw = {
            "views": _int(
                item.get("views") or item.get("video_views")
            ),
            "likes": _int(item.get("like_count")),
            "comments": _int(item.get("comments_count")),
            "shares": 0,
            "saves": 0,
            "reach": 0,
            "impressions": 0,
        }

        item_insights = {}

        can_read_insights = not insight_permission_missing
        if not can_read_insights:
            insight_warning = True
        else:
            try:
                insight_metrics = [
                    "reach",
                    "saved",
                    "shares",
                    "total_interactions",
                ]
                if str(item.get("media_type") or "").upper() in {
                    "VIDEO",
                    "REELS",
                }:
                    insight_metrics.append("views")

                insight = graph_get(
                    f"{media_id}/insights",
                    access_token,
                    {
                        "metric": ",".join(insight_metrics),
                        "period": "lifetime",
                    },
                )

                item_insights = _insight_values(insight)

                raw["reach"] = item_insights.get("reach", 0)
                raw["saves"] = item_insights.get("saved", 0)
                raw["shares"] = item_insights.get("shares", 0)
                raw["views"] = item_insights.get(
                    "views",
                    raw["views"],
                )

                media_insights_available = (
                    media_insights_available or bool(item_insights)
                )

            except InstagramProviderError as exc:
                if exc.status_code == 401:
                    raise
                insight_warning = True

        available = []

        if item.get("like_count") is not None:
            available.append("likes")

        if item.get("comments_count") is not None:
            available.append("comments")

        if (
            "views" in item_insights
            or item.get("views") is not None
            or item.get("video_views") is not None
        ):
            available.append("views")

        for metric_name, source_name in (
            ("shares", "shares"),
            ("saves", "saved"),
            ("reach", "reach"),
        ):
            if source_name in item_insights:
                available.append(metric_name)

        snapshot = (
            db.query(ContentSnapshot)
            .filter_by(content_post_id=post.id)
            .one_or_none()
        )

        today_row = (
            db.query(ContentMetric)
            .filter_by(
                content_post_id=post.id,
                recorded_on=date.today(),
            )
            .one_or_none()
        )

        if snapshot is not None:
            deltas = {
                "views": (
                    max(raw["views"] - snapshot.latest_views, 0)
                    if "views" in available else 0
                ),
                "likes": (
                    max(raw["likes"] - snapshot.latest_likes, 0)
                    if "likes" in available else 0
                ),
                "comments": (
                    max(raw["comments"] - snapshot.latest_comments, 0)
                    if "comments" in available else 0
                ),
                "shares": (
                    max(raw["shares"] - snapshot.latest_shares, 0)
                    if "shares" in available else 0
                ),
                "saves": (
                    max(raw["saves"] - snapshot.latest_saves, 0)
                    if "saves" in available else 0
                ),
                "reach": (
                    max(raw["reach"] - snapshot.latest_reach, 0)
                    if "reach" in available else 0
                ),
                "impressions": (
                    max(
                        raw["impressions"]
                        - snapshot.latest_impressions,
                        0,
                    )
                    if "impressions" in available else 0
                ),
            }

            if today_row is None:
                today_row = ContentMetric(
                    content_post_id=post.id,
                    recorded_on=date.today(),
                    metrics_available=available,
                    **deltas,
                )

                db.add(today_row)

            else:
                for field, value in deltas.items():
                    setattr(
                        today_row,
                        field,
                        int(getattr(today_row, field) or 0) + value,
                    )

                today_row.metrics_available = sorted(
                    set(today_row.metrics_available or [])
                    | set(available)
                )

            denominator = (
                today_row.views
                or today_row.reach
                or today_row.impressions
                or 0
            )

            today_row.engagement_rate = (
                round(
                    (
                        today_row.likes
                        + today_row.comments
                        + today_row.shares
                        + today_row.saves
                    ) * 100 / denominator,
                    2,
                )
                if denominator else 0.0
            )

        elif today_row is None:
            # First sync establishes a baseline. Lifetime totals are
            # deliberately not treated as today's engagement.
            today_row = ContentMetric(
                content_post_id=post.id,
                recorded_on=date.today(),
            )

            db.add(today_row)
            today_row.engagement_rate = 0.0

        if snapshot is None:
            snapshot = ContentSnapshot(
                content_post_id=post.id
            )
            db.add(snapshot)

        snapshot.latest_views = raw["views"]
        snapshot.latest_likes = raw["likes"]
        snapshot.latest_comments = raw["comments"]
        snapshot.latest_shares = raw["shares"]
        snapshot.latest_saves = raw["saves"]
        snapshot.latest_reach = raw["reach"]
        snapshot.latest_impressions = raw["impressions"]
        snapshot.metrics_available = available
        snapshot.fetched_at = now
        snapshot.source = "instagram_unified_login"

        synced_count += 1

    account_metric = (
        db.query(AccountMetric)
        .filter_by(
            social_account_id=account.id,
            recorded_on=date.today(),
        )
        .one_or_none()
    )

    if account_metric is None:
        account_metric = AccountMetric(
            social_account_id=account.id,
            recorded_on=date.today(),
            followers_count=(
                current_followers if followers_available else None
            ),
            followers_gained=(
                max(current_followers - old_followers, 0)
                if followers_available and previously_synced else 0
            ),
            followers_lost=(
                max(old_followers - current_followers, 0)
                if followers_available and previously_synced else 0
            ),
            source="instagram_api_snapshot",
            metrics_available=(
                [
                    "followers_count",
                    "followers_gained",
                    "followers_lost",
                ]
                if followers_available and previously_synced
                else (
                    ["followers_count"]
                    if followers_available
                    else []
                )
            ),
        )

        db.add(account_metric)

    else:
        if followers_available:
            account_metric.followers_count = current_followers

            if previously_synced:
                account_metric.followers_gained += max(
                    current_followers - old_followers,
                    0,
                )

                account_metric.followers_lost += max(
                    old_followers - current_followers,
                    0,
                )

                account_metric.metrics_available = list(
                    set(account_metric.metrics_available or [])
                    | {
                        "followers_count",
                        "followers_gained",
                        "followers_lost",
                    }
                )

    audience_insight = (
        db.query(AudienceInsight)
        .filter_by(
            social_account_id=account.id,
            recorded_on=date.today(),
        )
        .one_or_none()
    )

    if audience_insight is None:
        audience_insight = AudienceInsight(
            social_account_id=account.id,
            recorded_on=date.today(),
        )

        db.add(audience_insight)

    audience_insight.active_hours = {}

    db.flush()

    return {
        "platform": "Instagram",
        "provider_account_id": user_id,
        "handle": account.handle,
        "followers": account.followers_count,
        "posts_synced": synced_count,
        "available_content_metrics": (
            ["likes", "comments"]
            + (
                ["views", "shares", "saves", "reach"]
                if media_insights_available
                else []
            )
        ),
        "unavailable_content_metrics": [
            "watch_time_seconds",
            "impressions",
            "audience_active_hours",
        ],
        "auth_method": "instagram_api_unified_login",
        "warnings": (
            warnings
            + (
                [
                    (
                        "Instagram permission instagram_manage_insights "
                        "was not granted; media insights were skipped."
                        if insight_permission_missing
                        else "Insights were unavailable for one or more media items; "
                        "check media-type support and app access."
                    )
                ]
                if insight_warning else []
            )
            + (
                []
                if media_insights_available or insight_warning
                else [
                    "Instagram media insights were not returned; "
                    "available media counts were synced."
                ]
            )
        ),
        "last_synced_at": now.isoformat(),
    }
