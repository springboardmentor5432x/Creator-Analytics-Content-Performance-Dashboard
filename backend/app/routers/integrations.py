
from __future__ import annotations

import hashlib
import logging
import secrets
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlencode

logger = logging.getLogger(__name__)

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from fastapi.responses import RedirectResponse
from cryptography.fernet import InvalidToken
from pydantic import AnyHttpUrl, BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user, require_roles
from app.facebook_service import (
    FACEBOOK_DIAGNOSTIC_PERMISSIONS,
    FACEBOOK_SCOPES,
    FacebookProviderError,
    build_authorization_url as facebook_authorization_url,
    discover_managed_pages as facebook_discover_pages,
    exchange_authorization_code as facebook_exchange_code,
    get_authenticated_identity as facebook_get_identity,
    list_managed_pages as facebook_list_pages,
    list_user_permissions as facebook_list_permissions,
    sync_facebook_page,
)
from app.linkedin_service import (
    LinkedInProviderError,
    build_authorization_url as linkedin_authorization_url,
    exchange_authorization_code as linkedin_exchange_code,
    get_profile as linkedin_get_profile,
    refresh_access_token as linkedin_refresh_token,
    scopes as linkedin_scopes,
    sync_linkedin_account,
)
from app.services.linkedin import (
    LinkedInCommunityProviderError,
    build_community_authorization_url,
    community_scopes,
    exchange_community_authorization_code,
    get_community_profile,
    get_connections_count,
    get_member_creator_analytics,
    get_member_creator_daily_analytics,
    get_member_follower_count,
    get_member_posts,
    get_organization_analytics,
    refresh_community_access_token,
)
from app.instagram_service import (
    INSTAGRAM_PERMISSIONS,
    INSTAGRAM_UNIFIED_LOGIN_CONFIG_ID,
    InstagramProviderError,
    build_authorization_url as instagram_authorization_url,
    exchange_authorization_code as instagram_exchange_code,
    get_client_business_id as instagram_get_client_business_id,
    get_profile as instagram_get_profile,
    get_system_user_id as instagram_get_system_user_id,
    list_assigned_instagram_accounts as instagram_list_assigned_accounts,
    list_media_comments as instagram_list_media_comments,
    publish_photo as instagram_publish_photo,
    reply_to_comment as instagram_reply_to_comment,
    sync_instagram_account,
    validate_system_user_token as instagram_validate_token,
)
from app.models import (
    AccountMetric,
    ContentPost,
    CreatorProfile,
    LinkedInCommunityCredential,
    OAuthCredential,
    OAuthState,
    SocialAccount,
    User,
)
from app.oauth_storage import (
    DecryptedOAuthCredential,
    load_linkedin_community_credential,
    load_oauth_credential,
    save_linkedin_community_credential,
    save_oauth_credential,
)
from app.token_security import (
    TokenEncryptionConfigurationError,
    validate_encryption_key,
)
from app.x_service import (
    XProviderError,
    derive_code_verifier as x_derive_code_verifier,
    build_authorization_url as x_authorization_url,
    exchange_authorization_code as x_exchange_code,
    get_profile as x_get_profile,
    is_invalid_token_error as x_is_invalid_token_error,
    refresh_access_token as x_refresh_token,
    sync_x_account,
)
from app.youtube_service import (
    YouTubeProviderError,
    build_authorization_url as youtube_authorization_url,
    exchange_authorization_code as youtube_exchange_code,
    get_my_channel,
    get_public_channel as youtube_get_public_channel,
    get_public_video as youtube_get_public_video,
    search_public_videos as youtube_search_public_videos,
    refresh_access_token as youtube_refresh_token,
    sync_youtube_account,
)

router = APIRouter(prefix="/integrations", tags=["Social integrations"])


class InstagramPhotoPublishRequest(BaseModel):
    image_url: AnyHttpUrl
    caption: str = Field(default="", max_length=2200)


class InstagramCommentReplyRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2200)


def _creator_profile(db: Session, user: User) -> CreatorProfile:
    if user.role != "creator":
        raise HTTPException(
            status_code=403,
            detail="Social account connection is currently available to Creator accounts.",
        )

    profile = (
        db.query(CreatorProfile)
        .filter_by(user_id=user.id)
        .first()
    )

    if profile is None:
        raise HTTPException(
            status_code=404,
            detail="Creator profile not found.",
        )

    return profile


def _encryption_is_configured() -> bool:
    try:
        validate_encryption_key()
        return True
    except TokenEncryptionConfigurationError:
        return False


def _provider_configuration_status() -> dict:
    encryption_ready = _encryption_is_configured()

    youtube_configured = bool(
        settings.google_oauth_client_id
        and settings.google_oauth_client_secret
        and encryption_ready
    )
    instagram_missing_settings = []
    if not settings.meta_oauth_client_id:
        instagram_missing_settings.append("META_APP_ID")
    if not settings.meta_oauth_client_secret:
        instagram_missing_settings.append("META_APP_SECRET")
    if not settings.instagram_api_config_id:
        instagram_missing_settings.append("INSTAGRAM_API_CONFIG_ID")
    elif settings.instagram_api_config_id != INSTAGRAM_UNIFIED_LOGIN_CONFIG_ID:
        instagram_missing_settings.append(
            f"INSTAGRAM_API_CONFIG_ID={INSTAGRAM_UNIFIED_LOGIN_CONFIG_ID}"
        )
    if settings.instagram_login_token_type.strip().lower() != "system_user":
        instagram_missing_settings.append(
            "INSTAGRAM_LOGIN_TOKEN_TYPE=system_user"
        )
    if not encryption_ready:
        instagram_missing_settings.append("a valid OAUTH_TOKEN_ENCRYPTION_KEY")
    instagram_configured = not instagram_missing_settings

    facebook_missing_settings = []
    if not settings.meta_oauth_client_id:
        facebook_missing_settings.append(
            "META_OAUTH_CLIENT_ID, META_APP_ID, or FB_APP_ID"
        )
    if not settings.meta_oauth_client_secret:
        facebook_missing_settings.append(
            "META_OAUTH_CLIENT_SECRET, META_APP_SECRET, or FB_APP_SECRET"
        )
    if not encryption_ready:
        facebook_missing_settings.append("a valid OAUTH_TOKEN_ENCRYPTION_KEY")
    facebook_configured = not facebook_missing_settings

    x_configured = bool(
        settings.x_client_id
        and settings.x_client_secret
        and encryption_ready
    )
    linkedin_configured = bool(
        settings.linkedin_community_client_id
        and settings.linkedin_community_client_secret
        and encryption_ready
    )

    return {
        "youtube_public_data_api_configured": bool(
            settings.youtube_api_key
        ),
        "providers": [
            {
                "id": "youtube",
                "name": "YouTube",
                "configured": youtube_configured,
                "implementation": "available",
                "message": (
                    "Ready to connect."
                    if youtube_configured
                    else "Configure Google OAuth client ID, client secret, and a Fernet token encryption key in backend/.env."
                ),
                "scopes": [
                    "youtube.readonly",
                    "yt-analytics.readonly",
                ],
            },
            {
                "id": "instagram",
                "name": "Instagram",
                "configured": instagram_configured,
                "implementation": "available",
                "configuration_id": settings.instagram_api_config_id,
                "message": (
                    "Ready to connect."
                    if instagram_configured
                    else (
                        "Set "
                        + ", ".join(instagram_missing_settings)
                        + " in backend/.env. Use the Instagram Unified Login "
                        "configuration and System-user access token mode."
                    )
                ),
                "scopes": list(INSTAGRAM_PERMISSIONS),
            },
            {
                "id": "facebook",
                "name": "Facebook",
                "configured": facebook_configured,
                "implementation": "available",
                "message": (
                    "Ready to connect."
                    if facebook_configured
                    else (
                        "Set "
                        + ", ".join(facebook_missing_settings)
                        + " in backend/.env. A Facebook Login for Business configuration is optional; when omitted, Facebook requests pages_show_list and pages_read_engagement."
                    )
                ),
                "scopes": [
                    "pages_show_list",
                    "pages_read_engagement",
                ],
            },
            {
                "id": "x",
                "name": "X",
                "configured": x_configured,
                "implementation": "available",
                "message": (
                    "Ready to connect."
                    if x_configured
                    else "Configure X client ID/secret and a Fernet key. X API endpoint access and usage limits depend on the developer plan."
                ),
                "scopes": [
                    "users.read",
                    "tweet.read",
                    "offline.access",
                ],
            },
            {
                "id": "linkedin",
                "name": "LinkedIn",
                "configured": linkedin_configured,
                "implementation": "available",
                "message": (
                    "Ready to connect."
                    if linkedin_configured
                    else "Configure LinkedIn client ID/secret and a Fernet key. Member post/follower analytics require the matching approved LinkedIn API products and scopes."
                ),
                "scopes": community_scopes(),
            },
        ],
    }


def _is_aware(value: datetime) -> datetime:
    return (
        value
        if value.tzinfo
        else value.replace(tzinfo=timezone.utc)
    )


def _new_state(
    db: Session,
    user_id: int,
    provider: str = "youtube",
) -> str:
    now = datetime.now(timezone.utc)

    expired_rows = (
        db.query(OAuthState)
        .filter(OAuthState.expires_at < now)
        .all()
    )

    for row in expired_rows:
        db.delete(row)

    raw = secrets.token_urlsafe(32)
    state_hash = hashlib.sha256(
        raw.encode("utf-8")
    ).hexdigest()

    db.add(
        OAuthState(
            state_hash=state_hash,
            user_id=user_id,
            provider=provider,
            expires_at=now + timedelta(
                seconds=settings.oauth_state_ttl_seconds
            ),
        )
    )
    db.commit()

    return raw


def _consume_state(
    db: Session,
    raw_state: str,
    provider: str = "youtube",
) -> int:
    if not raw_state or len(raw_state) > 512:
        raise HTTPException(
            status_code=400,
            detail="Invalid OAuth state. Start account connection again.",
        )

    state_hash = hashlib.sha256(
        raw_state.encode("utf-8")
    ).hexdigest()

    row = (
        db.query(OAuthState)
        .filter_by(
            state_hash=state_hash,
            provider=provider,
        )
        .one_or_none()
    )

    if row is None:
        raise HTTPException(
            status_code=400,
            detail="OAuth state is invalid or already used. Start account connection again.",
        )

    user_id = row.user_id
    expires_at = _is_aware(row.expires_at)

    db.delete(row)
    db.commit()

    if expires_at <= datetime.now(timezone.utc):
        raise HTTPException(
            status_code=400,
            detail="OAuth state expired. Start account connection again.",
        )

    return user_id


