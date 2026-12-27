
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
BACKEND_ENV_FILE = BACKEND_DIR / ".env"


class Settings(BaseSettings):
    app_name: str = "CreatorIQ API"
    api_prefix: str = "/api"
    database_url: str = "sqlite:///./creatoriq.db"

    jwt_secret_key: str = "local-development-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    cors_origins: str = (
        "http://localhost:5173,"
        "http://127.0.0.1:5173,"
        "http://localhost:4173,"
        "http://127.0.0.1:4173"
    )
    seed_demo_data: bool = True
    demo_mode: bool | None = None

    # Notifications
    notification_webhook_url: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    notifications_from_email: str = (
        "CreatorIQ <notifications@creatoriq.local>"
    )
    notification_delivery_timeout_seconds: float = 5.0

    # Google / YouTube OAuth
    google_oauth_client_id: str = ""
    google_oauth_client_secret: str = ""
    google_oauth_redirect_uri: str = (
        "http://127.0.0.1:8001/api/integrations/youtube/callback"
    )
    google_oauth_authorize_url: str = (
        "https://accounts.google.com/o/oauth2/v2/auth"
    )
    google_oauth_token_url: str = (
        "https://oauth2.googleapis.com/token"
    )

    # YouTube APIs
    youtube_api_key: str = ""
    youtube_data_api_base_url: str = (
        "https://www.googleapis.com/youtube/v3"
    )
    youtube_analytics_api_base_url: str = (
        "https://youtubeanalytics.googleapis.com/v2/reports"
    )

    # OAuth security
    frontend_base_url: str = "http://localhost:5173"
    oauth_state_ttl_seconds: int = 600
    oauth_token_encryption_key: str = Field(
        default="",
        validation_alias=AliasChoices(
            "OAUTH_TOKEN_ENCRYPTION_KEY",
            "TOKEN_ENCRYPTION_KEY",
        ),
    )

    # Shared Meta app credentials for Facebook Pages and Instagram Graph API.
    meta_oauth_client_id: str = Field(
        default="",
        validation_alias=AliasChoices(
            "META_APP_ID",
            "FB_APP_ID",
            "META_OAUTH_CLIENT_ID",
        ),
    )
    meta_oauth_client_secret: str = Field(
        default="",
        validation_alias=AliasChoices(
            "META_APP_SECRET",
            "FB_APP_SECRET",
            "META_OAUTH_CLIENT_SECRET",
        ),
    )

    # Instagram Graph API uses Facebook Login for Business. Keep its
    # configuration separate from Facebook Pages' optional login config.
    instagram_api_config_id: str = Field(
        default="28840514288982833",
        validation_alias=AliasChoices("INSTAGRAM_API_CONFIG_ID"),
    )
    instagram_redirect_uri: str = Field(
        default=(
            "https://parsley-washhouse-tasting.ngrok-free.dev/"
            "api/integrations/instagram/callback"
        ),
        validation_alias=AliasChoices(
            "INSTAGRAM_OAUTH_REDIRECT_URI",
            "INSTAGRAM_REDIRECT_URI",
        ),
    )
    instagram_login_token_type: str = Field(
        default="system_user",
        validation_alias=AliasChoices("INSTAGRAM_LOGIN_TOKEN_TYPE"),
    )
    instagram_business_system_user_id: str = Field(
        default="",
        validation_alias=AliasChoices("INSTAGRAM_BUSINESS_SYSTEM_USER_ID"),
    )
    instagram_expected_username: str = Field(
        default="",
        validation_alias=AliasChoices("INSTAGRAM_EXPECTED_USERNAME"),
    )
    meta_graph_api_version: str = "v26.0"

    # Facebook
    facebook_oauth_config_id: str = ""
    facebook_oauth_redirect_uri: str = Field(
        default="http://localhost:8001/api/integrations/facebook/callback",
        validation_alias=AliasChoices(
            "FB_REDIRECT_URI",
            "FACEBOOK_OAUTH_REDIRECT_URI",
        ),
    )
    facebook_oauth_authorize_url: str = (
        "https://www.facebook.com"
    )
    facebook_graph_api_base_url: str = (
        "https://graph.facebook.com"
    )

    # X API
    x_client_id: str = ""
    x_client_secret: str = ""
    x_redirect_uri: str = (
        "http://127.0.0.1:8001/api/integrations/x/callback"
    )
    x_oauth_authorize_url: str = (
        "https://x.com/i/oauth2/authorize"
    )
    x_oauth_token_url: str = (
        "https://api.x.com/2/oauth2/token"
    )
    x_api_base_url: str = "https://api.x.com/2"

    # ==========================================================
    # LinkedIn App 1: creator iq
    # Existing login and posting integration.
    # DO NOT replace these credentials with Community credentials.
    # ==========================================================

    linkedin_client_id: str = ""
    linkedin_client_secret: str = ""

    linkedin_redirect_uri: str = (
        "http://127.0.0.1:8001/api/integrations/linkedin/callback"
    )

    linkedin_oauth_authorize_url: str = (
        "https://www.linkedin.com/oauth/v2/authorization"
    )
    linkedin_oauth_token_url: str = (
        "https://www.linkedin.com/oauth/v2/accessToken"
    )

    linkedin_api_base_url: str = "https://api.linkedin.com"
    linkedin_api_version: str = "202610"

    linkedin_oauth_scopes: str = (
        "openid profile email w_member_social"
    )

    # ==========================================================
    # LinkedIn App 2: creator iq community
    # Community Management API and Creator Analytics.
    # Uses independent credentials from App 1.
    # ==========================================================

    linkedin_community_client_id: str = ""
    linkedin_community_client_secret: str = ""

    # Must exactly match the URL in LinkedIn Developer Portal.
    # The community flow uses a separate callback route from the standard LinkedIn flow.
    linkedin_community_redirect_uri: str = (
        "http://localhost:8001/api/integrations/linkedin/community/callback"
    )

    linkedin_community_oauth_authorize_url: str = (
        "https://www.linkedin.com/oauth/v2/authorization"
    )
    linkedin_community_oauth_token_url: str = (
        "https://www.linkedin.com/oauth/v2/accessToken"
    )

    linkedin_community_api_base_url: str = (
        "https://api.linkedin.com"
    )

    linkedin_community_api_version: str = "202610"

    # Personal profile and creator analytics permissions,
    # plus organization analytics/admin permissions.
    # The value can be overridden through .env.
    linkedin_community_oauth_scopes: str = (
        "r_basicprofile "
        "r_1st_connections_size "
        "r_member_postAnalytics "
        "r_member_profileAnalytics "
        "r_member_social "
        "r_organization_social "
        "rw_organization_admin"
    )

    # HTTP
    http_timeout_seconds: float = 20.0

    # Pydantic Settings
    model_config = SettingsConfigDict(
        env_file=(BACKEND_ENV_FILE, ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]

settings = Settings()
