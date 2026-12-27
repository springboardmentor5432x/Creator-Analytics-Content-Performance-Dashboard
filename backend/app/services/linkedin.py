"""LinkedIn Community Management API adapter."""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote, urlencode

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

POST_LIST_RESTRICTED_MESSAGE = (
    "Individual personal post retrieval requires approved r_member_social/Community Management API access. "
    "Your aggregate creator analytics are still available."
)

_METRIC_QUERY_TYPES = {
    "IMPRESSION": "impressions",
    "MEMBERS_REACHED": "members_reached",
    "REACTION": "reactions",
    "COMMENT": "comments",
    "RESHARE": "reshares",
}


class LinkedInCommunityProviderError(RuntimeError):
    def __init__(
        self,
        message: str,
        status_code: int = 502,
        error_details=None,
        provider_message: str | None = None,
        request_url: str | None = None,
        request_params: dict | None = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.error_details = error_details
        self.provider_message = provider_message
        self.request_url = request_url
        self.request_params = dict(request_params or {}) if request_params is not None else None


def community_scopes() -> list[str]:
    return [part.strip() for part in settings.linkedin_community_oauth_scopes.split() if part.strip()]


def build_community_authorization_url(state: str) -> str:
    params = {
        "response_type": "code",
        "client_id": settings.linkedin_community_client_id,
        "redirect_uri": settings.linkedin_community_redirect_uri,
        "state": state,
        "scope": " ".join(community_scopes()),
    }
    return f"{settings.linkedin_community_oauth_authorize_url}?{urlencode(params)}"


def _log_api(endpoint: str, status: int | str, category: str, provider_message: str = "", correlation_id: str | None = None) -> None:
    logger.info(
        "linkedin_community_api endpoint=%s status=%s category=%s provider_message=%s correlation_id=%s",
        endpoint,
        status,
        category,
        (provider_message or "")[:300],
        correlation_id or "",
    )


def _v2_request(method: str, path: str, *, params=None, data=None, bearer=None) -> dict:
    endpoint = path if path.startswith("http") else f"v2/{path.lstrip('/')}"
    headers = {"Accept": "application/json"}
    if bearer:
        headers["Authorization"] = f"Bearer {bearer}"
        headers["X-Restli-Protocol-Version"] = "2.0.0"
    url = (
        path
        if path.startswith("http://") or path.startswith("https://")
        else f"{settings.linkedin_community_api_base_url.rstrip('/')}/{path.lstrip('/')}"
    )
    try:
        with httpx.Client(timeout=settings.http_timeout_seconds) as client:
            response = client.request(method, url, params=params, data=data, headers=headers)
    except httpx.TimeoutException as exc:
        _log_api(endpoint, "timeout", "network_timeout")
        raise LinkedInCommunityProviderError("LinkedIn request timed out. Retry later.", 504) from exc
    except httpx.RequestError as exc:
        _log_api(endpoint, "network_error", "network_error", str(exc))
        raise LinkedInCommunityProviderError("Could not reach LinkedIn. Check connectivity and retry.", 502) from exc
    correlation_id = response.headers.get("x-li-uuid") or response.headers.get("x-restli-id")
    provider_message = ""
    try:
        payload = response.json()
        if isinstance(payload, dict):
            provider_message = str(payload.get("message") or payload.get("error_description") or payload.get("error") or "")
    except ValueError:
        payload = {}
    if response.is_error:
        status = response.status_code
        if status == 400:
            message, mapped, category = "LinkedIn rejected the request.", 400, "bad_request"
        elif status == 401:
            message, mapped, category = "LinkedIn rejected the Community access token. Reconnect the account.", 401, "unauthorized"
        elif status == 403:
            message, mapped, category = "LinkedIn Community API permission or product access is missing.", 403, "forbidden"
        elif status == 429:
            message, mapped, category = "LinkedIn API rate limit reached. Retry later.", 429, "rate_limited"
        else:
            message, mapped, category = f"LinkedIn API request failed (HTTP {status}).", 502, "provider_error"
        _log_api(endpoint, status, category, provider_message, correlation_id)
        if provider_message:
            message = f"{message} Provider says: {provider_message[:300]}"
        raise LinkedInCommunityProviderError(message, mapped)
    _log_api(endpoint, response.status_code, "success", "", correlation_id)
    if not isinstance(payload, dict):
        raise LinkedInCommunityProviderError("LinkedIn returned an unexpected response format.", 502)
    return payload


_RESTLI_LITERAL_PARAMS = {"dateRange", "entity"}


def _encode_restli_query(params: dict | None = None) -> str:
    if not params:
        return ""
    parts = []
    for key, value in params.items():
        if value is None:
            continue
        encoded_key = quote(str(key), safe="")
        # LinkedIn Rest.li 2.0 endpoints (e.g. memberCreatorPostAnalytics) reject
        # percent-encoded parentheses/colons in tuple parameters like dateRange.
        safe_chars = "():," if key in _RESTLI_LITERAL_PARAMS else ""
        encoded_value = quote(str(value), safe=safe_chars)
        parts.append(f"{encoded_key}={encoded_value}")
    return "&".join(parts)


def _redacted_request_url(url: str, params: dict | None = None) -> str:
    # Build the final encoded URL as the HTTP client would send it (no auth headers).
    try:
        query = _encode_restli_query(params)
        return f"{url}?{query}" if query else url
    except Exception:
        return url


def _rest_request(path: str, access_token: str, params: dict | None = None) -> dict:
    endpoint = path if path.startswith("rest/") or path.startswith("v2/") else f"rest/{path.lstrip('/')}"
    base_url = (
        path
        if path.startswith("http://") or path.startswith("https://")
        else f"{settings.linkedin_community_api_base_url.rstrip('/')}/{path.lstrip('/')}"
    )
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Linkedin-Version": settings.linkedin_community_api_version,
        "X-Restli-Protocol-Version": "2.0.0",
        "Accept": "application/json",
    }
    request_url = _redacted_request_url(base_url, params)
    try:
        with httpx.Client(timeout=settings.http_timeout_seconds) as client:
            response = client.get(request_url, headers=headers)
    except httpx.TimeoutException as exc:
        _log_api(endpoint, "timeout", "network_timeout")
        raise LinkedInCommunityProviderError(
            "LinkedIn request timed out. Retry later.",
            504,
            provider_message="timeout",
            request_url=request_url,
            request_params=params,
        ) from exc
    except httpx.RequestError as exc:
        _log_api(endpoint, "network_error", "network_error", str(exc))
        raise LinkedInCommunityProviderError(
            "Could not reach LinkedIn. Check connectivity and retry.",
            502,
            provider_message=str(exc),
            request_url=request_url,
            request_params=params,
        ) from exc

    correlation_id = response.headers.get("x-li-uuid") or response.headers.get("x-restli-id")
    provider_message = ""
    error_details = None
    payload: dict = {}
    if response.content:
        try:
            decoded = response.json()
            if isinstance(decoded, dict):
                payload = decoded
                provider_message = str(decoded.get("message") or decoded.get("error_description") or decoded.get("error") or "")
                error_details = decoded.get("errorDetails")
            elif isinstance(decoded, list):
                payload = {"elements": decoded}
        except ValueError:
            payload = {}

    if response.is_error:
        status = response.status_code
        if status == 400:
            base_message, mapped, category = "LinkedIn rejected the request.", 400, "bad_request"
        elif status == 401:
            base_message, mapped, category = "LinkedIn rejected the Community access token. Reconnect the account.", 401, "unauthorized"
        elif status == 403:
            base_message, mapped, category = "LinkedIn API permission or product access is missing.", 403, "forbidden"
        elif status == 429:
            base_message, mapped, category = "LinkedIn API rate limit reached. Retry later.", 429, "rate_limited"
        else:
            base_message, mapped, category = f"LinkedIn API request failed (HTTP {status}).", 502, "provider_error"
        details_text = ""
        if error_details is not None:
            try:
                details_text = str(error_details)
            except Exception:
                details_text = "<unprintable errorDetails>"
        log_message = provider_message
        if details_text:
            log_message = f"{provider_message} errorDetails={details_text[:300]}".strip()
        _log_api(endpoint, status, category, log_message, correlation_id)
        message = base_message
        if provider_message:
            message = f"{message} Provider says: {provider_message[:300]}"
        if error_details is not None:
            message = f"{message} errorDetails: {details_text[:500]}"
        raise LinkedInCommunityProviderError(
            message,
            mapped,
            error_details=error_details,
            provider_message=provider_message or None,
            request_url=request_url,
            request_params=params,
        )

    _log_api(endpoint, response.status_code, "success", "", correlation_id)
    return payload


