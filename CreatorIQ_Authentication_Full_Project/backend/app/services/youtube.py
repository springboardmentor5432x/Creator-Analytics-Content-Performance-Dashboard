"""YouTube Data API v3 client for CreatorIQ.

Design notes
------------
* The API key is read from settings (``YOUTUBE_API_KEY``) and sent in the
  ``X-Goog-Api-Key`` header, so it never appears in URLs, logs or responses.
* Every failure is mapped to a :class:`YouTubeError` with a *specific* code
  (quota, invalid key, network, not found ...). A missing channel is reported
  as ``channel_not_found`` only when YouTube really returned no match.
* Hidden / unavailable metrics are returned as ``None`` - never as ``0``.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from urllib.parse import unquote, urlparse

import httpx

from app.config import settings

logger = logging.getLogger("creatoriq.youtube")

# httpx logs full request URLs at INFO; keep that quiet as defence in depth.
logging.getLogger("httpx").setLevel(logging.WARNING)

CHANNEL_ID_RE = re.compile(r"^UC[0-9A-Za-z_-]{22}$")
HANDLE_RE = re.compile(r"^@?([A-Za-z0-9._-]{3,100})$")


class YouTubeError(Exception):
    """A safe-to-show error raised by the YouTube integration."""

    def __init__(self, code: str, message: str, http_status: int = 502):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


# ---------------------------------------------------------------------------
# Input parsing
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ChannelRef:
    """A parsed user input: how to look the channel up."""

    kind: str  # "id" | "handle" | "username" | "search"
    value: str


def parse_channel_input(raw: str) -> ChannelRef:
    """Turn a channel name / @handle / URL / channel ID into a lookup strategy."""
    text = (raw or "").strip()
    if not text:
        raise YouTubeError("invalid_input", "Enter a channel name, @handle, URL or channel ID.", 422)
    if len(text) > 300:
        raise YouTubeError("invalid_input", "That input is too long.", 422)

    if CHANNEL_ID_RE.match(text):
        return ChannelRef("id", text)

    looks_like_url = bool(
        re.match(r"^(https?://)?((www|m|music)\.)?(youtube\.com|youtu\.be)/", text, re.I)
    )
    if looks_like_url:
        url = text if re.match(r"^https?://", text, re.I) else f"https://{text}"
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        segments = [unquote(s) for s in parsed.path.split("/") if s]

        if host.endswith("youtu.be") or (segments and segments[0] in {"watch", "shorts", "live"}):
            raise YouTubeError(
                "invalid_input",
                "That looks like a video link. Paste your channel URL (for example "
                "https://www.youtube.com/@yourhandle) instead.",
                422,
            )
        if segments:
            first = segments[0]
            if first.startswith("@") and len(first) > 1:
                return ChannelRef("handle", first[1:])
            if first == "channel" and len(segments) > 1:
                if CHANNEL_ID_RE.match(segments[1]):
                    return ChannelRef("id", segments[1])
                raise YouTubeError("invalid_input", "That channel ID is not valid.", 422)
            if first == "user" and len(segments) > 1:
                return ChannelRef("username", segments[1])
            if first == "c" and len(segments) > 1:
                # Legacy custom URLs have no direct API lookup; search by name.
                return ChannelRef("search", segments[1])
        raise YouTubeError(
            "invalid_input",
            "Could not find a channel in that URL. Use a link like "
            "https://www.youtube.com/@handle or https://www.youtube.com/channel/UC...",
            422,
        )

    if text.startswith("@"):
        if HANDLE_RE.match(text):
            return ChannelRef("handle", text[1:])
        raise YouTubeError("invalid_input", "That @handle is not valid.", 422)

    return ChannelRef("search", text)


def extract_video_id(url: str) -> str | None:
    """Extract YouTube video ID from various URL formats.
    
    Supports:
    - https://www.youtube.com/watch?v=VIDEO_ID
    - https://youtu.be/VIDEO_ID
    - https://www.youtube.com/shorts/VIDEO_ID
    - https://www.youtube.com/live/VIDEO_ID
    - https://www.youtube.com/embed/VIDEO_ID
    """
    if not url:
        return None
    
    # Handle youtu.be short URLs
    if "youtu.be" in url:
        parsed = urlparse(url)
        video_id = parsed.path.lstrip("/")
        if video_id and len(video_id) == 11:
            return video_id
    
    # Handle youtube.com URLs
    if "youtube.com" in url:
        parsed = urlparse(url)
        query = parsed.query
        
        # watch?v=VIDEO_ID
        if "v=" in query:
            import urllib.parse
            params = urllib.parse.parse_qs(query)
            video_ids = params.get("v", [])
            if video_ids and len(video_ids[0]) == 11:
                return video_ids[0]
        
        # shorts/VIDEO_ID, live/VIDEO_ID, embed/VIDEO_ID
        segments = [unquote(s) for s in parsed.path.split("/") if s]
        for i, seg in enumerate(segments):
            if seg in {"watch", "shorts", "live", "embed"} and i + 1 < len(segments):
                video_id = segments[i + 1]
                if len(video_id) == 11:
                    return video_id
    
    # If it's already just an 11-character ID
    if len(url) == 11 and re.match(r"^[A-Za-z0-9_-]{11}$", url):
        return url
    
    return None


# ---------------------------------------------------------------------------
# Data containers
# ---------------------------------------------------------------------------


@dataclass
class ChannelInfo:
    channel_id: str
    title: str
    custom_url: str | None = None
    description: str | None = None
    thumbnail_url: str | None = None
    uploads_playlist_id: str | None = None
    subscriber_count: int | None = None
    subscribers_hidden: bool = False
    view_count: int | None = None
    video_count: int | None = None
    country: str | None = None
    default_language: str | None = None
    topic_categories: list[str] = field(default_factory=list)


@dataclass
class VideoInfo:
    video_id: str
    title: str
    thumbnail_url: str | None = None
    published_at: datetime | None = None
    view_count: int | None = None
    like_count: int | None = None
    comment_count: int | None = None
    category_id: str | None = None
    default_audio_language: str | None = None
    tags: list[str] = field(default_factory=list)
    topic_categories: list[str] = field(default_factory=list)


@dataclass
class ResolveResult:
    channel: ChannelInfo | None = None
    candidates: list[ChannelInfo] = field(default_factory=list)


def _to_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _best_thumbnail(snippet: dict) -> str | None:
    thumbs = (snippet or {}).get("thumbnails") or {}
    for key in ("medium", "high", "default", "standard", "maxres"):
        if key in thumbs and thumbs[key].get("url"):
            return thumbs[key]["url"]
    return None


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _channel_from_item(item: dict) -> ChannelInfo:
    snippet = item.get("snippet") or {}
    stats = item.get("statistics") or {}
    hidden = bool(stats.get("hiddenSubscriberCount"))
    related = (item.get("contentDetails") or {}).get("relatedPlaylists") or {}
    topic_details = item.get("topicDetails") or {}
    return ChannelInfo(
        channel_id=item["id"],
        title=snippet.get("title") or "Untitled channel",
        custom_url=snippet.get("customUrl"),
        description=snippet.get("description") or None,
        thumbnail_url=_best_thumbnail(snippet),
        uploads_playlist_id=related.get("uploads"),
        subscriber_count=None if hidden else _to_int(stats.get("subscriberCount")),
        subscribers_hidden=hidden,
        view_count=_to_int(stats.get("viewCount")),
        video_count=_to_int(stats.get("videoCount")),
        country=snippet.get("country"),
        default_language=snippet.get("defaultLanguage"),
        topic_categories=topic_details.get("topicCategories") or [],
    )


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------


class YouTubeClient:
    """Thin wrapper over the YouTube Data API v3 (public data, API key only)."""

    def __init__(self, api_key: str | None = None, base_url: str | None = None,
                 transport: httpx.BaseTransport | None = None):
        self.api_key = settings.youtube_api_key if api_key is None else api_key
        self.base_url = (base_url or settings.youtube_api_base_url).rstrip("/")
        self._transport = transport

    # -- low level ---------------------------------------------------------

    def _get(self, endpoint: str, params: dict[str, Any]) -> dict:
        if not self.api_key:
            raise YouTubeError(
                "not_configured",
                "YouTube integration is not configured on the server (YOUTUBE_API_KEY is missing).",
                503,
            )
        try:
            with httpx.Client(
                timeout=settings.youtube_timeout_seconds, transport=self._transport
            ) as client:
                response = client.get(
                    f"{self.base_url}/{endpoint}",
                    params=params,
                    headers={"X-Goog-Api-Key": self.api_key},
                )
        except httpx.TimeoutException:
            logger.warning("YouTube %s timed out", endpoint)
            raise YouTubeError("timeout", "YouTube did not respond in time. Please try again.", 504)
        except httpx.HTTPError as exc:
            logger.warning("YouTube %s network error: %s", endpoint, type(exc).__name__)
            raise YouTubeError(
                "network_error", "Could not reach YouTube. Check the server's network and retry.", 503
            )

        if response.status_code == 200:
            try:
                return response.json()
            except ValueError:
                raise YouTubeError("bad_response", "YouTube returned an unreadable response.", 502)

        raise self._map_error(endpoint, response)

    @staticmethod
    def _map_error(endpoint: str, response: httpx.Response) -> YouTubeError:
        reason, message = "", ""
        try:
            err = (response.json() or {}).get("error", {})
            message = err.get("message", "")
            errors = err.get("errors") or []
            reason = (errors[0].get("reason") if errors else "") or ""
            for detail in err.get("details") or []:
                if detail.get("reason"):
                    reason = reason or detail["reason"]
        except ValueError:
            pass

        # Diagnostics for the operator; the key is never part of the URL or body.
        logger.error(
            "YouTube %s failed: status=%s reason=%s message=%s",
            endpoint, response.status_code, reason or "-", message[:300] or "-",
        )

        status = response.status_code
        if reason in {"quotaExceeded", "dailyLimitExceeded", "rateLimitExceeded",
                      "userRateLimitExceeded"} or status == 429:
            return YouTubeError(
                "quota_exceeded",
                "YouTube API quota is exhausted or rate limited. Try again later.",
                429,
            )
        if reason in {"keyInvalid", "API_KEY_INVALID"} or "API key not valid" in message:
            return YouTubeError(
                "invalid_api_key",
                "The server's YouTube API key is invalid. The administrator must fix YOUTUBE_API_KEY.",
                503,
            )
        if reason in {"accessNotConfigured", "SERVICE_DISABLED"}:
            return YouTubeError(
                "api_not_enabled",
                "The YouTube Data API v3 is not enabled for the server's Google project.",
                503,
            )
        if reason.startswith("API_KEY_") or reason in {"ipRefererBlocked", "forbidden"} or status == 403:
            return YouTubeError(
                "api_key_restricted",
                "The server's YouTube API key is restricted or lacks permission for this request "
                "(check API restrictions and IP/referrer restrictions in Google Cloud).",
                503,
            )
        if status == 400:
            return YouTubeError("bad_request", "YouTube rejected the request as invalid.", 502)
        if status == 404:
            return YouTubeError("channel_not_found", "YouTube could not find that resource.", 404)
        return YouTubeError("upstream_error", f"YouTube returned an error ({status}).", 502)

    # -- channels ----------------------------------------------------------

    _CHANNEL_PARTS = "snippet,statistics,contentDetails,topicDetails"

    def get_channels_by_ids(self, ids: list[str]) -> list[ChannelInfo]:
        if not ids:
            return []
        data = self._get("channels", {"part": self._CHANNEL_PARTS, "id": ",".join(ids), "maxResults": 50})
        return [_channel_from_item(i) for i in data.get("items", [])]

    def _lookup(self, **lookup: str) -> ChannelInfo | None:
        data = self._get("channels", {"part": self._CHANNEL_PARTS, **lookup})
        items = data.get("items") or []
        return _channel_from_item(items[0]) if items else None

    def search_channels(self, query: str, limit: int = 5) -> list[ChannelInfo]:
        data = self._get(
            "search", {"part": "snippet", "type": "channel", "q": query, "maxResults": limit}
        )
        ids: list[str] = []
        for item in data.get("items", []):
            cid = (item.get("id") or {}).get("channelId") or (item.get("snippet") or {}).get("channelId")
            if cid and cid not in ids:
                ids.append(cid)
        # Re-fetch with statistics so candidates show real subscriber counts.
        found = {c.channel_id: c for c in self.get_channels_by_ids(ids)}
        return [found[i] for i in ids if i in found]

    def resolve(self, raw: str) -> ResolveResult:
        """Resolve user input to one channel, or to candidates to choose from."""
        ref = parse_channel_input(raw)
        channel: ChannelInfo | None = None

        if ref.kind == "id":
            channel = self._lookup(id=ref.value)
        elif ref.kind == "handle":
            channel = self._lookup(forHandle="@" + ref.value.lstrip("@"))
        elif ref.kind == "username":
            channel = self._lookup(forUsername=ref.value)
            if channel is None:  # some /user/ names are handles now
                channel = self._lookup(forHandle="@" + ref.value)
        else:
            candidates = self.search_channels(ref.value)
            if not candidates:
                raise YouTubeError("channel_not_found", f"No YouTube channel matched “{ref.value}”.", 404)
            if len(candidates) == 1:
                return ResolveResult(channel=candidates[0])
            return ResolveResult(candidates=candidates)

        if channel is None:
            raise YouTubeError(
                "channel_not_found",
                "YouTube returned no channel for that input. Check the spelling or try the channel ID.",
                404,
            )
        return ResolveResult(channel=channel)

    # -- videos ------------------------------------------------------------

    def get_recent_videos(self, uploads_playlist_id: str | None, limit: int) -> list[VideoInfo]:
        """Latest uploads (newest first) with their statistics."""
        if not uploads_playlist_id:
            return []
        limit = max(1, min(limit, 200))

        ids: list[str] = []
        page_token: str | None = None
        while len(ids) < limit:
            params: dict[str, Any] = {
                "part": "contentDetails",
                "playlistId": uploads_playlist_id,
                "maxResults": min(50, limit - len(ids)),
            }
            if page_token:
                params["pageToken"] = page_token
            try:
                data = self._get("playlistItems", params)
            except YouTubeError as exc:
                # A channel with no uploads can surface as playlistNotFound (404).
                if exc.code == "channel_not_found":
                    return []
                raise
            for item in data.get("items", []):
                vid = (item.get("contentDetails") or {}).get("videoId")
                if vid and vid not in ids:
                    ids.append(vid)
            page_token = data.get("nextPageToken")
            if not page_token:
                break

        videos: list[VideoInfo] = []
        for start in range(0, len(ids), 50):
            chunk = ids[start:start + 50]
            data = self._get(
                "videos", {"part": "snippet,statistics,topicDetails", "id": ",".join(chunk), "maxResults": 50}
            )
            by_id = {v["id"]: v for v in data.get("items", [])}
            for vid in chunk:  # keep playlist (newest-first) order
                item = by_id.get(vid)
                if not item:
                    continue  # private / deleted videos are skipped
                snippet = item.get("snippet") or {}
                stats = item.get("statistics") or {}
                topic_details = item.get("topicDetails") or {}
                videos.append(
                    VideoInfo(
                        video_id=vid,
                        title=snippet.get("title") or "Untitled video",
                        thumbnail_url=_best_thumbnail(snippet),
                        published_at=_parse_dt(snippet.get("publishedAt")),
                        view_count=_to_int(stats.get("viewCount")),
                        like_count=_to_int(stats.get("likeCount")),
                        comment_count=_to_int(stats.get("commentCount")),
                        category_id=snippet.get("categoryId"),
                        default_audio_language=snippet.get("defaultAudioLanguage") or snippet.get("defaultLanguage"),
                        tags=snippet.get("tags") or [],
                        topic_categories=topic_details.get("topicCategories") or [],
                    )
                )
        return videos

    def get_videos_by_ids(self, video_ids: list[str]) -> dict[str, VideoInfo]:
        """Fetch video statistics for a list of video IDs.
        
        Returns a dict mapping video_id -> VideoInfo for videos that were found.
        Private/deleted videos are omitted from the result.
        """
        if not video_ids:
            return {}
        result: dict[str, VideoInfo] = {}
        for start in range(0, len(video_ids), 50):
            chunk = video_ids[start:start + 50]
            data = self._get(
                "videos", {"part": "snippet,statistics,topicDetails", "id": ",".join(chunk), "maxResults": 50}
            )
            by_id = {v["id"]: v for v in data.get("items", [])}
            for vid in chunk:
                item = by_id.get(vid)
                if not item:
                    continue  # private / deleted videos are skipped
                snippet = item.get("snippet") or {}
                stats = item.get("statistics") or {}
                topic_details = item.get("topicDetails") or {}
                result[vid] = VideoInfo(
                    video_id=vid,
                    title=snippet.get("title") or "Untitled video",
                    thumbnail_url=_best_thumbnail(snippet),
                    published_at=_parse_dt(snippet.get("publishedAt")),
                    view_count=_to_int(stats.get("viewCount")),
                    like_count=_to_int(stats.get("likeCount")),
                    comment_count=_to_int(stats.get("commentCount")),
                    category_id=snippet.get("categoryId"),
                    default_audio_language=snippet.get("defaultAudioLanguage") or snippet.get("defaultLanguage"),
                    tags=snippet.get("tags") or [],
                    topic_categories=topic_details.get("topicCategories") or [],
                )
        return result


def get_youtube_client() -> YouTubeClient:
    """FastAPI dependency (overridable in tests)."""
    return YouTubeClient()
