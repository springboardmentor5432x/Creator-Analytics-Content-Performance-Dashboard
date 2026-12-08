"""Instagram Public Creator Client service.

Queries public Instagram creator profiles and media without requiring
account-owner authorization or personal Instagram logins, utilizing a
configured legitimate public data provider (e.g. ScrapeCreators API).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

import httpx

from app.config import settings

logger = logging.getLogger("creatoriq.instagram")

USERNAME_REGEX = re.compile(r"^[a-zA-Z0-9._]{1,30}$")


class InstagramError(Exception):
    """Domain exception for Instagram integration errors with safe messages."""

    def __init__(self, code: str, message: str, http_status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


def parse_instagram_username(raw: str) -> str:
    """Validate and extract a clean Instagram username from text or URL."""
    text = (raw or "").strip()
    if not text:
        raise InstagramError("invalid_username", "Enter an Instagram username or profile URL.", 422)

    # If full URL like https://www.instagram.com/username/?hl=en
    if "instagram.com" in text.lower():
        if not re.match(r"^https?://", text, re.I):
            text = f"https://{text}"
        parsed = urlparse(text)
        path_parts = [p for p in parsed.path.strip("/").split("/") if p]
        if not path_parts:
            raise InstagramError("invalid_username", "Could not extract an Instagram username from that URL.", 422)
        # Skip special URL paths
        if path_parts[0].lower() in {"p", "reel", "stories", "explore", "direct", "accounts"}:
            if len(path_parts) > 1 and path_parts[0].lower() in {"stories"}:
                text = path_parts[1]
            else:
                raise InstagramError("invalid_username", "Please provide a profile URL, not a post or reel link.", 422)
        else:
            text = path_parts[0]

    # Strip leading @ and whitespace
    clean = text.lstrip("@").strip()
    if not USERNAME_REGEX.match(clean):
        raise InstagramError(
            "invalid_username",
            "Instagram usernames must be between 1 and 30 characters and can only contain letters, numbers, periods, and underscores.",
            422,
        )
    return clean.lower()


@dataclass
class InstagramProfileInfo:
    username: str
    provider_id: str | None = None
    full_name: str | None = None
    biography: str | None = None
    profile_pic_url: str | None = None
    external_url: str | None = None
    is_verified: bool = False
    is_private: bool = False
    followers_count: int | None = None
    following_count: int | None = None
    media_count: int | None = None
    raw_data: dict[str, Any] = field(default_factory=dict)


@dataclass
class InstagramMediaInfo:
    media_id: str
    shortcode: str | None = None
    caption: str | None = None
    media_type: str | None = "IMAGE"
    thumbnail_url: str | None = None
    permalink: str | None = None
    published_at: datetime | None = None
    like_count: int | None = None
    comment_count: int | None = None
    view_count: int | None = None
    engagement_rate: float | None = None


def _to_int(val: Any) -> int | None:
    if val is None:
        return None
    try:
        return int(val)
    except (ValueError, TypeError):
        return None


def _parse_datetime(val: Any) -> datetime | None:
    if not val:
        return None
    if isinstance(val, (int, float)):
        try:
            return datetime.fromtimestamp(val, tz=timezone.utc)
        except Exception:
            return None
    if isinstance(val, str):
        try:
            # ISO timestamp
            return datetime.fromisoformat(val.replace("Z", "+00:00"))
        except Exception:
            return None
    return None


class InstagramPublicClient:
    """Legitimate public Instagram creator data client.

    Uses the ScrapeCreators API to fetch public profiles and public uploads
    without requiring personal login or OAuth.
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float | None = None,
        transport: httpx.BaseTransport | None = None,
    ):
        self.api_key = (settings.instagram_provider_api_key if api_key is None else api_key) or ""
        self.base_url = (base_url or settings.instagram_provider_base_url).rstrip("/")
        self.timeout = timeout or settings.instagram_timeout_seconds
        self._transport = transport

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key and self.api_key.strip())

    def _require_configured(self) -> None:
        if not self.is_configured:
            raise InstagramError(
                "provider_not_configured",
                "Instagram Public Data Provider is not configured. Set INSTAGRAM_PROVIDER_API_KEY in backend/.env to query public Instagram profiles.",
                503,
            )

    def _request(self, endpoint: str, params: dict[str, Any]) -> dict[str, Any]:
        self._require_configured()
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        headers = {
            "x-api-key": self.api_key,
            "Accept": "application/json",
        }
        try:
            with httpx.Client(timeout=self.timeout, transport=self._transport) as client:
                res = client.get(url, params=params, headers=headers)
        except httpx.TimeoutException:
            logger.warning("Instagram provider timed out for %s", endpoint)
            raise InstagramError("timeout", "The Instagram provider did not respond in time. Please try again.", 504)
        except httpx.HTTPError as exc:
            logger.warning("Instagram provider network error: %s", exc)
            raise InstagramError("network_error", "Failed to connect to the Instagram data provider.", 502)

        # Parse response body first to get provider's error message
        response_data = None
        try:
            response_data = res.json()
        except Exception:
            pass

        # Check for ScrapeCreators API error response (success: false)
        if response_data and not response_data.get("success", True):
            error_msg = response_data.get("error") or response_data.get("message") or "Instagram provider returned an error."
            # Map specific error messages to error codes
            if "invalid api key" in error_msg.lower() or "unauthorized" in error_msg.lower():
                raise InstagramError("provider_auth_error", error_msg, 401)
            if "credit" in error_msg.lower() or "insufficient" in error_msg.lower():
                raise InstagramError("insufficient_credits", error_msg, 402)
            if "rate limit" in error_msg.lower() or "too many" in error_msg.lower():
                raise InstagramError("rate_limit_exceeded", error_msg, 429)
            if "not found" in error_msg.lower() or "does not exist" in error_msg.lower():
                raise InstagramError("profile_not_found", error_msg, 404)
            if "private" in error_msg.lower() or "restricted" in error_msg.lower() or "age" in error_msg.lower():
                raise InstagramError("profile_restricted", error_msg, 403)
            raise InstagramError("provider_error", error_msg, 502)

        # Check for insufficient credits (even if success: true)
        if response_data:
            credits_remaining = response_data.get("credits_remaining")
            if credits_remaining is not None and credits_remaining <= 0:
                raise InstagramError(
                    "insufficient_credits",
                    "Insufficient credits remaining on ScrapeCreators account.",
                    402,
                )

        # Handle HTTP error status codes (when no JSON error message)
        if res.status_code == 404:
            raise InstagramError("profile_not_found", "The specified Instagram creator profile was not found.", 404)
        if res.status_code == 403:
            # Per ScrapeCreators docs, 403 may be returned for age-gated profiles but with success: true
            # If we reach here, it means success was not false, so it might be a valid response with limited data
            # We'll let it through and handle in the parsing logic
            pass
        if res.status_code == 429:
            raise InstagramError("rate_limit_exceeded", "Instagram provider API rate limit reached. Please wait a moment.", 429)
        if res.status_code == 401:
            raise InstagramError(
                "provider_auth_error",
                "Instagram data provider authentication failed. Please check INSTAGRAM_PROVIDER_API_KEY.",
                502,
            )
        if res.status_code >= 500:
            raise InstagramError("upstream_error", f"Instagram provider returned an error ({res.status_code}).", 502)

        if response_data is None:
            raise InstagramError("invalid_response", "Instagram provider returned an invalid response format.", 502)

        return response_data

    def get_profile(self, username: str) -> InstagramProfileInfo:
        """Fetch a public Instagram creator profile by username."""
        clean_user = parse_instagram_username(username)
        data = self._request("v1/instagram/profile", {"handle": clean_user})

        # ScrapeCreators response structure: data.user
        user_data = data.get("data", {}).get("user")
        if not user_data or not isinstance(user_data, dict):
            raise InstagramError("profile_not_found", f"No public profile found for '@{clean_user}'.", 404)

        is_private = bool(user_data.get("is_private"))
        followers = _to_int((user_data.get("edge_followed_by") or {}).get("count"))
        following = _to_int((user_data.get("edge_follow") or {}).get("count"))
        media_count = _to_int((user_data.get("edge_owner_to_timeline_media") or {}).get("count"))

        return InstagramProfileInfo(
            username=clean_user,
            provider_id=str(user_data.get("id") or ""),
            full_name=user_data.get("full_name") or user_data.get("fullName") or user_data.get("name"),
            biography=user_data.get("biography") or user_data.get("bio"),
            profile_pic_url=user_data.get("profile_pic_url_hd") or user_data.get("profile_pic_url"),
            external_url=user_data.get("external_url") or user_data.get("externalUrl"),
            is_verified=bool(user_data.get("is_verified") or user_data.get("verified")),
            is_private=is_private,
            followers_count=followers,
            following_count=following,
            media_count=media_count,
            raw_data=user_data,
        )

    def get_recent_media(self, username: str, limit: int = 24) -> list[InstagramMediaInfo]:
        """Fetch recent public media posts and reels for an Instagram creator."""
        clean_user = parse_instagram_username(username)
        data = self._request("v1/instagram/profile", {"handle": clean_user})

        # Extract media from edge_owner_to_timeline_media.edges
        media_edges = (
            data.get("data", {})
            .get("user", {})
            .get("edge_owner_to_timeline_media", {})
            .get("edges", [])
        )

        results: list[InstagramMediaInfo] = []
        for edge in media_edges[:limit]:
            item = edge.get("node") if isinstance(edge, dict) else None
            if not isinstance(item, dict):
                continue
            mid = str(item.get("id") or item.get("pk") or item.get("shortcode") or "")
            if not mid:
                continue

            shortcode = item.get("shortcode") or item.get("code")
            caption_node = item.get("caption")
            if isinstance(caption_node, dict):
                caption_text = caption_node.get("text")
            elif isinstance(item.get("edge_media_to_caption"), dict):
                edges = item["edge_media_to_caption"].get("edges", [])
                caption_text = edges[0].get("node", {}).get("text") if edges else None
            else:
                caption_text = str(caption_node) if caption_node else None

            is_video = bool(item.get("is_video") or item.get("video_duration"))
            media_type = "VIDEO" if is_video else ("CAROUSEL" if item.get("carousel_media") else "IMAGE")

            likes = _to_int(
                (item.get("edge_liked_by") or {}).get("count")
                if isinstance(item.get("edge_liked_by"), dict)
                else item.get("like_count") or item.get("likes")
            )
            comments = _to_int(
                (item.get("edge_media_to_comment") or {}).get("count")
                if isinstance(item.get("edge_media_to_comment"), dict)
                else item.get("comment_count") or item.get("comments")
            )
            views = _to_int(item.get("video_view_count") or item.get("video_play_count") or item.get("view_count") or item.get("views"))

            permalink = item.get("permalink")
            if not permalink and shortcode:
                permalink = f"https://www.instagram.com/p/{shortcode}/"

            published_at = _parse_datetime(
                item.get("taken_at_timestamp") or item.get("taken_at") or item.get("published_at")
            )

            results.append(
                InstagramMediaInfo(
                    media_id=mid,
                    shortcode=shortcode,
                    caption=caption_text,
                    media_type=media_type,
                    thumbnail_url=item.get("display_url") or item.get("thumbnail_src") or item.get("image_url"),
                    permalink=permalink,
                    published_at=published_at,
                    like_count=likes,
                    comment_count=comments,
                    view_count=views,
                )
            )

        return results


def get_instagram_client() -> InstagramPublicClient:
    """FastAPI dependency for Instagram public client."""
    return InstagramPublicClient()