def exchange_community_authorization_code(code: str) -> dict:
    payload = _v2_request(
        "POST",
        settings.linkedin_community_oauth_token_url,
        data={
            "grant_type": "authorization_code",
            "code": code,
            "client_id": settings.linkedin_community_client_id,
            "client_secret": settings.linkedin_community_client_secret,
            "redirect_uri": settings.linkedin_community_redirect_uri,
        },
    )
    if not payload.get("access_token"):
        raise LinkedInCommunityProviderError("LinkedIn OAuth did not return an access token.", 502)
    return payload


def refresh_community_access_token(refresh_token: str) -> dict:
    payload = _v2_request(
        "POST",
        settings.linkedin_community_oauth_token_url,
        data={
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": settings.linkedin_community_client_id,
            "client_secret": settings.linkedin_community_client_secret,
            "redirect_uri": settings.linkedin_community_redirect_uri,
        },
    )
    if not payload.get("access_token"):
        raise LinkedInCommunityProviderError("LinkedIn OAuth did not return an access token.", 502)
    return payload


def get_community_profile(access_token: str) -> dict:
    projection = "(id,localizedFirstName,localizedLastName,localizedHeadline,profilePicture(displayImage~:playableStreams))"
    payload = _v2_request(
        "GET",
        "v2/me",
        params={"projection": projection},
        bearer=access_token,
    )
    member_id = str(payload.get("id") or "")
    first_name = str(payload.get("localizedFirstName") or "")
    last_name = str(payload.get("localizedLastName") or "")
    image_url = None
    picture = payload.get("profilePicture") or {}
    display = picture.get("displayImage~") if isinstance(picture, dict) else None
    if isinstance(display, dict):
        for element in display.get("elements") or []:
            identifiers = element.get("identifiers") or [] if isinstance(element, dict) else []
            for identifier in identifiers:
                if isinstance(identifier, dict) and identifier.get("identifier"):
                    image_url = str(identifier["identifier"])
                    break
            if image_url:
                break
    if not member_id:
        raise LinkedInCommunityProviderError("LinkedIn profile response did not contain the member ID.", 502)
    return {
        "provider_account_id": member_id,
        "member_id": member_id,
        "first_name": first_name,
        "last_name": last_name,
        "full_name": " ".join(part for part in (first_name, last_name) if part).strip(),
        "headline": str(payload.get("localizedHeadline") or ""),
        "profile_picture_url": image_url,
    }