def _frontend_redirect(
    integration: str,
    reason: str | None = None,
    detail: str | None = None,
) -> RedirectResponse:
    params = {"integration": integration}

    if reason:
        params["reason"] = reason

    if detail:
        # Collapse whitespace/newlines and keep it short so the real provider
        # error (e.g. "redirect_uri mismatch", "scope not approved") reaches
        # the UI without leaking anything beyond one safe query value.
        cleaned = " ".join(str(detail).split())[:280]

        if cleaned:
            params["detail"] = cleaned

    return RedirectResponse(
        f"{settings.frontend_base_url.rstrip('/')}/?{urlencode(params)}",
        status_code=303,
    )


def _require_provider_setup(
    provider: str,
    client_id: str,
    client_secret: str,
) -> None:
    if not client_id or not client_secret:
        required_env = {
            "YouTube": (
                "GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET"
            ),
            "Instagram": "META_APP_ID and META_APP_SECRET",
            "Facebook": (
                    "META_OAUTH_CLIENT_ID (or FB_APP_ID) and META_OAUTH_CLIENT_SECRET (or FB_APP_SECRET)"
            ),
            "X": "X_CLIENT_ID and X_CLIENT_SECRET",
            "LinkedIn": (
                "LINKEDIN_CLIENT_ID and LINKEDIN_CLIENT_SECRET"
            ),
        }.get(
            provider,
            "the provider client ID/key and secret",
        )

        raise HTTPException(
            status_code=503,
            detail=(
                f"{provider} OAuth credentials are not configured. "
                f"Set {required_env} in backend/.env."
            ),
        )

    try:
        validate_encryption_key()
    except TokenEncryptionConfigurationError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc


def _provider_scopes(value) -> list[str]:
    if isinstance(value, list):
        return [
            str(item).strip()
            for item in value
            if str(item).strip()
        ]
    return [
        item
        for item in str(value or "").replace(",", " ").split()
        if item
    ]


def _instagram_connection(
    db: Session,
    profile: CreatorProfile,
    social_account_id: int,
) -> tuple[SocialAccount, DecryptedOAuthCredential]:
    account = (
        db.query(SocialAccount)
        .filter_by(
            id=social_account_id,
            creator_profile_id=profile.id,
            platform="Instagram",
            is_connected=True,
        )
        .one_or_none()
    )
    if account is None:
        raise HTTPException(
            status_code=404,
            detail="Connected Instagram account not found for this creator.",
        )
    try:
        credential = load_oauth_credential(
            db,
            social_account_id=account.id,
        )
    except TokenEncryptionConfigurationError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc
    if credential is None:
        raise HTTPException(
            status_code=409,
            detail="OAuth credentials are missing. Reconnect Instagram.",
        )
    metadata = credential.provider_metadata or {}
    if (
        credential.token_type.strip().upper() != "SYSTEM_USER"
        or metadata.get("config_id") != settings.instagram_api_config_id
        or settings.instagram_api_config_id != INSTAGRAM_UNIFIED_LOGIN_CONFIG_ID
        or not metadata.get("client_business_id")
        or not credential.provider_account_id
        or "instagram_basic" not in credential.scopes
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "This Instagram credential is not from the selected "
                "Unified Login System-user configuration. Reconnect "
                "Instagram."
            ),
        )
    expires_at = credential.expires_at
    if expires_at is None:
        if metadata.get("expiration_policy") != "never":
            raise HTTPException(
                status_code=409,
                detail=(
                    "Instagram token expiration is unknown. Reconnect the "
                    "account to validate its Meta token expiration."
                ),
            )
    else:
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at <= datetime.now(timezone.utc):
            raise HTTPException(
                status_code=409,
                detail="Instagram token expired. Reconnect the account.",
            )
    return account, credential


def _require_instagram_scope(
    credential: DecryptedOAuthCredential,
    scope: str,
) -> None:
    if scope not in credential.scopes:
        raise HTTPException(
            status_code=403,
            detail=(
                f"This Instagram connection does not have {scope}. "
                "Update the selected Meta configuration and reconnect."
            ),
        )


def _upsert_connected_account(
    db: Session,
    profile: CreatorProfile,
    *,
    platform: str,
    provider_account_id: str,
    handle: str,
    followers: int | None,
    profile_url: str | None,
) -> SocialAccount:
    """Upsert only within the current creator; never reassign an account
    another creator is still actively connected with.

    Disconnected rows are retained for analytics history, but they must not
    permanently reserve the platform identity: when the same provider account
    or handle is reconnected by a different creator, the inactive row is
    reclaimed instead of failing the connection.
    """

    def _credential_exists(social_account_id: int) -> bool:
        return (
            db.query(OAuthCredential.id)
            .filter(
                OAuthCredential.social_account_id
                == social_account_id,
            )
            .first()
            is not None
        )

    normalized_handle = handle[:120]
    normalized_provider_id = provider_account_id[:120]

    existing = (
        db.query(SocialAccount)
        .join(
            OAuthCredential,
            OAuthCredential.social_account_id == SocialAccount.id,
        )
        .filter(
            SocialAccount.creator_profile_id == profile.id,
            SocialAccount.platform == platform,
            OAuthCredential.provider_account_id == provider_account_id,
        )
        .one_or_none()
    )

    if existing is None:
        existing = (
            db.query(SocialAccount)
            .filter_by(
                creator_profile_id=profile.id,
                platform=platform,
                handle=normalized_handle,
            )
            .one_or_none()
        )

    def _active_conflict(candidate_handle: str) -> SocialAccount | None:
        return (
            db.query(SocialAccount)
            .filter(
                SocialAccount.platform == platform,
                SocialAccount.handle == candidate_handle,
                SocialAccount.creator_profile_id != profile.id,
                SocialAccount.is_connected.is_(True),
            )
            .one_or_none()
        )

    final_handle = normalized_handle
    conflict = _active_conflict(final_handle)

    if (
        conflict is not None
        and (existing is None or existing.handle == normalized_provider_id)
    ):
        # The live identity belongs to another workspace; fall back to the
        # provider's unique account id as the local handle.
        final_handle = normalized_provider_id
        conflict = _active_conflict(final_handle)

    if conflict is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                f"This {platform} account is already connected "
                "to another CreatorIQ profile."
            ),
        )

    # If the handle fell back to provider_account_id, check whether this
    # creator already has an existing row reserving that fallback handle.
    if existing is None and final_handle != normalized_handle:
        existing = (
            db.query(SocialAccount)
            .filter_by(
                creator_profile_id=profile.id,
                platform=platform,
                handle=final_handle,
            )
            .one_or_none()
        )

    # Reclaim an inactive row another creator left behind by disconnecting
    # (no stored credential, so it is inactive but still reserves the
    # handle through the uq_platform_handle constraint).
    if existing is None:
        stale = (
            db.query(SocialAccount)
            .filter(
                SocialAccount.platform == platform,
                SocialAccount.handle == final_handle,
                SocialAccount.creator_profile_id != profile.id,
                SocialAccount.is_connected.is_(False),
            )
            .one_or_none()
        )

        if stale is not None:
            if _credential_exists(stale.id):
                raise HTTPException(
                    status_code=409,
                    detail=(
                        f"This {platform} account is already connected "
                        "to another CreatorIQ profile."
                    ),
                )

            stale.creator_profile_id = profile.id
            existing = stale

    now = datetime.now(timezone.utc)

    if existing is None:
        account = SocialAccount(
            creator_profile_id=profile.id,
            platform=platform,
            handle=final_handle,
            followers_count=max(0, int(followers or 0)),
            profile_url=profile_url,
            is_connected=True,
            last_synced_at=now,
        )
        db.add(account)
        db.flush()
        return account

    target = existing

    if target.handle != final_handle:
        blocker = (
            db.query(SocialAccount)
            .filter(
                SocialAccount.platform == platform,
                SocialAccount.handle == final_handle,
                SocialAccount.id != target.id,
            )
            .one_or_none()
        )

        if blocker is not None:
            if (
                blocker.creator_profile_id == profile.id
                and not _credential_exists(blocker.id)
                and not _credential_exists(target.id)
            ):
                # The fallback handle is already reserved by one of this
                # creator's own inactive rows; reconnect that row instead of
                # colliding with it on the unique (platform, handle) index.
                target = blocker
            elif (
                not blocker.is_connected
                and not _credential_exists(blocker.id)
                and db.query(ContentPost.id).filter_by(social_account_id=blocker.id).first() is None
            ):
                db.delete(blocker)
                db.flush()
            else:
                final_handle = target.handle

    target.handle = final_handle

    if followers is not None:
        target.followers_count = max(
            0,
            int(followers),
        )

    target.profile_url = profile_url or target.profile_url
    target.is_connected = True
    target.last_synced_at = now

    db.flush()

    return target


@router.get("/providers")
def providers(
    _user: User = Depends(get_current_user),
):
    """Show connector setup state without exposing any secret or token."""
    return _provider_configuration_status()


