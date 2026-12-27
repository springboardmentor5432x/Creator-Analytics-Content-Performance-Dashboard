
"""Facebook Pages Graph API adapter; page tokens are always stored encrypted."""
from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from urllib.parse import urlencode, urlsplit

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

# Meta deprecated the standalone read_insights permission and many apps now get
# "Invalid Scopes" for pages_read_user_content. Page post/insight access is
# covered by pages_read_engagement.
FACEBOOK_SCOPES = (
    "pages_show_list",
    "pages_read_engagement",
)
FACEBOOK_DIAGNOSTIC_PERMISSIONS = (
    "pages_show_list",
    "pages_read_engagement",
    "business_management",
)


class FacebookProviderError(RuntimeError):
    def __init__(
        self,
        message: str,
        status_code: int = 502,
        *,
        provider_status_code: int | None = None,
        provider_code: int | None = None,
        provider_subcode: int | None = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.provider_status_code = provider_status_code
        self.provider_code = provider_code
        self.provider_subcode = provider_subcode

    @property
    def diagnostic_summary(self) -> str:
        details = []
        if self.provider_status_code is not None:
            details.append(f"HTTP {self.provider_status_code}")
        if self.provider_code is not None:
            details.append(f"Meta error {self.provider_code}")
        if self.provider_subcode is not None:
            details.append(f"subcode {self.provider_subcode}")
        return f"{str(self)} ({'; '.join(details)})" if details else str(self)


def _version_base() -> str:
    return (
        f"{settings.facebook_graph_api_base_url.rstrip('/')}/"
        f"{settings.meta_graph_api_version}"
    )


def build_authorization_url(state: str) -> str:
    """Build a Facebook OAuth URL with either Business Login config or scopes."""

    config_id = getattr(
        settings,
        "facebook_oauth_config_id",
        "",
    ).strip()

    params = {
        "client_id": settings.meta_oauth_client_id,
        "redirect_uri": settings.facebook_oauth_redirect_uri,
        "response_type": "code",
        "state": state,
        "auth_type": "rerequest",
    }
    if config_id:
        params["config_id"] = config_id
        params["override_default_response_type"] = "true"
    else:
        params["scope"] = ",".join(FACEBOOK_SCOPES)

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
        raise FacebookProviderError(
            "Could not reach Facebook. Check connectivity and retry.",
            502,
        ) from exc

    path = urlsplit(url).path
    if path.endswith(
        (
            "/debug_token",
            "/me",
            "/me/permissions",
            "/me/accounts",
            "/assigned_pages",
            "/owned_pages",
            "/client_pages",
            "/businesses",
        )
    ):
        logger.info(
            "Facebook Graph API %s %s returned HTTP %d",
            method,
            path,
            response.status_code,
        )

    if response.is_error:
        code = response.status_code

        provider_message = ""
        provider_code = None
        provider_subcode = None

        try:
            error_payload = response.json()
        except ValueError:
            error_payload = {}

        if isinstance(error_payload, dict):
            error = error_payload.get("error")
            if isinstance(error, dict):
                provider_code = error.get("code")
                provider_subcode = error.get("error_subcode")
                provider_message = str(
                    error.get("message")
                    or error.get("error_user_msg")
                    or ""
                ).strip()
            elif isinstance(error, str):
                provider_message = error.strip()

        if code == 401:
            message, mapped = (
                "Facebook rejected the Page token. Reconnect the Page.",
                401,
            )
        elif code == 403:
            message, mapped = (
                "Facebook Page permissions or app review are missing.",
                403,
            )
        elif code == 429:
            message, mapped = (
                "Facebook API rate limit reached. Retry later.",
                429,
            )
        else:
            message, mapped = (
                f"Facebook Graph API request failed (HTTP {code}).",
                502,
            )

        if provider_message:
            message = f"{message} Provider says: {provider_message[:300]}"

        raise FacebookProviderError(
            message,
            mapped,
            provider_status_code=code,
            provider_code=provider_code,
            provider_subcode=provider_subcode,
        )

    try:
        payload = response.json()

    except ValueError as exc:
        raise FacebookProviderError(
            "Facebook returned invalid JSON.",
            502,
        ) from exc

    if isinstance(payload, dict) and payload.get("error"):
        error = payload["error"]
        code = int(error.get("code", 0) or 0)
        provider_subcode = error.get("error_subcode")

        mapped = (
            401 if code in (190, 102)
            else 403 if code in (10, 200)
            else 502
        )

        provider_message = str(
            error.get("message")
            or error.get("error_user_msg")
            or ""
        ).strip()

        message = (
            "Facebook API rejected this request. "
            "Check Page access and granted permissions."
        )

        if provider_message:
            message = f"{message} Provider says: {provider_message[:300]}"

        raise FacebookProviderError(
            message,
            mapped,
            provider_status_code=response.status_code,
            provider_code=code,
            provider_subcode=provider_subcode,
        )

    return payload


def graph_get(
    path: str,
    access_token: str,
    params: dict | None = None,
) -> dict:
    return _request(
        "GET",
        f"{_version_base()}/{path.lstrip('/')}",
        params={
            **(params or {}),
            "access_token": access_token,
        },
    )


def _unwrap_payload(payload: dict) -> dict:
    """Unwrap Meta endpoints that return a single object in ``data``."""
    if not isinstance(payload, dict):
        return {}
    data = payload.get("data")
    if isinstance(data, list) and len(data) == 1 and isinstance(data[0], dict):
        return data[0]
    return payload


def debug_access_token(access_token: str) -> dict:
    """Inspect a Meta token via /debug_token without logging secrets."""
    if not access_token:
        raise FacebookProviderError(
            "Facebook token inspection requires an access token.",
            502,
        )
    app_access_token = (
        f"{settings.meta_oauth_client_id}|"
        f"{settings.meta_oauth_client_secret}"
    )
    response = _request(
        "GET",
        f"{_version_base()}/debug_token",
        params={
            "input_token": access_token,
            "access_token": app_access_token,
        },
    )
    data = response.get("data")
    if not isinstance(data, dict):
        raise FacebookProviderError(
            "Meta debug_token did not return token metadata.",
            502,
        )

    is_valid = data.get("is_valid") is True
    app_id = str(data.get("app_id") or "").strip()
    token_type = str(data.get("type") or "").strip().upper()
    user_id = str(data.get("user_id") or "").strip()
    expires_at = data.get("expires_at")

    scopes: list[str] = []
    seen_scopes: set[str] = set()
    for scope in data.get("scopes") or []:
        name = str(scope or "").strip()
        if name and name not in seen_scopes:
            scopes.append(name)
            seen_scopes.add(name)

    granular_scopes: dict[str, list[str]] = {}
    for entry in data.get("granular_scopes") or []:
        if not isinstance(entry, dict):
            continue
        scope_name = str(entry.get("scope") or "").strip()
        if not scope_name:
            continue
        if scope_name not in seen_scopes:
            scopes.append(scope_name)
            seen_scopes.add(scope_name)
        targets = [
            str(target_id).strip()
            for target_id in (entry.get("target_ids") or [])
            if str(target_id or "").strip()
        ]
        if targets:
            existing = granular_scopes.setdefault(scope_name, [])
            for target_id in targets:
                if target_id not in existing:
                    existing.append(target_id)

    app_id_matches = (
        not app_id
        or not settings.meta_oauth_client_id
        or app_id == str(settings.meta_oauth_client_id)
    )
    logger.info(
        "Facebook debug_token: is_valid=%s token_type=%s app_id_match=%s "
        "user_id=%s scopes=%s granular_targets=%s",
        is_valid,
        token_type or "unknown",
        app_id_matches,
        user_id or "missing",
        scopes,
        {k: len(v) for k, v in granular_scopes.items()},
    )

    if not is_valid:
        raise FacebookProviderError(
            "Meta debug_token reports that the Facebook access token is invalid.",
            401,
        )
    if not app_id_matches:
        raise FacebookProviderError(
            "Meta debug_token app_id does not match the configured Meta app.",
            403,
        )

    return {
        "is_valid": is_valid,
        "app_id": app_id,
        "token_type": token_type,
        "user_id": user_id,
        "expires_at": expires_at,
        "scopes": scopes,
        "granular_scopes": granular_scopes,
    }


def exchange_authorization_code(code: str) -> dict:
    """Exchange authorization code, inspect token type, and extend user tokens."""

    short_token = _unwrap_payload(
        _request(
            "GET",
            f"{_version_base()}/oauth/access_token",
            params={
                "client_id": settings.meta_oauth_client_id,
                "client_secret": settings.meta_oauth_client_secret,
                "redirect_uri": settings.facebook_oauth_redirect_uri,
                "code": code,
            },
        )
    )

    access_token = short_token.get("access_token")

    if not access_token:
        raise FacebookProviderError(
            "Facebook OAuth did not return an access token.",
            502,
        )

    initial_debug = debug_access_token(access_token)
    if initial_debug["token_type"] == "SYSTEM_USER":
        return {
            **short_token,
            "token_type": initial_debug["token_type"],
            "debug_token": initial_debug,
        }

    long_token = _unwrap_payload(
        _request(
            "GET",
            f"{_version_base()}/oauth/access_token",
            params={
                "grant_type": "fb_exchange_token",
                "client_id": settings.meta_oauth_client_id,
                "client_secret": settings.meta_oauth_client_secret,
                "fb_exchange_token": access_token,
            },
        )
    )

    if not long_token.get("access_token"):
        raise FacebookProviderError(
            "Facebook long-lived token exchange failed.",
            502,
        )

    final_debug = debug_access_token(long_token["access_token"])
    return {
        **long_token,
        "token_type": final_debug["token_type"] or initial_debug["token_type"],
        "debug_token": final_debug,
    }


def get_authenticated_identity(
    access_token: str,
    *,
    token_type: str | None = None,
) -> dict:
    """Return the authenticated Facebook User or System User identity from /me."""
    fields = (
        "id,name,client_business_id"
        if str(token_type or "").upper() == "SYSTEM_USER"
        else "id,name"
    )
    try:
        payload = _unwrap_payload(
            graph_get("me", access_token, {"fields": fields})
        )
    except FacebookProviderError:
        if "client_business_id" in fields:
            payload = _unwrap_payload(
                graph_get("me", access_token, {"fields": "id,name"})
            )
        else:
            raise

    identity = {
        "id": str(payload.get("id") or "").strip(),
        "name": str(payload.get("name") or "").strip(),
        "client_business_id": str(
            payload.get("client_business_id") or ""
        ).strip(),
    }
    logger.info(
        "Facebook /me identity: id=%s name=%s has_client_business_id=%s token_type=%s",
        identity["id"] or "missing",
        identity["name"] or "missing",
        bool(identity["client_business_id"]),
        token_type or "unknown",
    )
    return identity


def list_user_permissions(user_access_token: str) -> dict[str, str]:
    """Return grant statuses for the Facebook permissions relevant to Pages."""

    url = f"{_version_base()}/me/permissions"
    params = {"access_token": user_access_token}
    permissions: dict[str, str] = {}

    for _ in range(10):
        payload = _request("GET", url, params=params)
        for item in payload.get("data") or []:
            permission = item.get("permission")
            if permission in FACEBOOK_DIAGNOSTIC_PERMISSIONS:
                permissions[str(permission)] = str(
                    item.get("status") or "unknown"
                )

        next_url = (payload.get("paging") or {}).get("next")
        if not next_url:
            break
        url = next_url
        params = None

    return permissions


def _fetch_pages_edge(
    url: str,
    user_access_token: str,
    *,
    fields: str,
    fallback_fields: str | None = None,
) -> list[dict]:
    params: dict | None = {
        "fields": fields,
        "limit": 100,
        "access_token": user_access_token,
    }
    pages: list[dict] = []

    for _ in range(10):
        try:
            payload = _request(
                "GET",
                url,
                params=params,
            )
        except FacebookProviderError:
            if (
                params is not None
                and fallback_fields
                and params.get("fields") != fallback_fields
            ):
                params = {
                    **params,
                    "fields": fallback_fields,
                }
                payload = _request(
                    "GET",
                    url,
                    params=params,
                )
            else:
                raise

        pages.extend(
            item
            for item in (payload.get("data") or [])
            if isinstance(item, dict) and item.get("id")
        )

        next_url = (payload.get("paging") or {}).get("next")
        if not next_url:
            break

        url = next_url
        params = None

    return pages


def _fetch_single_page(
    page_id: str,
    access_token: str,
) -> dict:
    for fields in (
        "id,name,tasks,access_token,fan_count,link",
        "id,name,access_token,fan_count,link",
        "id,name,access_token,link",
    ):
        try:
            return _unwrap_payload(
                graph_get(page_id, access_token, {"fields": fields})
            )
        except FacebookProviderError as exc:
            if exc.provider_code == 100 and fields != "id,name,access_token,link":
                continue
            raise
    return {}


def _merge_page_records(
    pages_by_id: dict[str, dict],
    sources_by_id: dict[str, str],
    items: list[dict],
    *,
    source: str,
) -> None:
    for item in items:
        page_id = str(item.get("id") or "").strip()
        if not page_id:
            continue
        normalized = dict(item)
        if "tasks" not in normalized and "permitted_tasks" in normalized:
            normalized["tasks"] = normalized.get("permitted_tasks") or []
        sources_by_id.setdefault(page_id, source)

        existing = pages_by_id.get(page_id)
        if existing is None:
            pages_by_id[page_id] = normalized
            continue
        for key, value in normalized.items():
            if value not in (None, "", []) and existing.get(key) in (None, "", []):
                existing[key] = value


def discover_managed_pages(
    user_access_token: str,
    *,
    token_debug: dict | None = None,
    identity: dict | None = None,
    permissions: dict[str, str] | None = None,
) -> dict:
    """Discover Pages across /me/accounts and Business/granular fallbacks."""
    pages_by_id: dict[str, dict] = {}
    sources_by_id: dict[str, str] = {}
    checked_endpoints: list[str] = []
    edge_errors: dict[str, str] = {}
    target_errors: dict[str, str] = {}

    me_accounts = _fetch_pages_edge(
        f"{_version_base()}/me/accounts",
        user_access_token,
        fields="id,name,tasks,access_token,fan_count,link",
        fallback_fields="id,name,tasks,access_token,link",
    )
    checked_endpoints.append("/me/accounts")
    _merge_page_records(
        pages_by_id,
        sources_by_id,
        me_accounts,
        source="me/accounts",
    )

    token_type = str((token_debug or {}).get("token_type") or "").upper()
    me_id = str(
        (identity or {}).get("id") or (token_debug or {}).get("user_id") or ""
    ).strip()

    if not pages_by_id and token_type == "SYSTEM_USER":
        assigned_candidates = []
        if me_id and me_id.isdigit():
            assigned_candidates.append(f"/{me_id}/assigned_pages")
        assigned_candidates.append("/me/assigned_pages")

        for edge in assigned_candidates:
            checked_endpoints.append(edge)
            try:
                assigned = _fetch_pages_edge(
                    f"{_version_base()}{edge}",
                    user_access_token,
                    fields="id,name,tasks,permitted_tasks,access_token,fan_count,link",
                    fallback_fields="id,name,permitted_tasks",
                )
                _merge_page_records(
                    pages_by_id,
                    sources_by_id,
                    assigned,
                    source=edge.lstrip("/"),
                )
                if assigned:
                    break
            except FacebookProviderError as exc:
                edge_errors[edge] = exc.diagnostic_summary

    granular_scopes = (token_debug or {}).get("granular_scopes") or {}
    granular_target_ids: list[str] = []
    for scope_name in (
        "pages_show_list",
        "pages_read_engagement",
        "pages_manage_posts",
        "pages_read_user_content",
    ):
        for target_id in granular_scopes.get(scope_name) or []:
            if target_id not in granular_target_ids:
                granular_target_ids.append(target_id)

    for target_id in granular_target_ids:
        existing = pages_by_id.get(target_id)
        if existing and existing.get("access_token"):
            continue
        checked_endpoints.append(f"/{target_id}")
        try:
            page_record = _fetch_single_page(target_id, user_access_token)
            if page_record.get("id"):
                _merge_page_records(
                    pages_by_id,
                    sources_by_id,
                    [page_record],
                    source="granular_scopes",
                )
        except FacebookProviderError as exc:
            target_errors[target_id] = exc.diagnostic_summary

    business_management_granted = (
        (permissions or {}).get("business_management") == "granted"
        or "business_management" in ((token_debug or {}).get("scopes") or [])
    )
    if not pages_by_id and business_management_granted:
        checked_endpoints.append("/me/businesses")
        try:
            businesses = _fetch_pages_edge(
                f"{_version_base()}/me/businesses",
                user_access_token,
                fields="id,name",
            )
            for business in businesses:
                business_id = str(business.get("id") or "").strip()
                if not business_id:
                    continue
                for edge_name in ("owned_pages", "client_pages"):
                    edge = f"/{business_id}/{edge_name}"
                    checked_endpoints.append(edge)
                    try:
                        biz_pages = _fetch_pages_edge(
                            f"{_version_base()}{edge}",
                            user_access_token,
                            fields="id,name,tasks,access_token,fan_count,link",
                            fallback_fields="id,name,access_token,link",
                        )
                        _merge_page_records(
                            pages_by_id,
                            sources_by_id,
                            biz_pages,
                            source=f"business/{edge_name}",
                        )
                    except FacebookProviderError as exc:
                        edge_errors[edge] = exc.diagnostic_summary
        except FacebookProviderError as exc:
            edge_errors["/me/businesses"] = exc.diagnostic_summary

    # Resolve missing Page access tokens for Pages discovered via System User
    # assigned_pages or Business Manager edges.
    for page_id, page in list(pages_by_id.items()):
        if page.get("access_token"):
            continue
        source = sources_by_id.get(page_id, "me/accounts")
        if source != "me/accounts":
            try:
                resolved = _fetch_single_page(page_id, user_access_token)
                if resolved.get("id"):
                    _merge_page_records(
                        pages_by_id,
                        sources_by_id,
                        [resolved],
                        source=source,
                    )
            except FacebookProviderError as exc:
                target_errors[page_id] = exc.diagnostic_summary

        # For a System User token assigned to a Page, Meta may accept the SUAT
        # directly on Page endpoints without issuing a separate Page token.
        if not page.get("access_token") and token_type == "SYSTEM_USER":
            try:
                graph_get(f"{page_id}/posts", user_access_token, {"limit": 1})
                page["access_token"] = user_access_token
                page["_uses_system_user_token"] = True
            except FacebookProviderError as exc:
                target_errors[page_id] = exc.diagnostic_summary

    pages = list(pages_by_id.values())
    logger.info(
        "Facebook Page discovery finished: checked=%s me_accounts_count=%d "
        "total_pages=%d granular_target_ids=%s edge_errors=%s target_errors=%s",
        checked_endpoints,
        len(me_accounts),
        len(pages),
        granular_target_ids,
        edge_errors,
        target_errors,
    )
    return {
        "pages": pages,
        "diagnostics": {
            "checked_endpoints": checked_endpoints,
            "me_accounts_count": len(me_accounts),
            "granular_target_ids": granular_target_ids,
            "sources_by_page_id": sources_by_id,
            "edge_errors": edge_errors,
            "target_errors": target_errors,
        },
    }


def list_managed_pages(
    user_access_token: str,
) -> list[dict]:
    """Return authorized Pages and their Page-specific access tokens."""
    return discover_managed_pages(user_access_token)["pages"]


def get_instagram_business_account_id(
    page_id: str,
    page_access_token: str,
) -> str | None:
    """Return the Instagram professional account linked to a Facebook Page."""
    page = graph_get(
        page_id,
        page_access_token,
        {"fields": "instagram_business_account"},
    )
    instagram_account = page.get("instagram_business_account") or {}
    account_id = instagram_account.get("id")
    return str(account_id) if account_id else None


def _int(value) -> int:
    try:
        return max(0, int(float(value or 0)))
    except (TypeError, ValueError):
        return 0


def _summary_count(value) -> int:
    if not isinstance(value, dict):
        return 0

    summary = value.get("summary") or {}
    return _int(summary.get("total_count"))


def _insight_value(row: dict):
    total_value = row.get("total_value")

    if (
        isinstance(total_value, dict)
        and total_value.get("value") is not None
    ):
        return total_value.get("value")

    values = row.get("values") or []

    return values[-1].get("value") if values else None


def _snapshot_delta(
    db,
    post: ContentPost,
    current: dict,
    available: list[str],
) -> None:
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

    if snapshot is None:
        if today_row is None:
            today_row = ContentMetric(
                content_post_id=post.id,
                recorded_on=date.today(),
            )
            db.add(today_row)

        snapshot = ContentSnapshot(
            content_post_id=post.id
        )
        db.add(snapshot)

    else:
        deltas = {
            field: (
                max(
                    current[field]
                    - (
                        getattr(
                            snapshot,
                            f"latest_{field}",
                        ) or 0
                    ),
                    0,
                )
                if field in available
                else 0
            )
            for field in (
                "views",
                "likes",
                "comments",
                "shares",
                "saves",
                "reach",
                "impressions",
            )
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
                ) * 100 / denominator,
                2,
            )
            if denominator
            else 0.0
        )

    snapshot.latest_views = current["views"]
    snapshot.latest_likes = current["likes"]
    snapshot.latest_comments = current["comments"]
    snapshot.latest_shares = current["shares"]
    snapshot.latest_saves = 0
    snapshot.latest_reach = current.get("reach", 0)
    snapshot.latest_impressions = current.get("impressions", 0)
    snapshot.metrics_available = list(available)
    snapshot.fetched_at = datetime.now(timezone.utc)
    snapshot.source = "facebook_graph_api"