def get_connections_count(access_token: str, member_id: str) -> int | None:
    encoded_urn = quote(f"urn:li:person:{member_id}", safe="")
    payload = _v2_request(
        "GET",
        f"v2/connections/{encoded_urn}",
        bearer=access_token,
    )
    value = payload.get("firstDegreeSize")
    if value is None:
        return None
    try:
        return max(0, int(float(value)))
    except (TypeError, ValueError):
        return None


def _numeric(value) -> int | None:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, dict):
        for key in ("count", "value", "metricValue"):
            if key in value:
                found = _numeric(value.get(key))
                if found is not None:
                    return found
        return None
    try:
        if value is None:
            return None
        return max(0, int(float(value)))
    except (TypeError, ValueError):
        return None


def _metric_type_matches(item: dict, query_type: str, key: str) -> bool:
    metric_type = item.get("metricType")
    candidates = {query_type, key, key.upper()}
    if isinstance(metric_type, str):
        return metric_type in candidates
    if isinstance(metric_type, dict):
        for field in ("com.linkedin.voyager.analytics.MetricType", "metricType", "name", "type", "value"):
            value = metric_type.get(field)
            if isinstance(value, str) and value in candidates:
                return True
    return False


def _extract_metric(payload: dict, query_type: str | None = None, key: str | None = None) -> int | None:
    elements = payload.get("elements")
    if isinstance(elements, list):
        # Prefer element whose metricType matches the requested query/metric.
        if query_type or key:
            for element in elements:
                if not isinstance(element, dict):
                    continue
                if query_type and key and not _metric_type_matches(element, query_type, key):
                    continue
                for field in ("count", "value", "metricValue"):
                    found = _numeric(element.get(field))
                    if found is not None:
                        return found
        for element in elements:
            if not isinstance(element, dict):
                continue
            for field in ("count", "value", "metricValue", "impressions", "membersReached", "reactions", "comments", "reshares"):
                found = _numeric(element.get(field))
                if found is not None:
                    return found
    for field in ("count", "value", "metricValue", "impressions", "membersReached", "reactions", "comments", "reshares"):
        found = _numeric(payload.get(field))
        if found is not None:
            return found
    return None