@router.get("/accounts")
def list_accounts(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    profile = _creator_profile(db, user)

    accounts = (
        db.query(SocialAccount)
        .filter(
            SocialAccount.creator_profile_id == profile.id,
            ~SocialAccount.platform.ilike("tiktok"),
        )
        .order_by(
            SocialAccount.platform,
            SocialAccount.handle,
        )
        .all()
    )

    result = []

    for account in accounts:
        post_count = (
            db.query(ContentPost)
            .filter_by(social_account_id=account.id)
            .count()
        )
        item = {
            "id": account.id,
            "platform": account.platform,
            "handle": account.handle,
            "followers_count": account.followers_count,
            "profile_url": account.profile_url,
            "is_connected": bool(account.is_connected),
            "source": "live" if account.is_connected else "demo_or_unconnected",
            "last_synced_at": account.last_synced_at.isoformat() if account.last_synced_at else None,
            "post_count": post_count,
        }
        if account.platform == "LinkedIn":
            community = (
                db.query(LinkedInCommunityCredential)
                .filter_by(social_account_id=account.id)
                .one_or_none()
            )
            if community is not None:
                state = dict(community.profile_data or {})
                # Never represent an unauthorized/restricted post listing as zero posts.
                if state.get("post_list_access_status") == "restricted":
                    item["post_count"] = None
                elif state.get("posts_count") is not None:
                    item["post_count"] = state.get("posts_count")
                item["post_list_access_status"] = state.get("post_list_access_status")
                item["linkedin_community"] = {
                    "profile": {
                        "full_name": state.get("full_name") or account.handle,
                        "headline": state.get("headline"),
                        "profile_picture_url": state.get("profile_picture_url"),
                        "member_id": state.get("member_id") or community.provider_account_id,
                    },
                    "connections_count": state.get("connections_count"),
                    "followers": state.get("followers") if state.get("followers") is not None else account.followers_count,
                    "analytics": state.get("analytics_totals") or {},
                    "posts_count": state.get("posts_count"),
                    "posts": state.get("personal_posts") or [],
                    "organizations": state.get("organizations") or [],
                    "granted_scopes": list(community.scopes or []),
                    "warnings": state.get("warnings") or [],
                    "is_sample_data": False,
                }
        result.append(item)

    return {
        "accounts": result,
        **_provider_configuration_status(),
    }


@router.get("/youtube/public/search")
def search_public_youtube_videos(
    query: str = Query(min_length=2, max_length=100),
    max_results: int = Query(default=10, ge=1, le=25),
    channel_id: str | None = Query(
        default=None,
        min_length=10,
        max_length=80,
    ),
    _user: User = Depends(get_current_user),
):
    """Search public YouTube videos using the backend API key."""
    try:
        videos = youtube_search_public_videos(
            query.strip(),
            max_results,
            channel_id,
        )

        return {
            "videos": videos,
            "count": len(videos),
            "source": "youtube_data_api_public",
        }
    except YouTubeProviderError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc


@router.get("/youtube/public/channels/{channel_id}")
def get_public_youtube_channel(
    channel_id: str,
    _user: User = Depends(get_current_user),
):
    """Look up public channel metadata and statistics by channel ID."""
    try:
        return youtube_get_public_channel(channel_id)
    except YouTubeProviderError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc


@router.get("/youtube/public/videos/{video_id}")
def get_public_youtube_video(
    video_id: str,
    _user: User = Depends(get_current_user),
):
    """Look up public video metadata and statistics by video ID."""
    try:
        return youtube_get_public_video(video_id)
    except YouTubeProviderError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc


@router.get("/youtube/connect")
def connect_youtube(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    _creator_profile(db, user)

    _require_provider_setup(
        "YouTube",
        settings.google_oauth_client_id,
        settings.google_oauth_client_secret,
    )

    state = _new_state(db, user.id, "youtube")

    return {
        "authorization_url": youtube_authorization_url(state),
        "expires_in_seconds": settings.oauth_state_ttl_seconds,
    }


@router.get("/youtube/callback")
def youtube_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    return _finish_youtube_callback(
        db,
        code,
        state,
        error,
        error_description,
    )


def _finish_youtube_callback(
    db: Session,
    code: str | None,
    state: str | None,
    error: str | None,
    error_description: str | None = None,
):
    if not state:
        return _frontend_redirect(
            "youtube_error",
            "missing_state",
        )

    try:
        user_id = _consume_state(
            db,
            state,
            "youtube",
        )
    except HTTPException:
        return _frontend_redirect(
            "youtube_error",
            "invalid_state",
        )

    if error:
        return _frontend_redirect(
            "youtube_error",
            "authorization_denied",
            detail=error_description or error,
        )

    if not code:
        return _frontend_redirect(
            "youtube_error",
            "missing_code",
        )

    user = (
        db.query(User)
        .filter_by(id=user_id, is_active=True)
        .first()
    )

    if user is None:
        return _frontend_redirect(
            "youtube_error",
            "user_unavailable",
        )

    try:
        validate_encryption_key()
        profile = _creator_profile(db, user)
        token_data = youtube_exchange_code(code)
        access_token = token_data["access_token"]
        channel = get_my_channel(access_token)

    except TokenEncryptionConfigurationError as exc:
        db.rollback()
        logger.error("YouTube callback encryption configuration error: %s", exc)
        return _frontend_redirect(
            "youtube_error",
            "secure_storage_failed",
            detail=str(exc),
        )

    except HTTPException as exc:
        db.rollback()
        logger.warning("YouTube callback failed for state flow: %s", exc.detail)
        return _frontend_redirect(
            "youtube_error",
            "connection_failed",
            detail=exc.detail,
        )

    except YouTubeProviderError as exc:
        db.rollback()
        logger.warning("YouTube callback provider error: %s", exc)
        return _frontend_redirect(
            "youtube_error",
            "provider_error",
            detail=str(exc),
        )

    except Exception as exc:
        db.rollback()
        logger.error("YouTube callback failed: %s", exc, exc_info=True)
        return _frontend_redirect(
            "youtube_error",
            "connection_failed",
            detail=str(exc) or "unexpected backend error",
        )

    channel_id = str(channel.get("id") or "")
    snippet = channel.get("snippet") or {}
    stats = channel.get("statistics") or {}

    custom_url = snippet.get("customUrl")

    if custom_url:
        handle = (
            str(custom_url)
            if str(custom_url).startswith("@")
            else f"@{custom_url}"
        )[:120]
    else:
        handle = channel_id[:120]

    if not channel_id or not handle:
        return _frontend_redirect(
            "youtube_error",
            "channel_not_found",
        )

    try:
        account = _upsert_connected_account(
            db,
            profile,
            platform="YouTube",
            provider_account_id=channel_id[:255],
            handle=handle,
            followers=max(
                0,
                int(stats.get("subscriberCount") or 0),
            ),
            profile_url=(
                f"https://www.youtube.com/channel/{channel_id}"
            )[:500],
        )

        now = datetime.now(timezone.utc)

        scopes = _provider_scopes(
            token_data.get("scope")
        ) or [
            "youtube.readonly",
            "yt-analytics.readonly",
        ]

        save_oauth_credential(
            db,
            social_account_id=account.id,
            access_token=access_token,
            refresh_token=token_data.get("refresh_token"),
            provider_account_id=channel_id[:255],
            token_type=str(token_data.get("token_type") or "Bearer")[:40],
            scopes=scopes,
            expires_at=now + timedelta(
                seconds=max(
                    60,
                    int(token_data.get("expires_in", 3600) or 3600),
                )
            ),
        )

        db.commit()

    except HTTPException:
        db.rollback()
        return _frontend_redirect(
            "youtube_error",
            "channel_already_connected",
        )

    except TokenEncryptionConfigurationError as exc:
        db.rollback()
        logger.error("YouTube token encryption failed during callback: %s", exc)
        return _frontend_redirect(
            "youtube_error",
            "secure_storage_failed",
            detail=str(exc),
        )

    except SQLAlchemyError as exc:
        db.rollback()
        db_cause = str(getattr(exc, "orig", exc) or type(exc).__name__)
        logger.error(
            "YouTube database persistence failed during callback (%s): %s",
            type(exc).__name__,
            db_cause,
            exc_info=True,
        )
        return _frontend_redirect(
            "youtube_error",
            "connection_failed",
            detail=f"Database error ({type(exc).__name__}): {db_cause[:200]}",
        )

    except Exception as exc:
        db.rollback()
        logger.error("YouTube token storage failed during callback: %s", exc, exc_info=True)
        return _frontend_redirect(
            "youtube_error",
            "connection_failed",
            detail=str(exc) or "unexpected storage error",
        )

    return _frontend_redirect("youtube_connected")


@router.post("/youtube/sync/{social_account_id}")
def sync_youtube(
    social_account_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    profile = _creator_profile(db, user)

    account = (
        db.query(SocialAccount)
        .filter_by(
            id=social_account_id,
            creator_profile_id=profile.id,
            platform="YouTube",
            is_connected=True,
        )
        .one_or_none()
    )

    if account is None:
        raise HTTPException(
            status_code=404,
            detail="Connected YouTube account not found for this creator.",
        )

    try:
        credential = load_oauth_credential(
            db,
            social_account_id=account.id,
        )

        if credential is None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "OAuth credentials are missing. "
                    "Reconnect the YouTube account."
                ),
            )

        access_token = credential.access_token
        access_token_refreshed = False

        def refresh_youtube_access_token() -> str:
            if not credential.refresh_token:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        "The YouTube access token expired and no refresh token is stored. "
                        "Reconnect the account to grant offline access."
                    ),
                )

            refreshed = youtube_refresh_token(credential.refresh_token)
            now = datetime.now(timezone.utc)

            save_oauth_credential(
                db,
                social_account_id=account.id,
                access_token=refreshed["access_token"],
                refresh_token=refreshed.get("refresh_token"),
                provider_account_id=credential.provider_account_id,
                token_type=refreshed.get(
                    "token_type",
                    credential.token_type,
                ),
                scopes=(
                    _provider_scopes(refreshed.get("scope"))
                    or list(credential.scopes)
                ),
                expires_at=now + timedelta(
                    seconds=max(
                        60,
                        int(refreshed.get("expires_in", 3600) or 3600),
                    )
                ),
            )
            return refreshed["access_token"]

        expires_at = (
            _is_aware(credential.expires_at)
            if credential.expires_at
            else None
        )

        if (
            expires_at is None
            and credential.refresh_token
        ) or (
            expires_at is not None
            and expires_at <= datetime.now(timezone.utc) + timedelta(seconds=90)
        ):
            access_token = refresh_youtube_access_token()
            access_token_refreshed = True

        account._provider_account_id = credential.provider_account_id

        try:
            result = sync_youtube_account(
                db,
                account,
                access_token,
            )
        except YouTubeProviderError as exc:
            if exc.status_code != 401 or access_token_refreshed or not credential.refresh_token:
                raise
            access_token = refresh_youtube_access_token()
            result = sync_youtube_account(
                db,
                account,
                access_token,
            )

        db.commit()
        return result

    except HTTPException:
        db.rollback()
        raise

    except YouTubeProviderError as exc:
        db.rollback()
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc

    except TokenEncryptionConfigurationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    except InvalidToken as exc:
        db.rollback()
        logger.error("YouTube stored credential decryption failed for account %s", social_account_id)
        raise HTTPException(
            status_code=409,
            detail=(
                "Stored YouTube credentials could not be decrypted with the current encryption key. "
                "Verify OAUTH_TOKEN_ENCRYPTION_KEY and reconnect the YouTube account."
            ),
        ) from exc

    except Exception as exc:
        db.rollback()
        logger.error("YouTube sync failed for account %s: %s", social_account_id, exc, exc_info=True)
        raise HTTPException(
            status_code=500,
            detail="YouTube sync failed. Check server logs and try again.",
        ) from exc


