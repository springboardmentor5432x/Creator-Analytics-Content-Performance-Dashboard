import os
import requests


def _graph_base_url():
    version = os.getenv("INSTAGRAM_API_VERSION", "v25.0").strip()
    if not version.startswith("v"):
        version = f"v{version}"
    return f"https://graph.facebook.com/{version}"


def _raise_meta_error(response):
    try:
        payload = response.json()
        message = payload.get("error", {}).get("message") or response.text
    except ValueError:
        message = response.text
    raise RuntimeError(f"Meta API error {response.status_code}: {message}")


def get_instagram_profile(access_token: str, instagram_account_id: str):
    """Return profile details for the authenticated Instagram professional account."""
    if not access_token or not instagram_account_id:
        raise RuntimeError("Instagram account credentials are missing.")

    response = requests.get(
        f"{_graph_base_url()}/{instagram_account_id}",
        params={
            "fields": "id,username,followers_count,media_count",
            "access_token": access_token,
        },
        timeout=20,
    )
    if not response.ok:
        _raise_meta_error(response)
    return response.json()


def get_instagram_media(access_token: str, instagram_account_id: str, limit: int = 10):
    """Return recent media for the authenticated Instagram professional account."""
    if not access_token or not instagram_account_id:
        raise RuntimeError("Instagram account credentials are missing.")
    if not 1 <= int(limit) <= 50:
        raise ValueError("limit must be between 1 and 50")

    response = requests.get(
        f"{_graph_base_url()}/{instagram_account_id}/media",
        params={
            "fields": (
                "id,caption,media_type,media_product_type,media_url,"
                "permalink,timestamp,like_count,comments_count,thumbnail_url"
            ),
            "limit": int(limit),
            "access_token": access_token,
        },
        timeout=20,
    )
    if not response.ok:
        _raise_meta_error(response)
    return response.json().get("data", [])