def get_member_creator_analytics(access_token: str) -> dict:
    metrics: dict[str, int | None] = {}
    warnings: list[str] = []
    for query_type, key in _METRIC_QUERY_TYPES.items():
        endpoint = "rest/memberCreatorPostAnalytics"
        try:
            payload = _rest_request(
                endpoint,
                access_token,
                {"q": "me", "queryType": query_type, "aggregation": "TOTAL"},
            )
            metrics[key] = _extract_metric(payload, query_type=query_type, key=key)
        except LinkedInCommunityProviderError as exc:
            metrics[key] = None
            warnings.append(f"{key}: {exc}")
            _log_api(endpoint, exc.status_code, "partial_failure", str(exc))
    return {"metrics": metrics, "warnings": warnings}


def _date_range_param(start: date, end: date) -> str:
    # LinkedIn memberCreatorPostAnalytics expects a complete DateRange value.
    start_part = f"(year:{start.year},month:{start.month},day:{start.day})"
    end_part = f"(year:{end.year},month:{end.month},day:{end.day})"
    return f"(start:{start_part},end:{end_part})"


def _fetch_paginated_daily_elements(
    endpoint: str,
    access_token: str,
    params: dict,
    *,
    page_size: int = 50,
    max_pages: int = 5,
) -> list[dict]:
    """Fetch paginated elements for DAILY analytics requests."""
    elements: list[dict] = []
    start = 0
    for _ in range(max_pages):
        page_params = {**params, "start": start, "count": page_size}
        payload = _rest_request(endpoint, access_token, page_params)
        page_elements = payload.get("elements")
        if not isinstance(page_elements, list) or not page_elements:
            break
        elements.extend(item for item in page_elements if isinstance(item, dict))
        paging = payload.get("paging") or {}
        total = paging.get("total")
        if isinstance(total, int) and start + len(page_elements) >= total:
            break
        if len(page_elements) < page_size:
            break
        start += len(page_elements)
    return elements


