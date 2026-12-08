"""YouTube Analytics API and Google OAuth 2.0 integration service.

Handles:
- Generating OAuth authorization URLs with yt-analytics.readonly scopes.
- Exchanging authorization codes for access and refresh tokens.
- Securely storing and refreshing OAuth access tokens.
- Querying the YouTube Analytics API (v2) for real Age, Gender, and Geographic audience reports.
- Gracefully handling insufficient viewership data, token expiry, and permission errors without fake data.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.models import YouTubeConnection

logger = logging.getLogger("creatoriq.youtube.analytics")

# Required YouTube Analytics & Data API scopes
OAUTH_SCOPES = [
    "https://www.googleapis.com/auth/yt-analytics.readonly",
    "https://www.googleapis.com/auth/youtube.readonly",
]

GOOGLE_OAUTH_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_OAUTH_TOKEN_URL = "https://oauth2.googleapis.com/token"
YOUTUBE_ANALYTICS_REPORT_URL = "https://youtubeanalytics.googleapis.com/v2/reports"

# ISO 3166-1 alpha-2 country code mappings
COUNTRY_NAMES: dict[str, str] = {
    "US": "United States",
    "IN": "India",
    "GB": "United Kingdom",
    "CA": "Canada",
    "AU": "Australia",
    "DE": "Germany",
    "FR": "France",
    "JP": "Japan",
    "BR": "Brazil",
    "MX": "Mexico",
    "ID": "Indonesia",
    "PH": "Philippines",
    "PK": "Pakistan",
    "BD": "Bangladesh",
    "NG": "Nigeria",
    "RU": "Russia",
    "IT": "Italy",
    "ES": "Spain",
    "KR": "South Korea",
    "TR": "Turkey",
    "SA": "Saudi Arabia",
    "AE": "United Arab Emirates",
    "ZA": "South Africa",
    "EG": "Egypt",
    "NL": "Netherlands",
    "SE": "Sweden",
    "SG": "Singapore",
    "MY": "Malaysia",
    "VN": "Vietnam",
    "TH": "Thailand",
    "NZ": "New Zealand",
    "IE": "Ireland",
    "CH": "Switzerland",
    "PL": "Poland",
    "AR": "Argentina",
    "CO": "Colombia",
}


def is_oauth_configured() -> bool:
    """Check if Google OAuth Client ID and Secret are configured."""
    return bool(settings.google_client_id and settings.google_client_secret)


def build_authorization_url(state: str, redirect_uri: str | None = None) -> str:
    """Generate the Google OAuth 2.0 authorization URL."""
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": redirect_uri or settings.google_redirect_uri,
        "response_type": "code",
        "scope": " ".join(OAUTH_SCOPES),
        "access_type": "offline",
        "prompt": "consent",  # Ensures refresh_token is returned
        "include_granted_scopes": "true",
        "state": state,
    }
    return f"{GOOGLE_OAUTH_AUTH_URL}?{urlencode(params)}"


def exchange_code_for_tokens(code: str, redirect_uri: str | None = None) -> dict[str, Any]:
    """Exchange OAuth authorization code for access and refresh tokens."""
    data = {
        "code": code,
        "client_id": settings.google_client_id,
        "client_secret": settings.google_client_secret,
        "redirect_uri": redirect_uri or settings.google_redirect_uri,
        "grant_type": "authorization_code",
    }
    with httpx.Client(timeout=15.0) as client:
        resp = client.post(GOOGLE_OAUTH_TOKEN_URL, data=data)
        if resp.status_code != 200:
            error_data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
            error_desc = error_data.get("error_description") or error_data.get("error") or resp.text
            logger.error("Failed to exchange code for tokens: %s", error_desc)
            raise RuntimeError(f"Google OAuth token exchange failed: {error_desc}")
        return resp.json()


def refresh_access_token(refresh_token: str) -> dict[str, Any]:
    """Refresh an expired OAuth access token using the stored refresh token."""
    data = {
        "client_id": settings.google_client_id,
        "client_secret": settings.google_client_secret,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    }
    with httpx.Client(timeout=15.0) as client:
        resp = client.post(GOOGLE_OAUTH_TOKEN_URL, data=data)
        if resp.status_code != 200:
            error_data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
            error_desc = error_data.get("error_description") or error_data.get("error") or resp.text
            logger.error("Failed to refresh OAuth token: %s", error_desc)
            raise RuntimeError(f"Failed to refresh Google OAuth token: {error_desc}")
        return resp.json()


def get_valid_access_token(conn: YouTubeConnection, db: Session) -> str | None:
    """Return a valid access token for the connection, refreshing it if needed."""
    if not conn.oauth_access_token:
        return None

    now = datetime.now(timezone.utc)
    # Check if token is still valid with 60s safety buffer
    if conn.oauth_token_expires_at and conn.oauth_token_expires_at > (now + timedelta(seconds=60)):
        return conn.oauth_access_token

    # Token is expired or expiring; attempt refresh
    if not conn.oauth_refresh_token:
        logger.warning("Access token expired and no refresh token stored for connection %s", conn.id)
        return None

    if not is_oauth_configured():
        logger.warning("Cannot refresh token because Google OAuth is not configured on the server.")
        return conn.oauth_access_token  # Try existing token as fallback

    try:
        refreshed = refresh_access_token(conn.oauth_refresh_token)
        new_access_token = refreshed["access_token"]
        expires_in = refreshed.get("expires_in", 3600)

        conn.oauth_access_token = new_access_token
        conn.oauth_token_expires_at = now + timedelta(seconds=expires_in)
        db.commit()
        return new_access_token
    except Exception as exc:
        logger.exception("Failed to refresh access token for connection %s: %s", conn.id, exc)
        return None


def fetch_subscriber_growth(
    access_token: str,
    target_date,
) -> dict[str, int | None]:
    """Fetch subscribersGained and subscribersLost for a single day from
    YouTube Analytics API. Requires channel-owner OAuth authorization.

    Returns a dict with ``gained`` and ``lost`` keys (int or None). Returns
    zeros when the API returns no rows for that date (no activity).
    """
    from datetime import date as _date

    if isinstance(target_date, _date):
        date_str = target_date.isoformat()
    else:
        date_str = str(target_date)

    headers = {
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/json",
    }

    params = {
        "ids": "channel==MINE",
        "startDate": date_str,
        "endDate": date_str,
        "metrics": "subscribersGained,subscribersLost",
        "dimensions": "day",
    }

    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(YOUTUBE_ANALYTICS_REPORT_URL, params=params, headers=headers)
    except Exception as exc:
        logger.exception("Network error querying YouTube Analytics subscriber growth: %s", exc)
        return {"gained": None, "lost": None}

    if resp.status_code in (401, 403):
        return {"gained": None, "lost": None}

    if resp.status_code != 200:
        logger.warning(
            "YouTube Analytics subscriber growth returned status %s", resp.status_code
        )
        return {"gained": None, "lost": None}

    try:
        data = resp.json()
    except ValueError:
        return {"gained": None, "lost": None}

    rows = data.get("rows", [])
    if not rows:
        # No activity recorded for that day — treat as zero, not missing.
        return {"gained": 0, "lost": 0}

    # Row format: [day, subscribersGained, subscribersLost]
    row = rows[0]
    gained = int(row[1]) if len(row) > 1 and row[1] is not None else None
    lost = int(row[2]) if len(row) > 2 and row[2] is not None else None
    return {"gained": gained, "lost": lost}


def fetch_audience_demographics(access_token: str, channel_id: str) -> dict[str, Any]:
    """Fetch real Age, Gender, and Geographic audience reports from YouTube Analytics API."""
    end_date = datetime.now(timezone.utc).date()
    start_date = end_date - timedelta(days=90)  # Standard 90-day analytics window

    headers = {
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/json",
    }

    age_groups: list[dict[str, Any]] = []
    genders: list[dict[str, Any]] = []
    countries: list[dict[str, Any]] = []

    with httpx.Client(timeout=15.0) as client:
        # 1. Age and Gender report
        age_gender_params = {
            "ids": "channel==MINE",
            "startDate": start_date.isoformat(),
            "endDate": end_date.isoformat(),
            "metrics": "viewerPercentage",
            "dimensions": "ageGroup,gender",
            "sort": "ageGroup,gender",
        }

        try:
            resp_ag = client.get(YOUTUBE_ANALYTICS_REPORT_URL, params=age_gender_params, headers=headers)
        except Exception as exc:
            logger.exception("Network error querying YouTube Analytics API: %s", exc)
            return {
                "status": "error",
                "message": "Cannot reach YouTube Analytics API. Check server connection.",
            }

        if resp_ag.status_code == 401 or resp_ag.status_code == 403:
            error_data = resp_ag.json() if resp_ag.headers.get("content-type", "").startswith("application/json") else {}
            error_info = error_data.get("error", {})
            message = error_info.get("message", "Permission denied or token expired.")
            status_code = error_info.get("status")

            if "ACCESS_TOKEN_EXPIRED" in str(error_data) or "UNAUTHENTICATED" in str(status_code):
                return {
                    "status": "authorization_required",
                    "message": "YouTube Analytics session expired. Please re-authorize.",
                }
            if "insufficientPermissions" in str(error_data):
                return {
                    "status": "authorization_required",
                    "message": "Required YouTube Analytics permissions not granted. Re-authorize with yt-analytics.readonly scope.",
                }
            return {
                "status": "not_channel_owner",
                "message": f"Channel authorization check failed: {message}",
            }

        if resp_ag.status_code != 200:
            return {
                "status": "error",
                "message": f"YouTube Analytics API returned status {resp_ag.status_code}.",
            }

        ag_data = resp_ag.json()
        ag_rows = ag_data.get("rows", [])

        # 2. Geographic / Countries report
        geo_params = {
            "ids": "channel==MINE",
            "startDate": start_date.isoformat(),
            "endDate": end_date.isoformat(),
            "metrics": "views,viewerPercentage",
            "dimensions": "country",
            "sort": "-views",
            "maxResults": 10,
        }

        try:
            resp_geo = client.get(YOUTUBE_ANALYTICS_REPORT_URL, params=geo_params, headers=headers)
            if resp_geo.status_code == 200:
                geo_data = resp_geo.json()
                geo_rows = geo_data.get("rows", [])
                for row in geo_rows:
                    # row format: [country_code, views, viewerPercentage]
                    code = str(row[0]).upper()
                    views = int(row[1]) if len(row) > 1 and row[1] is not None else 0
                    pct = round(float(row[2]), 2) if len(row) > 2 and row[2] is not None else 0.0
                    countries.append({
                        "country": code,
                        "country_name": COUNTRY_NAMES.get(code, code),
                        "views": views,
                        "percentage": pct,
                    })
        except Exception:
            logger.warning("Failed to retrieve geographic breakdown from YouTube Analytics")

    # Aggregate age groups and genders
    if not ag_rows and not countries:
        return {
            "status": "insufficient_data",
            "message": (
                "YouTube Analytics requires a minimum viewer threshold before audience "
                "demographics are available. No demographic data is recorded for this 90-day window yet."
            ),
        }

    age_totals: dict[str, float] = {}
    gender_totals: dict[str, float] = {}

    for row in ag_rows:
        # row: [ageGroup, gender, viewerPercentage]
        age_raw = str(row[0]).replace("age", "") if len(row) > 0 else ""
        gender_raw = str(row[1]).lower() if len(row) > 1 else ""
        pct = float(row[2]) if len(row) > 2 and row[2] is not None else 0.0

        age_totals[age_raw] = age_totals.get(age_raw, 0.0) + pct
        gender_totals[gender_raw] = gender_totals.get(gender_raw, 0.0) + pct

    # Format sorted age groups
    age_sort_order = ["13-17", "18-24", "25-34", "35-44", "45-54", "55-64", "65-"]
    for bracket in age_sort_order:
        if bracket in age_totals:
            age_groups.append({
                "age_group": bracket.replace("65-", "65+"),
                "percentage": round(age_totals[bracket], 2),
            })
    # Add any remaining brackets
    for bracket, val in age_totals.items():
        if bracket not in age_sort_order:
            age_groups.append({"age_group": bracket, "percentage": round(val, 2)})

    # Format gender list
    for g_key in ["male", "female", "user_specified"]:
        if g_key in gender_totals:
            display_name = "Male" if g_key == "male" else ("Female" if g_key == "female" else "Other")
            genders.append({
                "gender": display_name,
                "percentage": round(gender_totals[g_key], 2),
            })

    return {
        "status": "available",
        "time_range": {
            "from": start_date.isoformat(),
            "to": end_date.isoformat(),
            "days": 90,
        },
        "age_groups": age_groups,
        "genders": genders,
        "countries": countries,
        "message": "Demographic metrics retrieved directly from YouTube Analytics API.",
    }


# Standard YouTube category ID mapping
CATEGORY_NAMES: dict[str, str] = {
    "1": "Film & Animation",
    "2": "Autos & Vehicles",
    "10": "Music",
    "15": "Pets & Animals",
    "17": "Sports",
    "18": "Short Movies",
    "19": "Travel & Events",
    "20": "Gaming",
    "21": "Videoblogging",
    "22": "People & Blogs",
    "23": "Comedy",
    "24": "Entertainment",
    "25": "News & Politics",
    "26": "Howto & Style",
    "27": "Education",
    "28": "Science & Technology",
    "29": "Nonprofits & Activism",
    "30": "Movies",
    "31": "Anime/Animation",
    "32": "Action/Adventure",
    "33": "Classics",
    "34": "Comedy",
    "35": "Documentary",
    "36": "Drama",
    "37": "Family",
    "38": "Foreign",
    "39": "Horror",
    "40": "Sci-Fi/Fantasy",
    "41": "Thriller",
    "42": "Shorts",
    "43": "Shows",
    "44": "Trailers",
}

LANGUAGE_NAMES: dict[str, str] = {
    "en": "English",
    "en-us": "English (US)",
    "en-gb": "English (UK)",
    "en-ca": "English (Canada)",
    "es": "Spanish",
    "es-419": "Spanish (Latin America)",
    "hi": "Hindi",
    "ta": "Tamil",
    "te": "Telugu",
    "mr": "Marathi",
    "bn": "Bengali",
    "ur": "Urdu",
    "fr": "French",
    "de": "German",
    "ja": "Japanese",
    "ko": "Korean",
    "pt": "Portuguese",
    "pt-br": "Portuguese (Brazil)",
    "id": "Indonesian",
    "ru": "Russian",
    "ar": "Arabic",
    "it": "Italian",
    "tr": "Turkish",
    "vi": "Vietnamese",
    "th": "Thai",
    "zh": "Chinese",
    "zh-cn": "Chinese (Simplified)",
    "zh-tw": "Chinese (Traditional)",
    "nl": "Dutch",
    "pl": "Polish",
    "sv": "Swedish",
}


def clean_topic_label(url: str) -> str:
    raw = url.rsplit("/", 1)[-1].replace("_", " ")
    for suffix in [" (sociology)", " (genre)", " (activity)", " (game)", " (concept)"]:
        raw = raw.replace(suffix, "")
    return raw.strip().title()


def _resolve_lang_name(code: str) -> str:
    norm = code.lower().strip()
    if norm in LANGUAGE_NAMES:
        return LANGUAGE_NAMES[norm]
    prefix = norm.split("-")[0]
    return LANGUAGE_NAMES.get(prefix, code.upper())


def compute_public_audience_insights(
    conn: YouTubeConnection,
    videos: list[Any],
    client: Any | None = None,
    db: Session | None = None,
) -> dict[str, Any]:
    """Compute genuine audience, demographic & content intelligence from public YouTube data.

    Extracts:
    - Channel country & verified location
    - Content audio/snippet language estimation
    - Video category breakdown & distribution percentages
    - Popular content topics & audience interest keywords
    - Viewer engagement indicators (likes/comments per 1K views, interaction level)
    - Professional note on private Age/Gender Google metrics.
    """
    # 1. Backfill missing metadata if available via YouTube Data API client
    if client is not None:
        needs_commit = False
        if conn.country is None:
            try:
                ch_items = client.get_channels_by_ids([conn.channel_id])
                if ch_items:
                    ch = ch_items[0]
                    conn.country = ch.country
                    conn.default_language = ch.default_language
                    if ch.topic_categories:
                        conn.topic_categories = json.dumps(ch.topic_categories)
                    needs_commit = True
            except Exception as exc:
                logger.warning("Could not backfill channel metadata: %s", exc)

        missing_cat = [v for v in videos if getattr(v, "category_id", None) is None]
        if missing_cat and hasattr(client, "_get"):
            try:
                vids = [v.video_id for v in missing_cat]
                for start in range(0, min(len(vids), 50), 50):
                    chunk = vids[start : start + 50]
                    data = client._get(
                        "videos",
                        {"part": "snippet,statistics,topicDetails", "id": ",".join(chunk), "maxResults": 50},
                    )
                    by_id = {item["id"]: item for item in data.get("items", [])}
                    for v in missing_cat:
                        if v.video_id in by_id:
                            item = by_id[v.video_id]
                            snip = item.get("snippet") or {}
                            td = item.get("topicDetails") or {}
                            v.category_id = snip.get("categoryId")
                            v.default_audio_language = snip.get("defaultAudioLanguage") or snip.get("defaultLanguage")
                            if snip.get("tags"):
                                v.tags = json.dumps(snip["tags"])
                            if td.get("topicCategories"):
                                v.topic_categories = json.dumps(td["topicCategories"])
                            needs_commit = True
            except Exception as exc:
                logger.warning("Could not backfill video metadata: %s", exc)

        if needs_commit and db is not None:
            try:
                db.commit()
            except Exception:
                db.rollback()

    # 2. Country / Geographic location
    country_code = (conn.country or "").upper().strip() or None
    country_name = COUNTRY_NAMES.get(country_code, country_code) if country_code else None

    # 3. Content Language Estimation
    lang_counts: dict[str, int] = {}
    total_videos_analyzed = len(videos)
    videos_with_lang = 0

    for v in videos:
        lang = getattr(v, "default_audio_language", None)
        if lang:
            code = lang.lower().strip()
            lang_counts[code] = lang_counts.get(code, 0) + 1
            videos_with_lang += 1

    if not lang_counts and conn.default_language:
        code = conn.default_language.lower().strip()
        lang_counts[code] = total_videos_analyzed or 1
        videos_with_lang = total_videos_analyzed or 1

    languages_list: list[dict[str, Any]] = []
    primary_language = None
    if lang_counts:
        sorted_langs = sorted(lang_counts.items(), key=lambda x: x[1], reverse=True)
        primary_code = sorted_langs[0][0]
        primary_language = _resolve_lang_name(primary_code)
        denom = videos_with_lang or 1
        for code, count in sorted_langs:
            languages_list.append({
                "code": code,
                "language": _resolve_lang_name(code),
                "count": count,
                "percentage": round((count / denom) * 100, 1),
            })

    # 4. Video Category Distribution
    category_counts: dict[str, int] = {}
    categorized_count = 0
    for v in videos:
        cat_id = getattr(v, "category_id", None)
        if cat_id:
            category_counts[cat_id] = category_counts.get(cat_id, 0) + 1
            categorized_count += 1

    categories_list: list[dict[str, Any]] = []
    if category_counts:
        sorted_cats = sorted(category_counts.items(), key=lambda x: x[1], reverse=True)
        denom = categorized_count or 1
        for cat_id, count in sorted_cats:
            cat_name = CATEGORY_NAMES.get(str(cat_id), f"Category {cat_id}")
            categories_list.append({
                "category_id": str(cat_id),
                "category_name": cat_name,
                "count": count,
                "percentage": round((count / denom) * 100, 1),
            })

    # 5. Popular Topics & Audience Interest Indicators
    topic_counts: dict[str, int] = {}

    def _add_topics_from_json(raw_json: str | None):
        if not raw_json:
            return
        try:
            urls = json.loads(raw_json)
            if isinstance(urls, list):
                for u in urls:
                    if isinstance(u, str) and u.startswith("http"):
                        cleaned = clean_topic_label(u)
                        if cleaned:
                            topic_counts[cleaned] = topic_counts.get(cleaned, 0) + 1
        except Exception:
            pass

    _add_topics_from_json(conn.topic_categories)
    for v in videos:
        _add_topics_from_json(getattr(v, "topic_categories", None))

    topics_list: list[dict[str, Any]] = []
    if topic_counts:
        total_topic_mentions = sum(topic_counts.values()) or 1
        sorted_topics = sorted(topic_counts.items(), key=lambda x: x[1], reverse=True)
        for label, count in sorted_topics[:12]:
            topics_list.append({
                "topic": label,
                "occurrences": count,
                "percentage": round((count / total_topic_mentions) * 100, 1),
            })

    # Audience Interest Tags from creator's tags
    tag_counts: dict[str, int] = {}
    for v in videos:
        tags_raw = getattr(v, "tags", None)
        if tags_raw:
            try:
                parsed_tags = json.loads(tags_raw)
                if isinstance(parsed_tags, list):
                    for t in parsed_tags:
                        if isinstance(t, str):
                            clean_t = t.strip()
                            if len(clean_t) >= 2:
                                key = clean_t.title()
                                tag_counts[key] = tag_counts.get(key, 0) + 1
            except Exception:
                pass

    top_interest_tags: list[dict[str, Any]] = []
    if tag_counts:
        sorted_tags = sorted(tag_counts.items(), key=lambda x: x[1], reverse=True)
        for tag, count in sorted_tags[:15]:
            top_interest_tags.append({"tag": tag, "count": count})

    # 6. Video Engagement Indicators
    views_list = [v.view_count for v in videos if v.view_count is not None]
    likes_list = [v.like_count for v in videos if v.like_count is not None]
    comments_list = [v.comment_count for v in videos if v.comment_count is not None]

    total_views = sum(views_list) if views_list else 0
    total_likes = sum(likes_list) if likes_list else 0
    total_comments = sum(comments_list) if comments_list else 0

    likes_per_1k = round((total_likes / total_views) * 1000, 1) if total_views > 0 and likes_list else None
    comments_per_1k = round((total_comments / total_views) * 1000, 1) if total_views > 0 and comments_list else None
    overall_engagement_rate = round(((total_likes + total_comments) / total_views) * 100, 2) if total_views > 0 and (likes_list or comments_list) else None

    if likes_per_1k is not None:
        if likes_per_1k >= 50:
            interaction_level = "Exceptionally High Interaction"
        elif likes_per_1k >= 25:
            interaction_level = "High Interaction"
        elif likes_per_1k >= 10:
            interaction_level = "Moderate Interaction"
        else:
            interaction_level = "Standard Viewership"
    else:
        interaction_level = "Engagement Data Hidden by Creator"

    return {
        "channel_country": {
            "code": country_code,
            "name": country_name,
            "verified": bool(country_code),
        },
        "content_language": {
            "primary_language": primary_language,
            "languages": languages_list,
            "coverage_percent": round((videos_with_lang / (total_videos_analyzed or 1)) * 100, 1) if total_videos_analyzed else 0,
            "tagged_videos_count": videos_with_lang,
            "total_videos_analyzed": total_videos_analyzed,
        },
        "category_distribution": categories_list,
        "popular_topics": topics_list,
        "audience_interest_tags": top_interest_tags,
        "engagement_indicators": {
            "total_videos_analyzed": total_videos_analyzed,
            "total_views_analyzed": total_views,
            "total_likes_analyzed": total_likes,
            "total_comments_analyzed": total_comments,
            "likes_per_1k_views": likes_per_1k,
            "comments_per_1k_views": comments_per_1k,
            "overall_engagement_rate": overall_engagement_rate,
            "interaction_level": interaction_level,
        },
        "age_gender_disclaimer": (
            "Audience age distribution and gender distribution are private Google Analytics metrics protected "
            "under Google privacy policies and YouTube Terms of Service. They require channel-owner authorization "
            "via the YouTube Analytics API and cannot be estimated or fabricated."
        ),
    }

