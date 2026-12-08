from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/creatoriq"
    jwt_secret_key: str = "CHANGE-ME-BEFORE-RUNNING"
    access_token_expire_minutes: int = 30
    frontend_origins: str = "http://localhost:5173,http://localhost:5174,http://localhost:5175"

    # YouTube Data API v3 (server-side only; never sent to the browser).
    youtube_api_key: str = ""
    youtube_api_base_url: str = "https://www.googleapis.com/youtube/v3"
    youtube_timeout_seconds: float = 15.0
    # Number of most recent uploads retrieved per channel (1-200).
    youtube_max_videos: int = 50

    # Daily snapshot job scheduling (cloud backend runs once every 24 hours).
    youtube_snapshot_cron_enabled: bool = True
    youtube_snapshot_cron_hour: int = 2   # UTC hour to run the daily snapshot job
    youtube_snapshot_cron_minute: int = 0

    # Google OAuth 2.0 & YouTube Analytics API (server-side only)
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/social/youtube/oauth/callback"
    youtube_analytics_api_base_url: str = "https://youtubeanalytics.googleapis.com/v2"

    # Meta App credentials (separate authorized-account feature)
    instagram_app_id: str = ""
    instagram_app_secret: str = ""
    instagram_redirect_uri: str = "http://localhost:8000/api/social/instagram/oauth/callback"

    # Instagram Public Creator Analytics Integration (server-side only)
    instagram_provider_api_key: str = ""
    instagram_provider_base_url: str = "https://api.scrapecreators.com"
    instagram_timeout_seconds: float = 15.0
    instagram_max_media: int = 24

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.frontend_origins.split(",") if origin.strip()]


settings = Settings()