def get_member_creator_daily_analytics(access_token: str, days: int = 30) -> dict:
    """Fetch DAILY aggregation for supported metrics (IMPRESSION, REACTION, COMMENT, RESHARE).

    MEMBERS_REACHED is intentionally excluded (not supported with DAILY by spec).
    Diagnostic fallback (tested separately, recorded):
      A. DAILY with dynamic start and end dates.
      B. DAILY without dateRange (lifetime daily data).
    TOTAL analytics are unaffected. Failures are partial/non-fatal and do not fabricate data.
    """
    today = date.today()
    window_days = max(1, int(days or 30))
    # Dynamic date range. Never future, never hardcoded.
    start = today - timedelta(days=window_days)
    endpoint = "rest/memberCreatorPostAnalytics"
    base_params = {"q": "me", "aggregation": "DAILY"}
    page_size = min(max(window_days + 2, 30), 100)
    approaches = [
        {
            "id": "A_complete_date_range",
            "label": "DAILY with dynamic start and end dates",
            "params_extra": {"dateRange": _date_range_param(start, today)},
        },
        {
            "id": "B_no_date_range",
            "label": "DAILY without dateRange (lifetime daily data)",
            "params_extra": {},
        },
    ]
    daily_metrics = ["IMPRESSION", "REACTION", "COMMENT", "RESHARE"]
    series: dict[str, list[dict]] = {_METRIC_QUERY_TYPES[m]: [] for m in daily_metrics}
    warnings: list[str] = []
    attempts: list[dict] = []
    selected_approach: str | None = None

    def _record_attempt(approach: dict, query_type: str, params: dict, exc: LinkedInCommunityProviderError | None = None, success: bool = False):
        rec = {
            "approach": approach["id"],
            "label": approach["label"],
            "queryType": query_type,
            "params": dict(params),
            "request_url": (exc.request_url if exc else _redacted_request_url(
                f"{settings.linkedin_community_api_base_url.rstrip('/')}/{endpoint}", params
            )),
            "success": success,
        }
        if exc is not None:
            rec.update({
                "http_status": exc.status_code,
                "provider_message": exc.provider_message,
                "errorDetails": exc.error_details,
                "message": str(exc),
            })
        attempts.append(rec)

    # Probe with IMPRESSION to determine which request form succeeds (A then B).
    probe_query_type = "IMPRESSION"
    probe_key = _METRIC_QUERY_TYPES[probe_query_type]
    working_params_extra: dict | None = None
    probe_failures: list[dict] = []
    for approach in approaches:
        params = {**base_params, "queryType": probe_query_type, **approach["params_extra"]}
        try:
            elements = _fetch_paginated_daily_elements(
                endpoint,
                access_token,
                params,
                page_size=page_size,
            )
            _record_attempt(approach, probe_query_type, params, success=True)
            series[probe_key] = _extract_daily_series({"elements": elements}, query_type=probe_query_type, key=probe_key)
            selected_approach = approach["id"]
            working_params_extra = dict(approach["params_extra"])
            break
        except LinkedInCommunityProviderError as exc:
            _record_attempt(approach, probe_query_type, params, exc=exc, success=False)
            probe_failures.append({"approach": approach, "params": params, "exc": exc})
            _log_api(endpoint, exc.status_code, "daily_probe_failed", str(exc))

    if selected_approach is None:
        # Both A and B failed for the probe; preserve actual HTTP status, provider message and errorDetails.
        for failure in probe_failures:
            exc = failure["exc"]
            warnings.append(
                f"daily_impressions [{failure['approach']['id']}] HTTP {exc.status_code}: "
                f"{exc.provider_message or str(exc)} | errorDetails: {exc.error_details}"
            )
        # Do not hide original provider error; surface primary (A) as canonical failure context.
        primary = probe_failures[0]["exc"] if probe_failures else None
        if primary is not None:
            warnings.append(
                f"daily_impressions: request rejected (HTTP {primary.status_code}). "
                f"Provider message: {primary.provider_message or 'n/a'}. errorDetails: {primary.error_details}"
            )
        # Remaining metrics unavailable under same rejected request forms.
        for query_type in daily_metrics[1:]:
            key = _METRIC_QUERY_TYPES[query_type]
            series[key] = []
            if primary is not None:
                warnings.append(
                    f"daily_{key}: not fetched because daily request form was rejected "
                    f"(HTTP {primary.status_code}, provider: {primary.provider_message or 'n/a'})"
                )
        return {
            "series": series,
            "warnings": warnings,
            "start": start.isoformat(),
            "end": today.isoformat(),
            "selected_approach": selected_approach,
            "attempts": attempts,
            "request_params_example": attempts[0]["params"] if attempts else None,
        }

    # Fetch remaining supported metrics using the approach that succeeded for IMPRESSION.
    for query_type in daily_metrics[1:]:
        key = _METRIC_QUERY_TYPES[query_type]
        params = {**base_params, "queryType": query_type, **(working_params_extra or {})}
        try:
            elements = _fetch_paginated_daily_elements(
                endpoint,
                access_token,
                params,
                page_size=page_size,
            )
            series[key] = _extract_daily_series({"elements": elements}, query_type=query_type, key=key)
            attempts.append({
                "approach": selected_approach,
                "label": next(a["label"] for a in approaches if a["id"] == selected_approach),
                "queryType": query_type,
                "params": dict(params),
                "request_url": _redacted_request_url(
                    f"{settings.linkedin_community_api_base_url.rstrip('/')}/{endpoint}", params
                ),
                "success": True,
            })
        except LinkedInCommunityProviderError as exc:
            series[key] = []
            _record_attempt({"id": selected_approach, "label": ""}, query_type, params, exc=exc, success=False)
            warnings.append(
                f"daily_{key}: HTTP {exc.status_code} provider: {exc.provider_message or 'n/a'} errorDetails: {exc.error_details}"
            )
            _log_api(endpoint, exc.status_code, "partial_failure", str(exc))

    return {
        "series": series,
        "warnings": warnings,
        "start": start.isoformat(),
        "end": today.isoformat(),
        "selected_approach": selected_approach,
        "attempts": attempts,
        "request_params_example": {**base_params, "queryType": "IMPRESSION", **(working_params_extra or {})},
    }