@router.get("/instagram/connect")
def connect_instagram(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    _creator_profile(db, user)

    _require_provider_setup(
        "Instagram",
        settings.meta_oauth_client_id,
        settings.meta_oauth_client_secret,
    )
    if settings.instagram_api_config_id != INSTAGRAM_UNIFIED_LOGIN_CONFIG_ID:
        raise HTTPException(
            status_code=503,
            detail=(
                "Instagram Unified Login requires "
                f"INSTAGRAM_API_CONFIG_ID={INSTAGRAM_UNIFIED_LOGIN_CONFIG_ID}."
            ),
        )
    if settings.instagram_login_token_type.strip().lower() != "system_user":
        raise HTTPException(
            status_code=503,
            detail=(
                "Instagram Unified Login requires "
                "INSTAGRAM_LOGIN_TOKEN_TYPE=system_user."
            ),
        )

    state = _new_state(db, user.id, "instagram")

    return {
        "authorization_url": instagram_authorization_url(state),
        "redirect_uri": settings.instagram_redirect_uri,
        "expires_in_seconds": settings.oauth_state_ttl_seconds,
    }


@router.get("/instagram/callback")
def instagram_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    if not state:
        return _frontend_redirect(
            "instagram_error",
            "missing_state",
        )

    try:
        user_id = _consume_state(
            db,
            state,
            "instagram",
        )
    except HTTPException:
        return _frontend_redirect(
            "instagram_error",
            "invalid_state",
        )

    if error:
        return _frontend_redirect(
            "instagram_error",
            "authorization_denied",
            detail=error_description or error,
        )

    if not code:
        return _frontend_redirect(
            "instagram_error",
            "missing_code",
        )

    user = (
        db.query(User)
        .filter_by(id=user_id, is_active=True)
        .first()
    )

    if user is None:
        return _frontend_redirect(
            "instagram_error",
            "user_unavailable",
        )

    try:
        profile = _creator_profile(db, user)

        token_data = instagram_exchange_code(code)
        access_token = token_data["access_token"]
        validated_token = instagram_validate_token(token_data)
        system_user_id = instagram_get_system_user_id(
            access_token,
            validated_token.user_id,
        )
        client_business_id = instagram_get_client_business_id(access_token)
        linked_accounts = instagram_list_assigned_accounts(
            access_token,
            system_user_id,
        )
        if not linked_accounts:
            raise InstagramProviderError(
                "Meta returned no Instagram assets from "
                f"/{system_user_id}/assigned_instagram_accounts. Select "
                "and share at least one Instagram professional account in "
                "the Unified Login business authorization flow.",
                403,
            )
        expected_username = (
            settings.instagram_expected_username.strip()
            .lstrip("@")
            .casefold()
        )
        verified_assets = []
        for instagram_asset in linked_accounts:
            instagram_user_id = str(instagram_asset["id"])
            identity = instagram_get_profile(access_token, instagram_user_id)
            if str(identity.get("id") or "") != instagram_user_id:
                raise InstagramProviderError(
                    "Instagram profile ID did not match the assigned "
                    "Instagram asset ID.",
                    502,
                )
            username = str(
                identity.get("username")
                or instagram_asset.get("username")
                or instagram_user_id
            )
            if (
                expected_username
                and username.lstrip("@").casefold() != expected_username
            ):
                continue
            verified_assets.append((instagram_asset, username))

        if expected_username and len(verified_assets) != 1:
            raise InstagramProviderError(
                "Meta did not return exactly one assigned Instagram asset "
                f"matching @{expected_username}. Verify the selected "
                "business asset in the Unified Login flow.",
                403,
            )

        logger.info(
            "Instagram assigned asset identity verification: "
            "expected_username_configured=%s matching_asset_count=%s",
            bool(expected_username),
            len(verified_assets),
        )
        for instagram_asset, username in verified_assets:
            instagram_user_id = str(instagram_asset["id"])
            account = _upsert_connected_account(
                db,
                profile,
                platform="Instagram",
                provider_account_id=instagram_user_id,
                handle=f"@{username.lstrip('@')}",
                followers=identity.get("followers_count"),
                profile_url=(
                    f"https://www.instagram.com/{username.lstrip('@')}/"
                ),
            )
            save_oauth_credential(
                db,
                social_account_id=account.id,
                access_token=access_token,
                refresh_token=None,
                provider_account_id=instagram_user_id,
                token_type=validated_token.token_type,
                scopes=list(validated_token.scopes),
                provider_metadata={
                    "config_id": settings.instagram_api_config_id,
                    "client_business_id": client_business_id,
                    "permitted_roles": instagram_asset["permitted_roles"],
                    "expiration_policy": (
                        "never"
                        if validated_token.expires_at is None
                        else "expires_at"
                    ),
                },
                expires_at=validated_token.expires_at,
            )

        db.commit()

    except HTTPException:
        db.rollback()
        return _frontend_redirect(
            "instagram_error",
            "account_already_connected",
        )

    except InstagramProviderError as exc:
        db.rollback()
        logger.warning("Instagram callback provider error: %s", exc)
        return _frontend_redirect(
            "instagram_error",
            "provider_error",
            detail=str(exc),
        )

    except Exception as exc:
        db.rollback()
        logger.error("Instagram callback failed: %s", exc, exc_info=True)
        return _frontend_redirect(
            "instagram_error",
            "connection_failed",
            detail=str(exc) or "unexpected backend error",
        )

    return _frontend_redirect("instagram_connected")


@router.post("/instagram/sync/{social_account_id}")
def sync_instagram(
    social_account_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    profile = _creator_profile(db, user)

    try:
        account, credential = _instagram_connection(
            db,
            profile,
            social_account_id,
        )
        access_token = credential.access_token
        instagram_user_id = credential.provider_account_id
        result = sync_instagram_account(
            db,
            account,
            access_token,
            instagram_user_id,
            list(credential.scopes),
        )

        db.commit()
        return result

    except HTTPException:
        db.rollback()
        raise

    except InstagramProviderError as exc:
        db.rollback()
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc

    except TokenEncryptionConfigurationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    except InvalidToken as exc:
        db.rollback()
        logger.error(
            "Instagram stored credential decryption failed for account %s",
            social_account_id,
        )
        raise HTTPException(
            status_code=409,
            detail=(
                "Stored Instagram credentials could not be decrypted with "
                "the current encryption key. Verify "
                "OAUTH_TOKEN_ENCRYPTION_KEY and reconnect the account."
            ),
        ) from exc

    except Exception as exc:
        db.rollback()
        logger.error(
            "Instagram sync failed for account %s: %s",
            social_account_id,
            exc,
            exc_info=True,
        )
        raise HTTPException(
            status_code=500,
            detail="Instagram sync failed. Check server logs and try again.",
        ) from exc


@router.get(
    "/instagram/accounts/{social_account_id}/media/{media_id}/comments"
)
def instagram_media_comments(
    social_account_id: int,
    media_id: str = Path(min_length=1, max_length=255, pattern=r"^[0-9_]+$"),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    profile = _creator_profile(db, user)
    account, credential = _instagram_connection(
        db,
        profile,
        social_account_id,
    )
    _require_instagram_scope(credential, "instagram_manage_comments")
    post = (
        db.query(ContentPost)
        .filter_by(
            social_account_id=account.id,
            external_post_id=media_id,
        )
        .one_or_none()
    )
    if post is None:
        raise HTTPException(
            status_code=404,
            detail="Instagram media was not found on this connected account.",
        )
    try:
        comments, pagination_truncated = instagram_list_media_comments(
            media_id,
            credential.access_token,
        )
        return {
            "media_id": media_id,
            "comments": comments,
            "pagination_truncated": pagination_truncated,
        }
    except InstagramProviderError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc


@router.post(
    "/instagram/accounts/{social_account_id}/media/{media_id}/comments/"
    "{comment_id}/replies"
)
def instagram_reply_to_media_comment(
    social_account_id: int,
    message: InstagramCommentReplyRequest,
    media_id: str = Path(min_length=1, max_length=255, pattern=r"^[0-9_]+$"),
    comment_id: str = Path(min_length=1, max_length=255, pattern=r"^[0-9_]+$"),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    profile = _creator_profile(db, user)
    account, credential = _instagram_connection(
        db,
        profile,
        social_account_id,
    )
    _require_instagram_scope(credential, "instagram_manage_comments")
    post = (
        db.query(ContentPost)
        .filter_by(
            social_account_id=account.id,
            external_post_id=media_id,
        )
        .one_or_none()
    )
    if post is None:
        raise HTTPException(
            status_code=404,
            detail="Instagram media was not found on this connected account.",
        )
    try:
        reply = instagram_reply_to_comment(
            media_id,
            comment_id,
            credential.access_token,
            message.message,
        )
        return {"media_id": media_id, "comment_id": comment_id, "reply": reply}
    except InstagramProviderError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc


@router.post(
    "/instagram/accounts/{social_account_id}/publish/photo"
)
def instagram_publish_photo_post(
    social_account_id: int,
    request: InstagramPhotoPublishRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    profile = _creator_profile(db, user)
    _, credential = _instagram_connection(
        db,
        profile,
        social_account_id,
    )
    _require_instagram_scope(credential, "instagram_content_publish")
    try:
        published = instagram_publish_photo(
            credential.provider_account_id,
            credential.access_token,
            str(request.image_url),
            request.caption,
        )
        return {
            "platform": "Instagram",
            "provider_account_id": credential.provider_account_id,
            **published,
        }
    except InstagramProviderError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc


@router.get("/facebook/connect")
def connect_facebook(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    _creator_profile(db, user)

    _require_provider_setup(
        "Facebook",
        settings.meta_oauth_client_id,
        settings.meta_oauth_client_secret,
    )

    state = _new_state(db, user.id, "facebook")

    return {
        "authorization_url": facebook_authorization_url(state),
        "redirect_uri": settings.facebook_oauth_redirect_uri,
        "expires_in_seconds": settings.oauth_state_ttl_seconds,
    }


@router.get("/facebook/callback")
def facebook_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    if not state:
        return _frontend_redirect(
            "facebook_error",
            "missing_state",
        )

    try:
        user_id = _consume_state(
            db,
            state,
            "facebook",
        )
    except HTTPException:
        return _frontend_redirect(
            "facebook_error",
            "invalid_state",
        )
    except Exception:
        db.rollback()
        logger.error(
            "Facebook callback state validation failed",
            exc_info=True,
        )
        return _frontend_redirect(
            "facebook_error",
            "connection_failed",
            detail="Could not validate the Facebook sign-in session. Start again.",
        )

    if error:
        return _frontend_redirect(
            "facebook_error",
            "authorization_denied",
            detail=error_description or error,
        )

    if not code:
        return _frontend_redirect(
            "facebook_error",
            "missing_code",
        )

    try:
        user = (
            db.query(User)
            .filter_by(id=user_id, is_active=True)
            .first()
        )
    except Exception:
        db.rollback()
        logger.error(
            "Facebook callback could not load its user",
            exc_info=True,
        )
        return _frontend_redirect(
            "facebook_error",
            "connection_failed",
            detail="Could not load the CreatorIQ account. Start again.",
        )

    if user is None:
        return _frontend_redirect(
            "facebook_error",
            "user_unavailable",
        )

    permissions = {}
    token_debug = None
    identity = None
    discovery_diagnostics = {}
    try:
        profile = _creator_profile(db, user)

        user_token = facebook_exchange_code(code)
        token_debug = user_token.get("debug_token")
        permissions = facebook_list_permissions(
            user_token["access_token"]
        )
        permission_statuses = {
            permission: permissions.get(permission, "missing")
            for permission in FACEBOOK_DIAGNOSTIC_PERMISSIONS
        }
        logger.info(
            "Facebook OAuth permission statuses: %s",
            permission_statuses,
        )

        if token_debug is not None:
            identity = facebook_get_identity(
                user_token["access_token"],
                token_type=token_debug.get("token_type"),
            )
            discovery = facebook_discover_pages(
                user_token["access_token"],
                token_debug=token_debug,
                identity=identity,
                permissions=permissions,
            )
            pages = discovery["pages"]
            discovery_diagnostics = discovery.get("diagnostics") or {}
        else:
            pages = facebook_list_pages(
                user_token["access_token"]
            )

        logger.info(
            "Facebook Page discovery returned %d Page(s): %s",
            len(pages),
            [
                {
                    "id": str(page.get("id") or ""),
                    "name": str(page.get("name") or ""),
                    "tasks": page.get("tasks") or page.get("permitted_tasks") or [],
                    "source": (
                        (discovery_diagnostics.get("sources_by_page_id") or {})
                        .get(str(page.get("id") or ""), "me/accounts")
                    ),
                    "has_page_token": bool(page.get("access_token")),
                }
                for page in pages
            ],
        )

        if not pages:
            debug_scopes = set((token_debug or {}).get("scopes") or [])
            pages_show_list_status = permissions.get(
                "pages_show_list",
                "granted" if "pages_show_list" in debug_scopes else "missing",
            )
            if pages_show_list_status != "granted":
                configured_login = bool(settings.facebook_oauth_config_id)
                detail = (
                    "Meta reports pages_show_list="
                    f"{pages_show_list_status}. "
                )
                if configured_login:
                    detail += (
                        "This flow uses the configured Facebook Login "
                        "configuration; check that configuration's requested "
                        "permissions and have the user reauthorize."
                    )
                else:
                    detail += (
                        "The app requested pages_show_list, but Meta did not "
                        "grant it; review the consent selection and app "
                        "permission availability, then reauthorize."
                    )
                return _frontend_redirect(
                    "facebook_error",
                    "pages_permission_missing",
                    detail=detail,
                )

            bm_status = permissions.get(
                "business_management",
                "granted" if "business_management" in debug_scopes else "missing",
            )
            detail_parts = [
                "Meta granted pages_show_list but /me/accounts returned 0 Pages. "
                f"business_management status={bm_status}; "
                "this result alone does not establish that "
                "business_management is required."
            ]
            if token_debug is not None:
                token_type = token_debug.get("token_type") or "unknown"
                me_id = (identity or {}).get("id") or token_debug.get("user_id") or "unknown"
                target_ids = discovery_diagnostics.get("granular_target_ids") or []
                detail_parts.append(
                    f"token_type={token_type}; me_id={me_id}; "
                    f"selected_targets={len(target_ids)}"
                )
                target_errors = discovery_diagnostics.get("target_errors") or {}
                if target_errors:
                    first_error = next(iter(target_errors.values()))
                    detail_parts.append(f"target_lookup={first_error}")
                logger.warning(
                    "Facebook OAuth returned 0 Pages: token_type=%s me_id=%s "
                    "permissions=%s diagnostics=%s",
                    token_type,
                    me_id,
                    permission_statuses,
                    discovery_diagnostics,
                )
            return _frontend_redirect(
                "facebook_error",
                "no_managed_pages",
                detail=" ".join(detail_parts),
            )

        connected_page_ids = set()
        pages_missing_tokens = 0
        debug_scopes = set((token_debug or {}).get("scopes") or [])
        granted_scopes = [
            scope
            for scope in FACEBOOK_DIAGNOSTIC_PERMISSIONS
            if permissions.get(scope) == "granted" or scope in debug_scopes
        ]
        if not granted_scopes:
            granted_scopes = [
                scope
                for scope in FACEBOOK_SCOPES
                if permissions.get(scope) == "granted"
            ]

        for page in pages:
            page_id = str(page.get("id") or "")
            page_token = str(page.get("access_token") or "")

            if not page_id or page_id in connected_page_ids:
                continue
            if not page_token:
                pages_missing_tokens += 1
                continue

            followers_value = (
                page.get("fan_count")
                if page.get("fan_count") is not None
                else page.get("followers_count")
            )
            account = _upsert_connected_account(
                db,
                profile,
                platform="Facebook",
                provider_account_id=page_id,
                handle=str(page.get("name") or page_id),
                followers=followers_value,
                profile_url=page.get("link"),
            )

            save_oauth_credential(
                db,
                social_account_id=account.id,
                access_token=page_token,
                refresh_token=None,
                provider_account_id=page_id,
                token_type="Bearer",
                scopes=granted_scopes,
                provider_metadata={
                    "auth_token_type": (token_debug or {}).get("token_type") or "USER",
                    "authenticated_user_id": (
                        (identity or {}).get("id")
                        or (token_debug or {}).get("user_id")
                        or None
                    ),
                    "tasks": list(
                        page.get("tasks") or page.get("permitted_tasks") or []
                    ),
                    "discovery_source": (
                        (discovery_diagnostics.get("sources_by_page_id") or {})
                        .get(page_id, "me/accounts")
                    ),
                    "uses_system_user_token": bool(
                        page.get("_uses_system_user_token")
                    ),
                    "config_id": settings.facebook_oauth_config_id.strip() or None,
                },
                expires_at=None,
            )
            connected_page_ids.add(page_id)

        if not connected_page_ids:
            db.rollback()
            target_errors = discovery_diagnostics.get("target_errors") or {}
            detail = (
                f"Meta returned {len(pages)} Page(s) from /me/accounts, "
                f"but none included a Page access token "
                f"({pages_missing_tokens} missing)."
            )
            if target_errors:
                detail += f" Lookup error: {next(iter(target_errors.values()))}"
            return _frontend_redirect(
                "facebook_error",
                "page_access_token_missing",
                detail=detail,
            )

        db.commit()

    except HTTPException as exc:
        db.rollback()
        if exc.status_code == 409:
            return _frontend_redirect(
                "facebook_error",
                "page_already_connected",
                detail=str(exc.detail),
            )
        return _frontend_redirect(
            "facebook_error",
            "connection_failed",
            detail=f"CreatorIQ rejected Facebook persistence (HTTP {exc.status_code}).",
        )

    except FacebookProviderError as exc:
        db.rollback()
        detail = exc.diagnostic_summary
        permission_not_granted = (
            permissions
            and permissions.get("pages_show_list") != "granted"
        )
        permission_rejection = (
            exc.status_code == 403
            or exc.provider_status_code == 403
            or exc.provider_code in (10, 200)
        )
        if permission_not_granted and permission_rejection:
            permission_status = permissions.get("pages_show_list", "missing")
            detail = (
                f"Meta reports pages_show_list={permission_status}; "
                f"/me/accounts failed: {detail}"
            )
            reason = "pages_permission_missing"
        else:
            reason = "provider_error"
        logger.warning("Facebook callback provider error: %s", detail)
        return _frontend_redirect(
            "facebook_error",
            reason,
            detail=detail,
        )

    except Exception as exc:
        db.rollback()
        logger.error("Facebook callback failed: %s", exc, exc_info=True)
        return _frontend_redirect(
            "facebook_error",
            "connection_failed",
            detail=str(exc) or "unexpected backend error",
        )

    return _frontend_redirect("facebook_connected")


@router.post("/facebook/sync/{social_account_id}")
def sync_facebook(
    social_account_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    profile = _creator_profile(db, user)

    account = (
        db.query(SocialAccount)
        .filter_by(
            id=social_account_id,
            creator_profile_id=profile.id,
            platform="Facebook",
            is_connected=True,
        )
        .one_or_none()
    )

    if account is None:
        raise HTTPException(
            status_code=404,
            detail="Connected Facebook Page not found for this Creator.",
        )

    try:
        credential = load_oauth_credential(
            db,
            social_account_id=account.id,
        )

        if credential is None:
            raise HTTPException(
                status_code=409,
                detail="Facebook Page credentials are missing. Reconnect the Page.",
            )

        account._provider_account_id = credential.provider_account_id

        result = sync_facebook_page(
            db,
            account,
            credential.access_token,
        )

        db.commit()
        return result

    except HTTPException:
        db.rollback()
        raise

    except FacebookProviderError as exc:
        db.rollback()
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc

    except TokenEncryptionConfigurationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    except InvalidToken as exc:
        db.rollback()
        logger.error(
            "Facebook stored credential decryption failed for account %s",
            social_account_id,
        )
        raise HTTPException(
            status_code=409,
            detail=(
                "Stored Facebook credentials could not be decrypted with "
                "the current encryption key. Verify "
                "OAUTH_TOKEN_ENCRYPTION_KEY and reconnect the Page."
            ),
        ) from exc

    except Exception as exc:
        db.rollback()
        logger.error(
            "Facebook sync failed for account %s: %s",
            social_account_id,
            exc,
            exc_info=True,
        )
        raise HTTPException(
            status_code=500,
            detail="Facebook sync failed. Check server logs and try again.",
        ) from exc


@router.get("/x/connect")
def connect_x(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    _creator_profile(db, user)

    _require_provider_setup(
        "X",
        settings.x_client_id,
        settings.x_client_secret,
    )

    logger.info("X OAuth connect: starting authorization flow for user %s", user.id)

    state = _new_state(db, user.id, "x")
    verifier = x_derive_code_verifier(state)

    return {
        "authorization_url": x_authorization_url(
            state,
            verifier,
        ),
        "expires_in_seconds": settings.oauth_state_ttl_seconds,
    }


@router.get("/x/callback")
def x_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    if not state:
        return _frontend_redirect("x_error", "missing_state")

    # Prefer the PKCE verifier stored by the Twitter login route. Fall back to
    # deriving it from the state for flows (e.g. /integrations/x/connect) that
    # do not store a verifier.
    stored_row = (
        db.query(OAuthState)
        .filter_by(
            state_hash=hashlib.sha256(state.encode("utf-8")).hexdigest(),
            provider="x",
        )
        .one_or_none()
    )
    stored_verifier = stored_row.code_verifier if stored_row is not None else None

    try:
        user_id = _consume_state(db, state, "x")
    except HTTPException:
        return _frontend_redirect("x_error", "invalid_state")

    if error:
        return _frontend_redirect("x_error", "authorization_denied", detail=error_description or error)

    if not code:
        return _frontend_redirect("x_error", "missing_code")

    user = (
        db.query(User)
        .filter_by(id=user_id, is_active=True)
        .first()
    )

    if user is None:
        return _frontend_redirect("x_error", "user_unavailable")

    try:
        logger.info("X OAuth callback: exchanging code for user %s", user_id)

        profile = _creator_profile(db, user)

        token_data = x_exchange_code(
            code,
            stored_verifier or x_derive_code_verifier(state),
        )

        access_token = token_data["access_token"]
        logger.info("X OAuth callback: token exchanged successfully")

        identity = x_get_profile(access_token)

        x_id = str(identity.get("id") or "")
        username = str(identity.get("username") or x_id)

        public_metrics = identity.get("public_metrics") or {}

        if not x_id:
            return _frontend_redirect("x_error", "account_id_missing")

        account = _upsert_connected_account(
            db,
            profile,
            platform="X",
            provider_account_id=x_id,
            handle=f"@{username.lstrip('@')}",
            followers=public_metrics.get("followers_count"),
            profile_url=(
                identity.get("url")
                or f"https://x.com/{username.lstrip('@')}"
            ),
        )

        now = datetime.now(timezone.utc)

        save_oauth_credential(
            db,
            social_account_id=account.id,
            access_token=access_token,
            refresh_token=token_data.get("refresh_token"),
            provider_account_id=x_id,
            token_type=token_data.get("token_type", "Bearer"),
            scopes=(
                _provider_scopes(token_data.get("scope"))
                or ["users.read", "tweet.read", "offline.access"]
            ),
            expires_at=now + timedelta(
                seconds=max(
                    60,
                    int(token_data.get("expires_in", 7200) or 7200),
                )
            ),
        )

        db.commit()

        logger.info(
            "X OAuth callback: account connected for user %s (X ID: %s)",
            user_id,
            x_id,
        )

    except TokenEncryptionConfigurationError as exc:
        db.rollback()
        logger.error("X OAuth token encryption failed: %s", exc)
        return _frontend_redirect("x_error", "secure_storage_failed")

    except HTTPException:
        db.rollback()
        return _frontend_redirect("x_error", "account_already_connected")

    except XProviderError as exc:
        db.rollback()
        logger.warning("X callback provider error: %s", exc)
        return _frontend_redirect("x_error", "provider_error", detail=str(exc))

    except Exception as exc:
        db.rollback()
        logger.error("X OAuth callback failed: %s", exc, exc_info=True)
        return _frontend_redirect(
            "x_error",
            "connection_failed",
            detail=str(exc) or "unexpected backend error",
        )

    return _frontend_redirect("x_connected")


@router.post("/x/sync/{social_account_id}")
def sync_x(
    social_account_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    profile = _creator_profile(db, user)

    account = (
        db.query(SocialAccount)
        .filter_by(
            id=social_account_id,
            creator_profile_id=profile.id,
            platform="X",
            is_connected=True,
        )
        .one_or_none()
    )

    if account is None:
        raise HTTPException(
            status_code=404,
            detail="Connected X account not found for this creator.",
        )

    try:
        credential = load_oauth_credential(
            db,
            social_account_id=account.id,
        )

        if credential is None:
            raise HTTPException(
                status_code=409,
                detail="X OAuth credentials are missing. Reconnect the account.",
            )

        access_token = credential.access_token
        access_token_refreshed = False

        def refresh_x_access_token() -> str:
            if not credential.refresh_token:
                raise HTTPException(
                    status_code=409,
                    detail="X token is invalid or expired. Reconnect the account.",
                )
            try:
                refreshed = x_refresh_token(credential.refresh_token)
            except XProviderError as exc:
                if x_is_invalid_token_error(exc):
                    raise HTTPException(
                        status_code=409,
                        detail="X refresh token is invalid or expired. Reconnect the account.",
                    ) from exc
                raise

            now = datetime.now(timezone.utc)
            save_oauth_credential(
                db,
                social_account_id=account.id,
                access_token=refreshed["access_token"],
                refresh_token=refreshed.get("refresh_token", credential.refresh_token),
                provider_account_id=credential.provider_account_id,
                token_type=refreshed.get("token_type", credential.token_type),
                scopes=_provider_scopes(refreshed.get("scope")) or list(credential.scopes),
                expires_at=now + timedelta(
                    seconds=max(60, int(refreshed.get("expires_in", 7200) or 7200))
                ),
            )
            return refreshed["access_token"]

        expires_at = (
            _is_aware(credential.expires_at)
            if credential.expires_at
            else None
        )

        if (
            expires_at
            and expires_at <= datetime.now(timezone.utc) + timedelta(seconds=90)
        ):
            access_token = refresh_x_access_token()
            access_token_refreshed = True

        try:
            result = sync_x_account(
                db,
                account,
                access_token,
                credential.provider_account_id,
            )
        except XProviderError as exc:
            if not x_is_invalid_token_error(exc) or access_token_refreshed:
                raise
            access_token = refresh_x_access_token()
            try:
                result = sync_x_account(
                    db,
                    account,
                    access_token,
                    credential.provider_account_id,
                )
            except XProviderError as retry_exc:
                if x_is_invalid_token_error(retry_exc):
                    raise HTTPException(
                        status_code=409,
                        detail="X access token remains invalid after refresh. Reconnect the account.",
                    ) from retry_exc
                raise

        db.commit()
        return result

    except HTTPException:
        db.rollback()
        raise

    except XProviderError as exc:
        db.rollback()
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc

    except TokenEncryptionConfigurationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="X sync failed. Check server logs and try again.",
        ) from exc


@router.get("/linkedin/community/connect")
def connect_linkedin_community(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    _creator_profile(db, user)
    _require_provider_setup(
        "LinkedIn Community",
        settings.linkedin_community_client_id,
        settings.linkedin_community_client_secret,
    )
    state = _new_state(db, user.id, "linkedin_community")
    return {
        "authorization_url": build_community_authorization_url(state),
        "expires_in_seconds": settings.oauth_state_ttl_seconds,
        "requested_scopes": community_scopes(),
    }


def _consume_linkedin_community_state(db: Session, raw_state: str) -> int:
    if not raw_state or len(raw_state) > 512:
        raise HTTPException(status_code=400, detail="Invalid OAuth state. Start account connection again.")
    state_hash = hashlib.sha256(raw_state.encode("utf-8")).hexdigest()
    row = (
        db.query(OAuthState)
        .filter_by(state_hash=state_hash, provider="linkedin_community")
        .one_or_none()
    )
    if row is None:
        raise HTTPException(status_code=400, detail="OAuth state is invalid or already used.")
    if getattr(row, "consumed_at", None) is not None:
        raise HTTPException(status_code=409, detail="OAuth callback has already been processed.")
    expires_at = _is_aware(row.expires_at)
    if expires_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="OAuth state expired. Start account connection again.")
    row.consumed_at = datetime.now(timezone.utc)
    db.add(row)
    db.commit()
    return row.user_id


@router.get("/linkedin/community/callback")
def linkedin_community_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    if not state:
        return _frontend_redirect("linkedin_error", "missing_state")
    try:
        user_id = _consume_linkedin_community_state(db, state)
    except HTTPException as exc:
        if exc.status_code == 409:
            return _frontend_redirect("linkedin_connected", "already_processed")
        return _frontend_redirect("linkedin_error", "invalid_state")
    if error:
        return _frontend_redirect("linkedin_error", "authorization_denied", detail=error_description or error)
    if not code:
        return _frontend_redirect("linkedin_error", "missing_code")
    user = db.query(User).filter_by(id=user_id, is_active=True).first()
    if user is None:
        return _frontend_redirect("linkedin_error", "user_unavailable")
    try:
        profile = _creator_profile(db, user)
        token_data = exchange_community_authorization_code(code)
        access_token = token_data["access_token"]
        identity = get_community_profile(access_token)
        member_id = identity["member_id"]
        full_name = identity["full_name"] or member_id

        credential_row = (
            db.query(LinkedInCommunityCredential)
            .join(SocialAccount, SocialAccount.id == LinkedInCommunityCredential.social_account_id)
            .filter(
                SocialAccount.creator_profile_id == profile.id,
                SocialAccount.platform == "LinkedIn",
                LinkedInCommunityCredential.provider_account_id == member_id,
            )
            .one_or_none()
        )
        if credential_row is not None:
            account = db.get(SocialAccount, credential_row.social_account_id)
        else:
            account = _upsert_connected_account(
                db,
                profile,
                platform="LinkedIn",
                provider_account_id=member_id,
                handle=full_name[:120],
                followers=None,
                profile_url="https://www.linkedin.com/",
            )

        account.handle = full_name[:120]
        account.is_connected = True
        account.profile_url = account.profile_url or "https://www.linkedin.com/"
        now = datetime.now(timezone.utc)
        expires_in = max(60, int(token_data.get("expires_in", 3600) or 3600))
        granted_scopes = _provider_scopes(token_data.get("scope")) or community_scopes()
        expires_at = now + timedelta(seconds=expires_in)
        existing_profile_data = (
            dict(credential_row.profile_data or {})
            if credential_row is not None
            else {}
        )
        merged_profile_data = {**existing_profile_data, **dict(identity)}
        save_linkedin_community_credential(
            db,
            social_account_id=account.id,
            provider_account_id=member_id,
            access_token=access_token,
            refresh_token=token_data.get("refresh_token"),
            token_type=token_data.get("token_type", "Bearer"),
            scopes=granted_scopes,
            expires_at=expires_at,
            profile_data=merged_profile_data,
        )
        account.last_synced_at = now
        try:
            _sync_linkedin_community_account(
                db,
                account,
                member_id=member_id,
                access_token=access_token,
                refresh_token=token_data.get("refresh_token"),
                token_type=token_data.get("token_type", "Bearer"),
                scopes=granted_scopes,
                expires_at=expires_at,
                identity=identity,
            )
        except LinkedInCommunityProviderError as sync_exc:
            logger.warning("Initial LinkedIn Community sync in callback was partial: %s", sync_exc)
        db.commit()
    except LinkedInCommunityProviderError as exc:
        db.rollback()
        logger.warning("LinkedIn Community callback provider error: %s", exc)
        return _frontend_redirect("linkedin_error", "provider_error", detail=str(exc))
    except Exception as exc:
        db.rollback()
        logger.error("LinkedIn Community callback failed: %s", exc, exc_info=True)
        return _frontend_redirect("linkedin_error", "connection_failed", detail=str(exc) or "unexpected backend error")
    return _frontend_redirect("linkedin_connected")


def _sync_linkedin_community_account(
    db: Session,
    account: SocialAccount,
    *,
    member_id: str,
    access_token: str,
    refresh_token: str | None,
    token_type: str,
    scopes: list[str],
    expires_at: datetime | None,
    identity: dict | None = None,
) -> dict:
    identity = identity or get_community_profile(access_token)
    member_id = identity.get("member_id") or member_id

    warnings: list[str] = []

    # Aggregate personal post analytics are fetched independently of post listing.
    creator = get_member_creator_analytics(access_token)
    warnings.extend(creator.get("warnings") or [])
    daily_analytics = get_member_creator_daily_analytics(access_token, days=30)
    warnings.extend(daily_analytics.get("warnings") or [])

    # Individual post listing is separate and must not block aggregates.
    post_result = {
        "post_list_access_status": "restricted",
        "posts_count": None,
        "posts": [],
        "warning": "Individual personal post retrieval requires additional LinkedIn API permission. Your aggregate creator analytics are still available.",
    }
    try:
        post_result = get_member_posts(access_token, member_id)
        if post_result.get("warning"):
            warnings.append(str(post_result["warning"]))
    except LinkedInCommunityProviderError as exc:
        warnings.append(f"post_list: {exc}")

    connections = None
    try:
        connections = get_connections_count(access_token, member_id)
    except LinkedInCommunityProviderError as exc:
        if exc.status_code == 403:
            warnings.append(
                "Connections count is unavailable because the LinkedIn app lacks Partner Program access (Connections API returned 403)."
            )
        else:
            warnings.append(str(exc))

    followers = None
    try:
        followers = get_member_follower_count(access_token)
    except LinkedInCommunityProviderError as exc:
        warnings.append(str(exc))

    organizations = []
    try:
        organizations = get_organization_analytics(access_token)
    except LinkedInCommunityProviderError as exc:
        warnings.append(str(exc))

    account.handle = identity.get("full_name") or account.handle
    account.profile_url = account.profile_url or "https://www.linkedin.com/"
    if followers is not None:
        account.followers_count = followers
    account.is_connected = True
    sync_time = datetime.now(timezone.utc)
    account.last_synced_at = sync_time

    metrics = creator.get("metrics") or {}
    available: list[str] = []
    for field, value in (
        ("followers_count", followers),
        ("impressions", metrics.get("impressions")),
        ("members_reached", metrics.get("members_reached")),
        ("reactions", metrics.get("reactions")),
        ("comments", metrics.get("comments")),
        ("reshares", metrics.get("reshares")),
    ):
        if value is not None:
            available.append(field)

    today = date.today()
    daily = db.query(AccountMetric).filter_by(social_account_id=account.id, recorded_on=today).one_or_none()
    if daily is None:
        daily = AccountMetric(
            social_account_id=account.id,
            recorded_on=today,
            followers_count=followers,
            # Keep legacy-compatible aggregates for existing analytics consumers.
            views=metrics.get("impressions") or 0,
            likes=metrics.get("reactions") or 0,
            comments=metrics.get("comments") or 0,
            shares=metrics.get("reshares") or 0,
            metrics_available=available,
            source="linkedin_member_creator_analytics",
        )
        db.add(daily)
    else:
        if followers is not None:
            daily.followers_count = followers
        if metrics.get("impressions") is not None:
            daily.views = metrics["impressions"]
        if metrics.get("reactions") is not None:
            daily.likes = metrics["reactions"]
        if metrics.get("comments") is not None:
            daily.comments = metrics["comments"]
        if metrics.get("reshares") is not None:
            daily.shares = metrics["reshares"]
        daily.metrics_available = sorted(set(daily.metrics_available or []) | set(available))
        daily.source = "linkedin_member_creator_analytics"

    # Persist real daily series where supported (no duplicates, no fabricated data).
    # MEMBERS_REACHED is intentionally excluded from DAILY aggregation by spec.
    series = (daily_analytics or {}).get("series") or {}
    by_day: dict[date, dict] = {}
    for metric_key, field in (
        ("impressions", "views"),
        ("reactions", "likes"),
        ("comments", "comments"),
        ("reshares", "shares"),
    ):
        for point in series.get(metric_key) or []:
            if not isinstance(point, dict):
                continue
            day_str = point.get("date")
            count = point.get("count")
            if not day_str or count is None:
                continue
            try:
                point_day = date.fromisoformat(str(day_str)[:10])
            except Exception:
                continue
            if point_day.year < 2000:
                continue
            rec = by_day.setdefault(point_day, {"available": set(), "fields": {}})
            try:
                rec["fields"][field] = max(0, int(float(count)))
            except (TypeError, ValueError):
                continue
            rec["available"].add(metric_key)
    for point_day, rec in by_day.items():
        if point_day == today:
            continue  # today's TOTAL snapshot remains authoritative
        row = db.query(AccountMetric).filter_by(social_account_id=account.id, recorded_on=point_day).one_or_none()
        if row is None:
            row = AccountMetric(
                social_account_id=account.id,
                recorded_on=point_day,
                source="linkedin_member_creator_daily_analytics",
            )
            db.add(row)
        for field_name, value in rec["fields"].items():
            setattr(row, field_name, value)
        row.metrics_available = sorted(set(row.metrics_available or []) | rec["available"])
        row.source = "linkedin_member_creator_daily_analytics"

    analytics_state = {
        **dict(identity),
        "connections_count": connections,
        "followers": followers,
        "analytics_totals": metrics,
        "daily_analytics": daily_analytics,
        "post_list_access_status": post_result.get("post_list_access_status"),
        "posts_count": post_result.get("posts_count"),
        "personal_posts": post_result.get("posts") or [],
        "organizations": organizations,
        "granted_scopes": list(scopes or []),
        "api_version": settings.linkedin_community_api_version,
        "warnings": warnings,
        "is_sample_data": False,
        "last_synced_at": sync_time.isoformat(),
    }

    save_linkedin_community_credential(
        db,
        social_account_id=account.id,
        provider_account_id=identity.get("member_id") or member_id,
        access_token=access_token,
        refresh_token=refresh_token,
        token_type=token_type,
        scopes=list(scopes or []),
        expires_at=expires_at,
        profile_data=analytics_state,
    )
    return {
        "platform": "LinkedIn",
        "provider_account_id": identity.get("member_id") or member_id,
        "profile": identity,
        "connections_count": connections,
        "followers": followers,
        "analytics": metrics,
        "daily_analytics": daily_analytics,
        "post_list_access_status": post_result.get("post_list_access_status"),
        "posts_count": post_result.get("posts_count"),
        "posts": post_result.get("posts") or [],
        "organizations": organizations,
        "granted_scopes": list(scopes or []),
        "profile_viewers": None,
        "search_appearances": None,
        "is_sample_data": False,
        "warnings": warnings,
        "last_synced_at": sync_time.isoformat(),
    }


@router.post("/linkedin/community/sync")
def sync_linkedin_community(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    profile = _creator_profile(db, user)
    credential_row = (
        db.query(LinkedInCommunityCredential)
        .join(SocialAccount, SocialAccount.id == LinkedInCommunityCredential.social_account_id)
        .filter(SocialAccount.creator_profile_id == profile.id, SocialAccount.platform == "LinkedIn")
        .order_by(LinkedInCommunityCredential.updated_at.desc())
        .first()
    )
    if credential_row is None:
        raise HTTPException(status_code=404, detail="Connected LinkedIn Community account not found.")
    account = db.get(SocialAccount, credential_row.social_account_id)
    try:
        credential = load_linkedin_community_credential(db, social_account_id=account.id)
        if credential is None:
            raise HTTPException(status_code=409, detail="LinkedIn Community OAuth credentials are missing.")
        access_token = credential.access_token
        refresh_token = credential.refresh_token
        scopes = list(credential.scopes)
        expires_at = _is_aware(credential.expires_at) if credential.expires_at else None
        token_refreshed = False

        def refresh_community_token() -> str:
            nonlocal refresh_token, scopes, expires_at
            if not refresh_token:
                raise HTTPException(status_code=409, detail="LinkedIn refresh token is unavailable. Reconnect the Community account.")
            refreshed = refresh_community_access_token(refresh_token)
            now_dt = datetime.now(timezone.utc)
            new_access = refreshed["access_token"]
            refresh_token = refreshed.get("refresh_token", refresh_token)
            scopes = _provider_scopes(refreshed.get("scope")) or scopes
            expires_at = now_dt + timedelta(seconds=max(60, int(refreshed.get("expires_in", 3600) or 3600)))
            save_linkedin_community_credential(
                db,
                social_account_id=account.id,
                provider_account_id=credential.provider_account_id,
                access_token=new_access,
                refresh_token=refresh_token,
                token_type=refreshed.get("token_type", credential.token_type),
                scopes=scopes,
                expires_at=expires_at,
                profile_data=credential.profile_data,
            )
            return new_access

        if expires_at and expires_at <= datetime.now(timezone.utc) + timedelta(seconds=90):
            access_token = refresh_community_token()
            token_refreshed = True

        member_id = str((credential.profile_data or {}).get("member_id") or credential.provider_account_id or "")
        try:
            response_payload = _sync_linkedin_community_account(
                db,
                account,
                member_id=member_id,
                access_token=access_token,
                refresh_token=refresh_token,
                token_type=credential.token_type,
                scopes=scopes,
                expires_at=expires_at,
            )
        except LinkedInCommunityProviderError as exc:
            if exc.status_code != 401 or token_refreshed or not refresh_token:
                raise
            access_token = refresh_community_token()
            response_payload = _sync_linkedin_community_account(
                db,
                account,
                member_id=member_id,
                access_token=access_token,
                refresh_token=refresh_token,
                token_type=credential.token_type,
                scopes=scopes,
                expires_at=expires_at,
            )

        db.commit()
        return response_payload
    except HTTPException:
        db.rollback()
        raise
    except TokenEncryptionConfigurationError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except InvalidToken as exc:
        db.rollback()
        logger.error("LinkedIn Community stored credential decryption failed")
        raise HTTPException(
            status_code=409,
            detail="Stored LinkedIn Community credentials could not be decrypted with the current encryption key. Reconnect LinkedIn.",
        ) from exc
    except LinkedInCommunityProviderError as exc:
        db.rollback()
        logger.warning("LinkedIn Community sync provider error: endpoint_sync status=%s detail=%s", exc.status_code, str(exc))
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        logger.error("LinkedIn Community sync failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="LinkedIn Community sync failed. Check server logs and retry.") from exc


@router.get("/linkedin/community/status")
def linkedin_community_status(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    profile = _creator_profile(db, user)
    credential_row = (
        db.query(LinkedInCommunityCredential)
        .join(SocialAccount, SocialAccount.id == LinkedInCommunityCredential.social_account_id)
        .filter(SocialAccount.creator_profile_id == profile.id, SocialAccount.platform == "LinkedIn")
        .order_by(LinkedInCommunityCredential.updated_at.desc())
        .first()
    )
    if credential_row is None:
        return {
            "connected": False,
            "profile": None,
            "connections_count": None,
            "followers": None,
            "analytics": {},
            "post_list_access_status": None,
            "posts_count": None,
            "posts": [],
            "organizations": [],
            "profile_viewers": None,
            "search_appearances": None,
            "is_sample_data": False,
            "warnings": ["LinkedIn Community account is not connected."],
        }
    account = db.get(SocialAccount, credential_row.social_account_id)
    state = dict(credential_row.profile_data or {})
    analytics = state.get("analytics_totals") or state.get("analytics") or {}
    if not analytics:
        # Fallback: derive totals from latest stored daily account metric if present.
        latest_metric = (
            db.query(AccountMetric)
            .filter_by(social_account_id=account.id)
            .order_by(AccountMetric.recorded_on.desc())
            .first()
        )
        if latest_metric is not None:
            analytics = {
                "impressions": latest_metric.views if "impressions" in (latest_metric.metrics_available or []) else None,
                "members_reached": None,
                "reactions": latest_metric.likes if "reactions" in (latest_metric.metrics_available or []) else None,
                "comments": latest_metric.comments if "comments" in (latest_metric.metrics_available or []) else None,
                "reshares": latest_metric.shares if "reshares" in (latest_metric.metrics_available or []) else None,
            }
    followers = state.get("followers")
    if followers is None and account.followers_count:
        followers = account.followers_count
    return {
        "connected": bool(account.is_connected),
        "profile": {
            "provider_account_id": state.get("provider_account_id") or credential_row.provider_account_id,
            "member_id": state.get("member_id") or credential_row.provider_account_id,
            "full_name": state.get("full_name") or account.handle,
            "headline": state.get("headline"),
            "profile_picture_url": state.get("profile_picture_url"),
        },
        "connections_count": state.get("connections_count"),
        "followers": followers,
        "analytics": analytics,
        "post_list_access_status": state.get("post_list_access_status"),
        "posts_count": state.get("posts_count"),
        "posts": state.get("personal_posts") or [],
        "organizations": state.get("organizations") or [],
        "granted_scopes": list(credential_row.scopes or []),
        "daily_analytics": state.get("daily_analytics"),
        "profile_viewers": None,
        "search_appearances": None,
        "is_sample_data": False,
        "warnings": state.get("warnings") or [],
        "last_synced_at": state.get("last_synced_at") or (account.last_synced_at.isoformat() if account.last_synced_at else None),
    }


@router.get("/linkedin/connect")
def connect_linkedin(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    _creator_profile(db, user)

    _require_provider_setup(
        "LinkedIn",
        settings.linkedin_client_id,
        settings.linkedin_client_secret,
    )

    state = _new_state(db, user.id, "linkedin")

    return {
        "authorization_url": linkedin_authorization_url(state),
        "expires_in_seconds": settings.oauth_state_ttl_seconds,
        "requested_scopes": linkedin_scopes(),
    }


@router.get("/linkedin/callback")
def linkedin_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    if not state:
        return _frontend_redirect(
            "linkedin_error",
            "missing_state",
        )

    try:
        user_id = _consume_state(
            db,
            state,
            "linkedin",
        )
    except HTTPException:
        return _frontend_redirect(
            "linkedin_error",
            "invalid_state",
        )

    if error:
        return _frontend_redirect(
            "linkedin_error",
            "authorization_denied",
            detail=error_description or error,
        )

    if not code:
        return _frontend_redirect(
            "linkedin_error",
            "missing_code",
        )

    user = (
        db.query(User)
        .filter_by(id=user_id, is_active=True)
        .first()
    )

    if user is None:
        return _frontend_redirect(
            "linkedin_error",
            "user_unavailable",
        )

    try:
        profile = _creator_profile(db, user)

        token_data = linkedin_exchange_code(code)
        access_token = token_data["access_token"]

        identity = linkedin_get_profile(access_token)

        member_id = str(identity.get("sub") or "")

        full_name = str(
            identity.get("name")
            or identity.get("given_name")
            or member_id
        )

        if not member_id:
            return _frontend_redirect(
                "linkedin_error",
                "member_id_missing",
            )

        account = _upsert_connected_account(
            db,
            profile,
            platform="LinkedIn",
            provider_account_id=member_id,
            handle=full_name[:120],
            followers=None,
            profile_url="https://www.linkedin.com/",
        )

        now = datetime.now(timezone.utc)

        save_oauth_credential(
            db,
            social_account_id=account.id,
            access_token=access_token,
            refresh_token=token_data.get("refresh_token"),
            provider_account_id=member_id,
            token_type=token_data.get("token_type", "Bearer"),
            scopes=(
                _provider_scopes(token_data.get("scope"))
                or linkedin_scopes()
            ),
            expires_at=now + timedelta(
                seconds=max(
                    60,
                    int(token_data.get("expires_in", 3600) or 3600),
                )
            ),
        )

        db.commit()

    except HTTPException:
        db.rollback()
        return _frontend_redirect(
            "linkedin_error",
            "account_already_connected",
        )

    except LinkedInProviderError as exc:
        db.rollback()
        logger.warning("LinkedIn callback provider error: %s", exc)
        return _frontend_redirect(
            "linkedin_error",
            "provider_error",
            detail=str(exc),
        )

    except Exception as exc:
        db.rollback()
        logger.error("LinkedIn callback failed: %s", exc, exc_info=True)
        return _frontend_redirect(
            "linkedin_error",
            "connection_failed",
            detail=str(exc) or "unexpected backend error",
        )

    return _frontend_redirect("linkedin_connected")


@router.post("/linkedin/sync/{social_account_id}")
def sync_linkedin(
    social_account_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    profile = _creator_profile(db, user)

    account = (
        db.query(SocialAccount)
        .filter_by(
            id=social_account_id,
            creator_profile_id=profile.id,
            platform="LinkedIn",
            is_connected=True,
        )
        .one_or_none()
    )

    if account is None:
        raise HTTPException(
            status_code=404,
            detail="Connected LinkedIn account not found for this creator.",
        )

    try:
        credential = load_oauth_credential(
            db,
            social_account_id=account.id,
        )

        if credential is None:
            raise HTTPException(
                status_code=409,
                detail="LinkedIn OAuth credentials are missing. Reconnect the account.",
            )

        access_token = credential.access_token

        expires_at = (
            _is_aware(credential.expires_at)
            if credential.expires_at
            else None
        )

        if (
            expires_at
            and expires_at <= datetime.now(timezone.utc) + timedelta(seconds=90)
        ):
            if not credential.refresh_token:
                raise HTTPException(
                    status_code=409,
                    detail="LinkedIn refresh token is unavailable for this app. Reconnect the account.",
                )

            refreshed = linkedin_refresh_token(
                credential.refresh_token
            )

            now = datetime.now(timezone.utc)

            save_oauth_credential(
                db,
                social_account_id=account.id,
                access_token=refreshed["access_token"],
                refresh_token=refreshed.get(
                    "refresh_token",
                    credential.refresh_token,
                ),
                provider_account_id=credential.provider_account_id,
                token_type=refreshed.get(
                    "token_type",
                    credential.token_type,
                ),
                scopes=(
                    _provider_scopes(refreshed.get("scope"))
                    or list(credential.scopes)
                ),
                expires_at=now + timedelta(
                    seconds=max(
                        60,
                        int(refreshed.get("expires_in", 3600) or 3600),
                    )
                ),
            )

            access_token = refreshed["access_token"]

        result = sync_linkedin_account(
            db,
            account,
            access_token,
            credential.provider_account_id,
        )

        db.commit()
        return result

    except HTTPException:
        db.rollback()
        raise

    except LinkedInProviderError as exc:
        db.rollback()
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc

    except TokenEncryptionConfigurationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="LinkedIn sync failed. Check server logs and try again.",
        ) from exc


@router.delete("/accounts/{social_account_id}")
def disconnect_account(
    social_account_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    profile = _creator_profile(db, user)

    account = (
        db.query(SocialAccount)
        .filter_by(
            id=social_account_id,
            creator_profile_id=profile.id,
        )
        .one_or_none()
    )

    if account is None:
        raise HTTPException(
            status_code=404,
            detail="Social account not found.",
        )

    credential = (
        db.query(OAuthCredential)
        .filter_by(social_account_id=account.id)
        .one_or_none()
    )

    if credential is not None:
        db.delete(credential)

    community_credential = (
        db.query(LinkedInCommunityCredential)
        .filter_by(social_account_id=account.id)
        .one_or_none()
    )
    if community_credential is not None:
        db.delete(community_credential)

    account.is_connected = False

    db.commit()

    return {
        "ok": True,
        "message": (
            "Account disconnected. Stored analytics history has been retained."
        ),
    }
