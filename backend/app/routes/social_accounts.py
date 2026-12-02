
from fastapi import APIRouter
from app.core.config import settings

router = APIRouter(
    prefix="/api/social-accounts",
    tags=["Social Accounts"],
)

SUPPORTED_PLATFORMS = [
    "youtube",
    "instagram",
    "tiktok",
    "facebook",
    "x",
    "linkedin",
]



@router.get("/platforms")
def list_supported_platforms():
    """List platforms and their current integration status."""
    platforms = []

    for platform in SUPPORTED_PLATFORMS:
        if platform == "youtube":
            status = "existing_integration"
        elif (
            platform == "instagram"
            and settings.INSTAGRAM_CLIENT_ID
            and settings.INSTAGRAM_CLIENT_SECRET
        ):
            status = "oauth_configured"
        else:
            status = "not_connected"

        platforms.append({
            "name": platform,
            "status": status,
        })

    return {"platforms": platforms}

@router.get("/instagram/status")
def instagram_connection_status():
    """Check configuration without exposing credentials."""
    configured = bool(
        settings.INSTAGRAM_CLIENT_ID
        and settings.INSTAGRAM_CLIENT_SECRET
    )

    return {
        "platform": "instagram",
        "configured": configured,
        "connected": False,
        "message": (
            "OAuth credentials configured; account authorization is still required."
            if configured
            else "Meta developer app credentials are not configured yet."
        ),
    }