def _extract_daily_series(payload: dict, query_type: str | None = None, key: str | None = None) -> list[dict]:
    points: list[dict] = []
    elements = payload.get("elements")
    if not isinstance(elements, list):
        return points
    for element in elements:
        if not isinstance(element, dict):
            continue
        count = _extract_metric({"elements": [element]}, query_type=query_type, key=key)
        if count is None:
            count = _numeric(element.get("count"))
        # Try to derive the day for this point from common LinkedIn shapes.
        day = None
        time_range = element.get("timeRange") or element.get("dateRange") or {}
        if isinstance(time_range, dict):
            start = time_range.get("start")
            if isinstance(start, (int, float)):
                try:
                    day = datetime.fromtimestamp(start / 1000, tz=timezone.utc).date().isoformat()
                except (OSError, OverflowError, ValueError):
                    day = None
            elif isinstance(start, dict):
                # dateRange.start: {year, month, day}
                try:
                    day = date(int(start["year"]), int(start["month"]), int(start["day"])).isoformat()
                except Exception:
                    day = None
        if day is None and element.get("date") is not None:
            try:
                raw = element.get("date")
                if isinstance(raw, (int, float)):
                    day = datetime.fromtimestamp(raw / 1000, tz=timezone.utc).date().isoformat()
                else:
                    day = str(raw)[:10]
            except Exception:
                day = None
        points.append({"date": day, "count": count})
    return points


def get_member_follower_count(access_token: str) -> int | None:
    payload = _rest_request("rest/memberFollowersCount", access_token, {"q": "me"})
    for key in ("memberFollowersCount", "followerCount", "followersCount", "count", "value"):
        value = payload.get(key)
        if isinstance(value, dict):
            value = value.get("value", value.get("count"))
        found = _numeric(value)
        if found is not None:
            return found
    for element in payload.get("elements") or []:
        if not isinstance(element, dict):
            continue
        for key in ("memberFollowersCount", "followerCount", "count", "value"):
            found = _numeric(element.get(key))
            if found is not None:
                return found
    return None


