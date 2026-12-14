
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env", override=False)
from google_auth_oauthlib.flow import Flow
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build


# Read the existing Google OAuth settings from backend/.env
YOUTUBE_CLIENT_ID = os.getenv("YOUTUBE_CLIENT_ID")
YOUTUBE_CLIENT_SECRET = os.getenv("YOUTUBE_CLIENT_SECRET")
YOUTUBE_REDIRECT_URI = os.getenv("YOUTUBE_REDIRECT_URI")

YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube.readonly",
]



def create_youtube_oauth_flow(state=None, code_verifier=None):
    """Create the Google OAuth flow for connecting a YouTube account."""
    if not all([
        YOUTUBE_CLIENT_ID,
        YOUTUBE_CLIENT_SECRET,
        YOUTUBE_REDIRECT_URI,
    ]):
        raise RuntimeError(
            "YouTube OAuth settings are missing from backend/.env."
        )

    client_config = {
        "web": {
            "client_id": YOUTUBE_CLIENT_ID,
            "client_secret": YOUTUBE_CLIENT_SECRET,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [YOUTUBE_REDIRECT_URI],
        }
    }

    
    flow = Flow.from_client_config(
        client_config,
        scopes=YOUTUBE_SCOPES,
        state=state,
        code_verifier=code_verifier,
        autogenerate_code_verifier=False,
    )

    flow.redirect_uri = YOUTUBE_REDIRECT_URI

    return flow



def get_youtube_service(credentials: Credentials):
    """Create an authenticated YouTube Data API client."""
    return build(
        "youtube",
        "v3",
        credentials=credentials,
        cache_discovery=False,
    )


def get_my_youtube_channel(credentials: Credentials):
    """Return the authorized user's channel and public statistics."""
    youtube = get_youtube_service(credentials)

    response = youtube.channels().list(
        part="snippet,statistics,contentDetails",
        mine=True,
    ).execute()

    channels = response.get("items", [])

    if not channels:
        return None

    channel = channels[0]
    statistics = channel.get("statistics", {})
    snippet = channel.get("snippet", {})

    return {
        "channel_id": channel.get("id"),
        "title": snippet.get("title"),
        "description": snippet.get("description"),
        "published_at": snippet.get("publishedAt"),
        "thumbnail": (
            snippet.get("thumbnails", {})
            .get("default", {})
            .get("url")
        ),
        "subscribers": int(statistics.get("subscriberCount", 0)),
        "total_views": int(statistics.get("viewCount", 0)),
        "video_count": int(statistics.get("videoCount", 0)),
        "subscribers_hidden": statistics.get(
            "hiddenSubscriberCount", False
        ),
    }


def get_recent_youtube_videos(
    credentials: Credentials,
    max_results: int = 10,
):
    """Return recent videos and their available public statistics."""
    if not 1 <= max_results <= 50:
        raise ValueError("max_results must be between 1 and 50.")

    youtube = get_youtube_service(credentials)

    channel_response = youtube.channels().list(
        part="contentDetails",
        mine=True,
    ).execute()

    channels = channel_response.get("items", [])

    if not channels:
        return []

    uploads_playlist_id = (
        channels[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    )

    playlist_response = youtube.playlistItems().list(
        part="snippet,contentDetails",
        playlistId=uploads_playlist_id,
        maxResults=max_results,
    ).execute()

    videos = playlist_response.get("items", [])
    video_ids = [
        item["contentDetails"]["videoId"]
        for item in videos
        if item.get("contentDetails", {}).get("videoId")
    ]

    if not video_ids:
        return []

    stats_response = youtube.videos().list(
        part="snippet,statistics,contentDetails",
        id=",".join(video_ids),
    ).execute()

    video_by_id = {
        item["id"]: item
        for item in stats_response.get("items", [])
    }

    results = []

    for playlist_item in videos:
        video_id = playlist_item.get("contentDetails", {}).get("videoId")
        video = video_by_id.get(video_id)

        if not video:
            continue

        snippet = video.get("snippet", {})
        statistics = video.get("statistics", {})

        results.append({
            "video_id": video_id,
            "title": snippet.get("title"),
            "published_at": snippet.get("publishedAt"),
            "thumbnail": (
                snippet.get("thumbnails", {})
                .get("default", {})
                .get("url")
            ),
            "url": f"https://www.youtube.com/watch?v={video_id}",
            "views": int(statistics.get("viewCount", 0)),
            "likes": int(statistics.get("likeCount", 0)),
            "comments": int(statistics.get("commentCount", 0)),
        })

    return results