def sync_facebook_page(
    db,
    account,
    page_access_token: str,
) -> dict:
    """Sync one Facebook Page and its recent posts."""

    page_id = str(
        account
        and getattr(account, "_provider_account_id", "")
        or ""
    )

    if not page_id:
        raise FacebookProviderError(
            "Facebook Page ID is missing. Reconnect the Page.",
            409,
        )

    page = graph_get(
        page_id,
        page_access_token,
        {"fields": "id,name,fan_count,link"},
    )

    old_followers = account.followers_count
    followers_available = page.get("fan_count") is not None

    followers = (
        _int(page.get("fan_count"))
        if followers_available
        else old_followers
    )

    was_synced = bool(
        account.is_connected and account.last_synced_at
    )

    candidate_handle = str(
        page.get("name") or account.handle
    )[:120]
    handle_conflict = False
    if candidate_handle != account.handle:
        handle_owner = (
            db.query(SocialAccount.id)
            .filter(
                SocialAccount.platform == "Facebook",
                SocialAccount.handle == candidate_handle,
                SocialAccount.id != account.id,
            )
            .first()
        )
        handle_conflict = handle_owner is not None
        if not handle_conflict:
            account.handle = candidate_handle

    account.profile_url = (
        page.get("link") or account.profile_url
    )

    account.followers_count = followers
    account.is_connected = True

    now = datetime.now(timezone.utc)
    account.last_synced_at = now

    posts_data = graph_get(
        f"{page_id}/posts",
        page_access_token,
        {
            "fields": (
                "id,message,permalink_url,created_time,shares,"
                "likes.limit(0).summary(true),"
                "comments.limit(0).summary(true)"
            ),
            "limit": 25,
        },
    )

    warnings: list[str] = []
    if handle_conflict:
        warnings.append(
            "The Facebook Page name is already used by another connected "
            "account; the existing account handle was retained."
        )
    synced = 0

    for item in posts_data.get("data") or []:
        post_id = str(item.get("id") or "")

        if not post_id:
            continue

        post = (
            db.query(ContentPost)
            .filter_by(external_post_id=post_id)
            .one_or_none()
        )

        if (
            post is not None
            and post.social_account_id != account.id
        ):
            warnings.append(
                "A Facebook post linked to another profile was skipped."
            )
            continue

        if post is None:
            post = ContentPost(
                social_account_id=account.id,
                external_post_id=post_id,
                title=(
                    item.get("message")
                    or "Facebook Page post"
                )[:250],
                content_type="Post",
            )

            db.add(post)
            db.flush()

        else:
            post.title = (
                item.get("message")
                or "Facebook Page post"
            )[:250]

        post.post_url = item.get("permalink_url")

        try:
            published = item.get("created_time")

            post.published_at = (
                datetime.fromisoformat(
                    published.replace("Z", "+00:00")
                )
                if published
                else None
            )

        except (ValueError, AttributeError):
            post.published_at = None

        likes = _summary_count(item.get("likes"))
        comments = _summary_count(item.get("comments"))

        shares_raw = item.get("shares")
        shares = (
            _int(shares_raw.get("count"))
            if isinstance(shares_raw, dict)
            else 0
        )

        current = {
            "views": 0,
            "likes": likes,
            "comments": comments,
            "shares": shares,
            "saves": 0,
            "reach": 0,
            "impressions": 0,
        }

        available = ["likes", "comments"]

        if isinstance(shares_raw, dict):
            available.append("shares")

        try:
            # Current Meta media-view metrics; legacy impression metrics
            # are no longer used here.
            insights = graph_get(
                f"{post_id}/insights",
                page_access_token,
                {
                    "metric": (
                        "post_media_view,"
                        "post_total_media_view_unique"
                    ),
                },
            )

            for row in insights.get("data") or []:
                name = row.get("name")
                value = _insight_value(row)

                if value is None:
                    continue

                if name in {"post_media_view", "post_impressions"}:
                    current["views"] = _int(value)
                    available.append("views")
                    if name == "post_impressions":
                        current["impressions"] = _int(value)
                        available.append("impressions")

                elif name in {
                    "post_total_media_view_unique",
                    "post_impressions_unique",
                }:
                    current["reach"] = _int(value)
                    available.append("reach")

        except FacebookProviderError:
            warnings.append(
                "Some Facebook post media-view Insights were unavailable "
                "for this Page or app permission level."
            )

        _snapshot_delta(
            db,
            post,
            current,
            sorted(set(available)),
        )

        synced += 1

    account_metric = (
        db.query(AccountMetric)
        .filter_by(
            social_account_id=account.id,
            recorded_on=date.today(),
        )
        .one_or_none()
    )

    gained = (
        max(followers - old_followers, 0)
        if followers_available and was_synced
        else 0
    )

    lost = (
        max(old_followers - followers, 0)
        if followers_available and was_synced
        else 0
    )

    if account_metric is None:
        account_metric = AccountMetric(
            social_account_id=account.id,
            recorded_on=date.today(),
            followers_count=(
                followers if followers_available else None
            ),
            followers_gained=gained,
            followers_lost=lost,
            source="facebook_graph_api_snapshot",
            metrics_available=(
                [
                    "followers_count",
                    "followers_gained",
                    "followers_lost",
                ]
                if followers_available and was_synced
                else (
                    ["followers_count"]
                    if followers_available
                    else []
                )
            ),
        )

        db.add(account_metric)

    elif followers_available:
        account_metric.followers_count = followers

        if was_synced:
            account_metric.followers_gained += gained
            account_metric.followers_lost += lost

    audience = (
        db.query(AudienceInsight)
        .filter_by(
            social_account_id=account.id,
            recorded_on=date.today(),
        )
        .one_or_none()
    )

    if audience is None:
        db.add(
            AudienceInsight(
                social_account_id=account.id,
                recorded_on=date.today(),
            )
        )

    db.flush()

    return {
        "platform": "Facebook",
        "provider_account_id": page_id,
        "handle": account.handle,
        "followers": account.followers_count,
        "posts_synced": synced,
        "available_content_metrics": [
            "likes",
            "comments",
            "shares",
            "views",
            "reach",
        ],
        "unavailable_content_metrics": [
            "legacy impressions",
            "video watch time",
            "audience demographics",
        ],
        "warnings": warnings + [
            (
                "Page Insights depend on app review, granted permissions "
                "and current Graph API metric availability."
            ),
            (
                "First sync saves a cumulative baseline; daily deltas "
                "begin on later syncs."
            ),
        ],
        "last_synced_at": now.isoformat(),
    }