def _restli_entity_param(post_urn: str) -> str:
    encoded_urn = quote(post_urn, safe="")
    if post_urn.startswith("urn:li:ugcPost:"):
        return f"(ugcPost:{encoded_urn})"
    return f"(share:{encoded_urn})"


def get_post_analytics(access_token: str, post_urn: str) -> dict:
    """Fetch TOTAL analytics for a single post URN when supported."""
    metrics: dict[str, int | None] = {}
    warnings: list[str] = []
    entity_param = _restli_entity_param(post_urn)
    for query_type, key in _METRIC_QUERY_TYPES.items():
        try:
            payload = _rest_request(
                "rest/memberCreatorPostAnalytics",
                access_token,
                {
                    "q": "entity",
                    "entity": entity_param,
                    "queryType": query_type,
                    "aggregation": "TOTAL",
                },
            )
            metrics[key] = _extract_metric(payload, query_type=query_type, key=key)
        except LinkedInCommunityProviderError as exc:
            metrics[key] = None
            warnings.append(f"{key}: {exc.provider_message or exc}")
            if exc.status_code in (401, 403):
                break
    return {"metrics": metrics, "warnings": warnings}


def get_member_posts(
    access_token: str,
    member_id: str,
    count: int = 20,
    max_posts: int = 50,
    include_analytics: bool = True,
) -> dict:
    """Fetch personal posts with pagination and optional per-post analytics.

    403 or missing member-permission 400 => restricted (not zero posts).
    """
    endpoint = "rest/posts"
    author_urn = f"urn:li:person:{member_id}"
    page_size = max(1, min(int(count or 20), 50))
    elements: list[dict] = []
    start = 0

    try:
        while len(elements) < max_posts:
            payload = _rest_request(
                endpoint,
                access_token,
                {
                    "q": "author",
                    "author": author_urn,
                    "start": start,
                    "count": min(page_size, max_posts - len(elements)),
                    "sortBy": "LAST_MODIFIED",
                },
            )
            page_elements = payload.get("elements") if isinstance(payload, dict) else []
            if not isinstance(page_elements, list) or not page_elements:
                break
            elements.extend(e for e in page_elements if isinstance(e, dict))
            paging = (payload.get("paging") or {}) if isinstance(payload, dict) else {}
            total = paging.get("total")
            has_next_link = any(
                isinstance(link, dict) and link.get("rel") == "next"
                for link in (paging.get("links") or [])
            )
            if isinstance(total, int) and start + len(page_elements) >= total:
                break
            if len(page_elements) < min(page_size, max_posts - (len(elements) - len(page_elements))) and not has_next_link:
                break
            start += len(page_elements)
    except LinkedInCommunityProviderError as exc:
        missing_member_permission = (
            exc.status_code == 400
            and "member permissions must be used when using member as author"
            in (exc.provider_message or "").casefold()
        )
        if exc.status_code == 403 or missing_member_permission:
            return {
                "post_list_access_status": "restricted",
                "posts_count": None,
                "posts": [],
                "warning": POST_LIST_RESTRICTED_MESSAGE,
            }
        raise

    posts = []
    post_warnings: list[str] = []
    for element in elements[:max_posts]:
        normalized = _normalize_post(element, owner_type="person", owner_urn=author_urn)
        if include_analytics and normalized["id"]:
            per_post = get_post_analytics(access_token, normalized["id"])
            normalized["analytics"] = per_post["metrics"]
            if per_post["warnings"]:
                post_warnings.extend(per_post["warnings"][:1])
        posts.append(normalized)
    return {
        "post_list_access_status": "authorized",
        "posts_count": len(posts),
        "posts": posts,
        "warning": post_warnings[0] if post_warnings else None,
    }


def _normalize_post(element: dict, owner_type: str, owner_urn: str) -> dict:
    commentary = element.get("commentary")
    if isinstance(commentary, dict):
        text = commentary.get("text") or commentary.get("commentary") or ""
    else:
        text = str(commentary or "")
    urn = str(element.get("id") or element.get("urn") or "")
    lifecycle = str(element.get("lifecycleState") or element.get("lifecycleStateInfo") or "")
    visibility = element.get("visibility")
    if isinstance(visibility, dict):
        visibility = visibility.get("com.linkedin.ugc.MemberNetworkVisibility") or visibility.get("visibility")
    created = element.get("createdAt") or element.get("publishedAt") or element.get("lastModifiedAt")
    return {
        "id": urn,
        "text": text[:500] if isinstance(text, str) else str(text)[:500],
        "lifecycle_state": lifecycle,
        "visibility": str(visibility) if visibility is not None else None,
        "created_at": created,
        "owner_type": owner_type,
        "owner_urn": owner_urn,
        "permalink": element.get("permalink") or element.get("contentLandingPage"),
    }


def get_organization_analytics(access_token: str) -> list[dict]:
    try:
        acls = _rest_request(
            "rest/organizationAcls",
            access_token,
            {"q": "roleAssignee", "role": "ADMINISTRATOR", "state": "APPROVED"},
        )
    except LinkedInCommunityProviderError:
        return []

    organizations: list[dict] = []
    seen: set[str] = set()
    for element in acls.get("elements") or []:
        if not isinstance(element, dict):
            continue
        organization = element.get("organization")
        if isinstance(organization, dict):
            organization = organization.get("urn") or organization.get("organization")
        urn = str(organization or "")
        if urn and urn not in seen:
            seen.add(urn)

    for urn in seen:
        followers_payload = {}
        shares_payload = {}
        posts_result = {"post_list_access_status": "unavailable", "posts_count": None, "posts": [], "warning": None}
        try:
            followers_payload = _rest_request(
                "rest/organizationalEntityFollowerStatistics",
                access_token,
                {"q": "organizationalEntity", "organizationalEntity": urn},
            )
        except LinkedInCommunityProviderError as exc:
            followers_payload = {"error": str(exc)}
        try:
            shares_payload = _rest_request(
                "rest/organizationalEntityShareStatistics",
                access_token,
                {"q": "organizationalEntity", "organizationalEntity": urn},
            )
        except LinkedInCommunityProviderError as exc:
            shares_payload = {"error": str(exc)}
        # Organization posts are fetched separately and never mixed with personal posts.
        try:
            payload = _rest_request(
                "rest/posts",
                access_token,
                {"q": "author", "author": urn, "count": 10, "sortBy": "LAST_MODIFIED"},
            )
            elements = payload.get("elements") if isinstance(payload, dict) else []
            posts = [_normalize_post(e, owner_type="organization", owner_urn=urn) for e in (elements or []) if isinstance(e, dict)]
            posts_result = {
                "post_list_access_status": "authorized",
                "posts_count": len(posts),
                "posts": posts,
                "warning": None,
            }
        except LinkedInCommunityProviderError as exc:
            if exc.status_code == 403:
                posts_result = {
                    "post_list_access_status": "restricted",
                    "posts_count": None,
                    "posts": [],
                    "warning": "Organization post retrieval is not authorized for this account.",
                }
            else:
                posts_result = {
                    "post_list_access_status": "unavailable",
                    "posts_count": None,
                    "posts": [],
                    "warning": str(exc),
                }
        organizations.append({
            "organization": urn,
            "owner_type": "organization",
            "followers": followers_payload,
            "share_statistics": shares_payload,
            "posts": posts_result.get("posts", []),
            "post_list_access_status": posts_result.get("post_list_access_status"),
            "posts_count": posts_result.get("posts_count"),
            "warning": posts_result.get("warning"),
        })
    return organizations
