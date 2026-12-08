from datetime import date, datetime
from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
)


# Public users can register only with these roles.
# Administrator accounts must be created securely.
PublicRole = Literal["creator", "agency", "marketing_team", "administrator"]

UserRole = Literal[
    "creator",
    "agency",
    "marketing_team",
    "administrator",
]


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: PublicRole = "creator"

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = " ".join(value.split())

        if len(value) < 2:
            raise ValueError("Please enter your full name.")

        return value


class UserPublic(BaseModel):
    id: int
    full_name: str
    email: EmailStr
    role: str
    is_active: bool
    bio: str | None = None
    social_links: str | None = None
    theme_preference: str = "system"
    email_notifications: bool = True
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ProfileUpdate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    bio: str | None = Field(default=None, max_length=1000)
    social_links: str | None = Field(default=None, max_length=2000)

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = " ".join(value.split())

        if len(value) < 2:
            raise ValueError("Please enter your full name.")

        return value


class AccountSettingsUpdate(BaseModel):
    theme_preference: Literal["system", "light", "dark"] = "system"
    email_notifications: bool = True


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserPublic


# Admin response schemas

class AdminUserUpdate(BaseModel):
    is_active: bool


class AdminUserPublic(UserPublic):
    """User information returned by administrator APIs."""

    pass


class AdminUserList(BaseModel):
    users: list[AdminUserPublic]
    total: int


# ---------------------------------------------------------------------------
# YouTube integration (Milestone 2)
# ---------------------------------------------------------------------------


class YouTubeConnectRequest(BaseModel):
    """Connect by name, @handle, URL or channel ID (``query``), or confirm a
    candidate previously returned by this endpoint (``channel_id``)."""

    query: str | None = Field(default=None, max_length=300)
    channel_id: str | None = Field(default=None, max_length=64, pattern=r"^UC[0-9A-Za-z_-]{22}$")

    @field_validator("query")
    @classmethod
    def strip_query(cls, value: str | None) -> str | None:
        return value.strip() if value else value


class YouTubeChannelPublic(BaseModel):
    channel_id: str
    title: str
    custom_url: str | None = None
    description: str | None = None
    thumbnail_url: str | None = None
    # None => unavailable (see subscribers_hidden), never 0.
    subscriber_count: int | None = None
    subscribers_hidden: bool = False
    view_count: int | None = None
    video_count: int | None = None
    country: str | None = None
    default_language: str | None = None
    topic_categories: Any = None


class YouTubeConnectionPublic(YouTubeChannelPublic):
    connected_at: datetime
    last_refreshed_at: datetime | None = None
    last_refresh_error: str | None = None

    model_config = ConfigDict(from_attributes=True)


class YouTubeConnectResponse(BaseModel):
    status: Literal["connected", "choose"]
    channel: YouTubeConnectionPublic | None = None
    candidates: list[YouTubeChannelPublic] = []


class YouTubeChannelResponse(BaseModel):
    connected: bool
    channel: YouTubeConnectionPublic | None = None


class YouTubeVideoPublic(BaseModel):
    video_id: str
    title: str
    thumbnail_url: str | None = None
    published_at: datetime | None = None
    view_count: int | None = None
    like_count: int | None = None
    comment_count: int | None = None
    # (likes + comments) / views * 100; None when it cannot be computed.
    engagement_rate: float | None = None


class YouTubeVideosResponse(BaseModel):
    items: list[YouTubeVideoPublic]
    total: int
    page: int
    page_size: int
    scope: str


class YouTubeSnapshotPublic(BaseModel):
    date: str
    subscriber_count: int | None = None
    view_count: int | None = None
    video_count: int | None = None
    # Authorized YouTube Analytics data (exact counts from channel owner).
    # None when not available (no OAuth or data not yet collected).
    subscribers_gained: int | None = None
    subscribers_lost: int | None = None


class YouTubeAnalyticsResponse(BaseModel):
    connected: bool
    channel: YouTubeConnectionPublic | None = None
    # Totals computed ONLY from the retrieved videos (not all-time channel totals).
    video_totals: dict | None = None
    engagement: dict | None = None
    snapshots: list[YouTubeSnapshotPublic] = []
    growth: dict | None = None
    demographics: dict | None = None


class YouTubeOAuthUrlResponse(BaseModel):
    url: str
    message: str | None = None


class YouTubeOAuthStatusResponse(BaseModel):
    configured: bool
    authorized: bool
    authorized_at: datetime | None = None
    scope: str | None = None
    channel_id: str | None = None
    channel_title: str | None = None


class YouTubeOAuthTokenPayload(BaseModel):
    access_token: str
    refresh_token: str | None = None
    expires_in: int | None = 3600


# ---------------------------------------------------------------------------
# YouTube Snapshot Job (scheduled collection)
# ---------------------------------------------------------------------------


class YouTubeSnapshotRunResponse(BaseModel):
    updated: int
    failed: int
    analytics_updated: int
    analytics_failed: int
    message: str


class YouTubeSnapshotStatusResponse(BaseModel):
    scheduler_running: bool
    cron_enabled: bool
    cron_hour: int
    cron_minute: int
    last_run_summary: dict | None = None


# ---------------------------------------------------------------------------
# Instagram Public Creator Analytics schemas
# ---------------------------------------------------------------------------


class InstagramProfilePublic(BaseModel):
    username: str
    full_name: str | None = None
    biography: str | None = None
    profile_pic_url: str | None = None
    external_url: str | None = None
    is_verified: bool = False
    is_private: bool = False
    followers_count: int | None = None
    following_count: int | None = None
    media_count: int | None = None
    public_url: str | None = None
    last_fetched_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class InstagramMediaPublic(BaseModel):
    media_id: str
    shortcode: str | None = None
    caption: str | None = None
    media_type: str = "IMAGE"
    thumbnail_url: str | None = None
    permalink: str | None = None
    published_at: datetime | None = None
    like_count: int | None = None
    comment_count: int | None = None
    view_count: int | None = None
    engagement_rate: float | None = None

    model_config = ConfigDict(from_attributes=True)


class InstagramSnapshotPublic(BaseModel):
    date: str
    followers_count: int | None = None
    following_count: int | None = None
    media_count: int | None = None
    avg_likes: float | None = None
    avg_comments: float | None = None
    avg_engagement_rate: float | None = None

    model_config = ConfigDict(from_attributes=True)


class InstagramSearchResponse(BaseModel):
    configured: bool
    found: bool
    profile: InstagramProfilePublic | None = None
    message: str | None = None


class InstagramAnalyticsResponse(BaseModel):
    configured: bool
    profile: InstagramProfilePublic
    performance: dict[str, Any]
    top_performing_posts: list[InstagramMediaPublic] = []
    recent_media: list[InstagramMediaPublic] = []
    growth: dict[str, Any]
    snapshots: list[InstagramSnapshotPublic] = []


class InstagramHistoryResponse(BaseModel):
    username: str
    growth: dict[str, Any]
    snapshots: list[InstagramSnapshotPublic] = []


# ---------------------------------------------------------------------------
# Collaboration tracker
# ---------------------------------------------------------------------------

CollabStatus = Literal["pitched", "negotiating", "active", "completed", "declined"]


class CollaborationCreate(BaseModel):
    brand_name: str = Field(min_length=1, max_length=120)
    contact_email: EmailStr | None = None
    status: CollabStatus = "pitched"
    budget: int | None = Field(default=None, ge=0, le=10_000_000_000)
    currency: str = Field(default="USD", pattern=r"^[A-Z]{3}$")
    due_date: date | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("brand_name")
    @classmethod
    def clean_brand(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("Enter the brand or partner name.")
        return value


class CollaborationUpdate(BaseModel):
    brand_name: str | None = Field(default=None, min_length=1, max_length=120)
    contact_email: EmailStr | None = None
    status: CollabStatus | None = None
    budget: int | None = Field(default=None, ge=0, le=10_000_000_000)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    due_date: date | None = None
    notes: str | None = Field(default=None, max_length=2000)


class CollaborationPublic(BaseModel):
    id: int
    brand_name: str
    contact_email: str | None = None
    status: str
    budget: int | None = None
    currency: str
    due_date: date | None = None
    notes: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Agency Workspace Schemas
# ---------------------------------------------------------------------------

ClientStatus = Literal["Active", "Inactive", "Lead", "Onboarding"]
CampaignStatus = Literal["Draft", "Active", "Completed", "Paused"]
AgencyCreatorStatus = Literal["Active", "Pending", "Invited", "Inactive"]


class ClientCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=50)
    company: str | None = Field(default=None, max_length=150)
    status: ClientStatus = "Active"
    website: str | None = Field(default=None, max_length=255)
    social_accounts: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("Client name cannot be empty.")
        return value


class ClientUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=50)
    company: str | None = Field(default=None, max_length=150)
    status: ClientStatus | None = None
    website: str | None = Field(default=None, max_length=255)
    social_accounts: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=2000)


class ClientPublic(BaseModel):
    id: int
    agency_id: int
    name: str
    email: str
    phone: str | None = None
    company: str | None = None
    status: str
    website: str | None = None
    social_accounts: str | None = None
    notes: str | None = None
    created_at: datetime
    updated_at: datetime
    creator_count: int = 0
    campaign_count: int = 0

    model_config = ConfigDict(from_attributes=True)


class ClientDetail(ClientPublic):
    connected_creators: list[dict] = []
    campaigns: list[dict] = []
    total_budget: int = 0
    total_views: int = 0


class ConnectCreatorRequest(BaseModel):
    creator_id: int


class AgencyCreatorCreateRequest(BaseModel):
    creator_name: str = Field(min_length=1, max_length=150)
    creator_email: EmailStr
    platform: str = Field(default="YouTube", max_length=50)
    status: AgencyCreatorStatus = "Active"
    notes: str | None = Field(default=None, max_length=2000)


class AgencyCreatorPublic(BaseModel):
    id: int
    agency_id: int
    creator_id: int | None = None
    creator_name: str
    creator_email: str
    platform: str
    status: str
    notes: str | None = None
    created_at: datetime
    has_connected_account: bool = False
    channel_title: str | None = None
    channel_id: str | None = None
    subscriber_count: int | None = None
    video_count: int | None = None
    view_count: int | None = None
    thumbnail_url: str | None = None

    model_config = ConfigDict(from_attributes=True)


class AgencyCreatorDetail(AgencyCreatorPublic):
    recent_videos: list[dict] = []
    average_engagement_rate: float | None = None
    campaigns: list[dict] = []


class CampaignCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    client_id: int | None = None
    description: str | None = Field(default=None, max_length=2000)
    status: CampaignStatus = "Active"
    budget: int | None = Field(default=None, ge=0)
    currency: str = Field(default="USD", max_length=10)
    start_date: date | None = None
    end_date: date | None = None
    target_views: int | None = Field(default=None, ge=0)
    target_engagement_rate: float | None = Field(default=None, ge=0)
    target_conversions: int | None = Field(default=None, ge=0)
    creator_ids: list[int] = []


class CampaignUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    client_id: int | None = None
    description: str | None = Field(default=None, max_length=2000)
    status: CampaignStatus | None = None
    budget: int | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, max_length=10)
    start_date: date | None = None
    end_date: date | None = None
    target_views: int | None = Field(default=None, ge=0)
    target_engagement_rate: float | None = Field(default=None, ge=0)
    target_conversions: int | None = Field(default=None, ge=0)
    creator_ids: list[int] | None = None


class CampaignPublic(BaseModel):
    id: int
    agency_id: int
    client_id: int | None = None
    client_name: str | None = None
    name: str
    description: str | None = None
    status: str
    budget: int | None = None
    currency: str
    start_date: date | None = None
    end_date: date | None = None
    target_views: int | None = None
    target_engagement_rate: float | None = None
    target_conversions: int | None = None
    created_at: datetime
    updated_at: datetime
    creator_count: int = 0
    assigned_creators: list[dict] = []
    actual_views: int = 0
    actual_engagement_rate: float = 0.0
    progress_percent: float = 0.0

    model_config = ConfigDict(from_attributes=True)


class CampaignDetail(CampaignPublic):
    client: ClientPublic | None = None


class AgencyNotificationPublic(BaseModel):
    id: int
    title: str
    message: str
    type: str
    is_read: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AgencyOverviewResponse(BaseModel):
    total_clients: int
    active_creators: int
    total_campaigns: int
    active_campaigns: int
    total_content_published: int
    total_campaign_views: int
    average_engagement_rate: float
    total_audience_reach: int | None = None
    recent_campaigns: list[CampaignPublic] = []
    recent_notifications: list[AgencyNotificationPublic] = []


class AgencyAnalyticsResponse(BaseModel):
    total_views: int
    total_engagement: int
    average_engagement_rate: float
    total_reach: int | None = None
    creator_comparison: list[dict] = []
    campaign_comparison: list[dict] = []
    top_creators: list[dict] = []
    top_content: list[dict] = []
    audience_growth: list[dict] = []
    trends_7d: list[dict] = []
    trends_30d: list[dict] = []
    trends_90d: list[dict] = []
    has_historical_data: bool = False


class ReportSummaryResponse(BaseModel):
    report_type: str
    start_date: str | None = None
    end_date: str | None = None
    total_views: int = 0
    total_likes: int = 0
    total_comments: int = 0
    total_engagement: int = 0
    average_engagement_rate: float = 0.0
    total_reach: int | None = None
    rows: list[dict] = []


class AgencySettingsResponse(BaseModel):
    user_id: int
    full_name: str
    email: str
    agency_name: str
    website: str | None = None
    description: str | None = None
    contact_number: str | None = None
    email_notifications: bool = True
    theme_preference: str = "system"


class AgencySettingsUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    agency_name: str | None = Field(default=None, min_length=2, max_length=150)
    website: str | None = None
    description: str | None = None
    contact_number: str | None = None
    email_notifications: bool | None = None
    theme_preference: Literal["system", "light", "dark"] | None = None


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)
    confirm_password: str


# ---------------------------------------------------------------------------
# Marketing Team Workspace Schemas
# ---------------------------------------------------------------------------

MarketingCampaignStatus = Literal["Draft", "Active", "Paused", "Completed"]
MarketingStrategyStatus = Literal["In Planning", "In Execution", "Under Review", "Completed", "Archived"]
MarketingCollabStatus = Literal["Requested", "Negotiating", "Approved", "In Progress", "Completed", "Rejected"]
ContentApprovalStatus = Literal["Pending", "Submitted", "Approved", "Rejected"]


class MarketingCampaignCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    brand_name: str | None = Field(default=None, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    objectives: str | None = Field(default=None, max_length=255)
    target_audience: str | None = Field(default=None, max_length=255)
    platform: str | None = Field(default=None, max_length=50)
    target_reach: int | None = Field(default=None, ge=0)
    status: MarketingCampaignStatus = "Active"
    budget: int | None = Field(default=None, ge=0)
    spent: int | None = Field(default=0, ge=0)
    currency: str = Field(default="USD", max_length=10)
    start_date: date | None = None
    end_date: date | None = None
    target_views: int | None = Field(default=None, ge=0)
    target_engagement_rate: float | None = Field(default=None, ge=0)
    creator_ids: list[int] = []

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("Campaign name cannot be empty.")
        return value


class MarketingCampaignUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    brand_name: str | None = Field(default=None, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    objectives: str | None = Field(default=None, max_length=255)
    target_audience: str | None = Field(default=None, max_length=255)
    platform: str | None = Field(default=None, max_length=50)
    target_reach: int | None = Field(default=None, ge=0)
    status: MarketingCampaignStatus | None = None
    budget: int | None = Field(default=None, ge=0)
    spent: int | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, max_length=10)
    start_date: date | None = None
    end_date: date | None = None
    target_views: int | None = Field(default=None, ge=0)
    target_engagement_rate: float | None = Field(default=None, ge=0)
    creator_ids: list[int] | None = None


class MarketingCampaignPublic(BaseModel):
    id: int
    user_id: int
    name: str
    brand_name: str | None = None
    description: str | None = None
    objectives: str | None = None
    target_audience: str | None = None
    platform: str | None = None
    target_reach: int | None = None
    status: str
    budget: int | None = None
    spent: int | None = None
    currency: str
    start_date: date | None = None
    end_date: date | None = None
    target_views: int | None = None
    target_engagement_rate: float | None = None
    created_at: datetime
    updated_at: datetime
    creator_count: int = 0
    actual_views: int = 0
    actual_engagement_rate: float = 0.0
    progress_percent: float = 0.0
    days_remaining: int | None = None
    is_ended: bool = False
    assigned_creators: list[dict] = []

    model_config = ConfigDict(from_attributes=True)


class MarketingOverviewResponse(BaseModel):
    total_campaigns: int
    active_campaigns: int
    total_creators: int
    total_content_published: int
    total_campaign_views: int
    total_engagement: int
    average_engagement_rate: float
    total_budget: int | None = None
    total_spent: int | None = None
    recent_campaigns: list[MarketingCampaignPublic] = []
    recent_notifications: list[dict] = []
    performance_trends: list[dict] = []
    platform_distribution: list[dict] = []


class MarketingCreatorPublic(BaseModel):
    id: int
    name: str
    email: str
    platform: str
    has_connected_account: bool = False
    channel_title: str | None = None
    channel_id: str | None = None
    subscriber_count: int | None = None
    video_count: int | None = None
    view_count: int | None = None
    thumbnail_url: str | None = None
    is_shortlisted: bool = False
    shortlist_notes: str | None = None
    shortlist_category: str | None = None

    model_config = ConfigDict(from_attributes=True)


class MarketingCreatorDetail(MarketingCreatorPublic):
    recent_videos: list[dict] = []
    average_engagement_rate: float | None = None
    campaigns: list[dict] = []


class MarketingShortlistRequest(BaseModel):
    creator_id: int
    category: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=1000)


class MarketingContentItem(BaseModel):
    video_id: str
    title: str
    thumbnail_url: str | None = None
    platform: str = "YouTube"
    creator_id: int
    creator_name: str
    published_at: str | None = None
    views: int
    likes: int
    comments: int
    shares: int | None = None
    engagement_rate: float
    video_url: str | None = None
    channel_name: str | None = None


class MarketingContentResponse(BaseModel):
    total_content: int
    total_views: int
    total_likes: int
    total_comments: int
    average_engagement_rate: float
    items: list[MarketingContentItem]


class MarketingAudienceResponse(BaseModel):
    total_audience: int | None = None
    creator_comparison: list[dict] = []
    platform_distribution: list[dict] = []
    audience_growth: list[dict] = []
    trends_7d: list[dict] = []
    trends_30d: list[dict] = []
    trends_90d: list[dict] = []
    has_historical_data: bool = False


class MarketingStrategyCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    objective: str = Field(min_length=1, max_length=255)
    target_audience: str | None = Field(default=None, max_length=255)
    platforms: str | None = Field(default=None, max_length=255)
    content_strategy: str | None = Field(default=None, max_length=2000)
    planned_budget: int | None = Field(default=None, ge=0)
    currency: str = Field(default="USD", max_length=10)
    start_date: date | None = None
    end_date: date | None = None
    assigned_team_member: str | None = Field(default=None, max_length=150)
    status: MarketingStrategyStatus = "In Planning"


class MarketingStrategyUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    objective: str | None = Field(default=None, max_length=255)
    target_audience: str | None = Field(default=None, max_length=255)
    platforms: str | None = Field(default=None, max_length=255)
    content_strategy: str | None = Field(default=None, max_length=2000)
    planned_budget: int | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, max_length=10)
    start_date: date | None = None
    end_date: date | None = None
    assigned_team_member: str | None = Field(default=None, max_length=150)
    status: MarketingStrategyStatus | None = None


class MarketingStrategyPublic(BaseModel):
    id: int
    user_id: int
    title: str
    objective: str
    target_audience: str | None = None
    platforms: str | None = None
    content_strategy: str | None = None
    planned_budget: int | None = None
    currency: str
    start_date: date | None = None
    end_date: date | None = None
    assigned_team_member: str | None = None
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MarketingCollaborationCreateRequest(BaseModel):
    creator_id: int
    campaign_id: int | None = None
    brand_name: str = Field(min_length=1, max_length=150)
    deliverables: str | None = Field(default=None, max_length=1000)
    deadline: date | None = None
    status: MarketingCollabStatus = "Requested"


class MarketingCollaborationUpdateRequest(BaseModel):
    campaign_id: int | None = None
    brand_name: str | None = Field(default=None, max_length=150)
    deliverables: str | None = Field(default=None, max_length=1000)
    deadline: date | None = None
    status: MarketingCollabStatus | None = None
    content_url: str | None = None
    content_status: ContentApprovalStatus | None = None
    feedback: str | None = None


class MarketingContentSubmissionRequest(BaseModel):
    content_url: str = Field(min_length=1, max_length=1000)


class MarketingContentApprovalRequest(BaseModel):
    decision: Literal["Approved", "Rejected"]
    feedback: str | None = Field(default=None, max_length=1000)


class MarketingCollaborationPublic(BaseModel):
    id: int
    user_id: int
    creator_id: int
    creator_name: str
    creator_email: str
    campaign_id: int | None = None
    campaign_name: str | None = None
    brand_name: str
    deliverables: str | None = None
    status: str
    deadline: date | None = None
    content_url: str | None = None
    content_status: str
    feedback: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MarketingReportResponse(BaseModel):
    report_type: str
    start_date: str | None = None
    end_date: str | None = None
    total_views: int = 0
    total_likes: int = 0
    total_comments: int = 0
    total_engagement: int = 0
    average_engagement_rate: float = 0.0
    total_reach: int | None = None
    rows: list[dict] = []


class MarketingNotificationPublic(BaseModel):
    id: int
    title: str
    message: str
    type: str
    is_read: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MarketingSettingsResponse(BaseModel):
    user_id: int
    full_name: str
    email: str
    team_name: str
    company: str | None = None
    department: str | None = None
    contact_number: str | None = None
    email_notifications: bool = True
    theme_preference: str = "system"


class MarketingSettingsUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    team_name: str | None = Field(default=None, min_length=2, max_length=150)
    company: str | None = None
    department: str | None = None
    contact_number: str | None = None
    email_notifications: bool | None = None
    theme_preference: Literal["system", "light", "dark"] | None = None


# ---------------------------------------------------------------------------
# Marketing Content Plan Schemas (Content Calendar)
# ---------------------------------------------------------------------------

ContentPlanStatus = Literal["Planned", "Pending Approval", "Approved", "Published"]


class MarketingContentPlanCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    platform: str = Field(default="YouTube", max_length=50)
    status: ContentPlanStatus = "Planned"
    publish_date: date | None = None
    publish_time: str | None = Field(default=None, max_length=10)
    content_url: str | None = Field(default=None, max_length=1000)
    campaign_id: int | None = None
    creator_id: int | None = None


class MarketingContentPlanUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    platform: str | None = Field(default=None, max_length=50)
    status: ContentPlanStatus | None = None
    publish_date: date | None = None
    publish_time: str | None = Field(default=None, max_length=10)
    content_url: str | None = Field(default=None, max_length=1000)
    campaign_id: int | None = None
    creator_id: int | None = None


class MarketingContentPlanPublic(BaseModel):
    id: int
    user_id: int
    title: str
    description: str | None = None
    platform: str
    status: str
    publish_date: date | None = None
    publish_time: str | None = None
    content_url: str | None = None
    campaign_id: int | None = None
    creator_id: int | None = None
    creator_name: str | None = None
    campaign_name: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Marketing Audience Segment Schemas
# ---------------------------------------------------------------------------


class MarketingAudienceSegmentCreateRequest(BaseModel):
    segment_name: str = Field(min_length=1, max_length=150)
    platform: str = Field(default="YouTube", max_length=50)
    audience_size: int | None = Field(default=None, ge=0)
    age_group: str | None = Field(default=None, max_length=50)
    gender: str | None = Field(default=None, max_length=20)
    location: str | None = Field(default=None, max_length=100)
    interests: str | None = Field(default=None, max_length=1000)


class MarketingAudienceSegmentUpdateRequest(BaseModel):
    segment_name: str | None = Field(default=None, min_length=1, max_length=150)
    platform: str | None = Field(default=None, max_length=50)
    audience_size: int | None = Field(default=None, ge=0)
    age_group: str | None = Field(default=None, max_length=50)
    gender: str | None = Field(default=None, max_length=20)
    location: str | None = Field(default=None, max_length=100)
    interests: str | None = Field(default=None, max_length=1000)


class MarketingAudienceSegmentPublic(BaseModel):
    id: int
    user_id: int
    segment_name: str
    platform: str
    audience_size: int | None = None
    age_group: str | None = None
    gender: str | None = None
    location: str | None = None
    interests: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Marketing Lead and Conversion Schemas
# ---------------------------------------------------------------------------

LeadStatus = Literal["new", "contacted", "qualified", "converted", "lost"]


class MarketingLeadCreateRequest(BaseModel):
    campaign_id: int | None = None
    lead_name: str | None = Field(default=None, max_length=150)
    lead_email: str | None = Field(default=None, max_length=255)
    source: str = Field(default="organic", max_length=100)
    status: LeadStatus = "new"
    conversion_value: int | None = Field(default=None, ge=0)
    currency: str = Field(default="USD", max_length=10)
    converted_at: date | None = None


class MarketingLeadUpdateRequest(BaseModel):
    campaign_id: int | None = None
    lead_name: str | None = Field(default=None, max_length=150)
    lead_email: str | None = Field(default=None, max_length=255)
    source: str | None = Field(default=None, max_length=100)
    status: LeadStatus | None = None
    conversion_value: int | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, max_length=10)
    converted_at: date | None = None


class MarketingLeadPublic(BaseModel):
    id: int
    user_id: int
    campaign_id: int | None = None
    campaign_name: str | None = None
    lead_name: str | None = None
    lead_email: str | None = None
    source: str
    status: str
    conversion_value: int | None = None
    currency: str
    converted_at: date | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Enhanced Marketing Overview with Leads/Conversions/ROI
# ---------------------------------------------------------------------------


class MarketingOverviewResponse(BaseModel):
    total_campaigns: int
    active_campaigns: int
    total_creators: int
    total_content_published: int
    total_campaign_views: int
    total_engagement: int
    average_engagement_rate: float
    total_budget: int | None = None
    total_spent: int | None = None
    leads_generated: int = 0
    conversions: int = 0
    conversion_rate: float = 0.0
    cost_per_lead: float | None = None
    marketing_roi: float | None = None
    recent_campaigns: list[MarketingCampaignPublic] = []
    recent_notifications: list[dict] = []
    performance_trends: list[dict] = []
    platform_distribution: list[dict] = []


# ---------------------------------------------------------------------------
# Expanded admin schemas
# ---------------------------------------------------------------------------


class AdminDashboardStats(BaseModel):
    admin_name: str
    total_users: int
    active_users: int
    inactive_users: int
    creators: int
    agencies: int
    marketing_teams: int
    administrators: int
    social_accounts_connected: int
    total_posts: int
    platform_integrations: int


class AdminUserListItem(BaseModel):
    id: int
    full_name: str
    email: str
    role: str
    is_active: bool
    created_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class PaginatedUsers(BaseModel):
    users: list[AdminUserListItem]
    total: int
    page: int
    page_size: int
    pages: int


class AdminUserDetail(BaseModel):
    id: int
    full_name: str
    email: str
    role: str
    is_active: bool
    bio: str | None = None
    social_links: str | None = None
    theme_preference: str
    email_notifications: bool
    created_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class AdminUserUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    role: str | None = Field(default=None)
    is_active: bool | None = Field(default=None)

    @field_validator("role")
    @classmethod
    def validate_role(cls, value: str | None) -> str | None:
        if value is not None and value not in {
            "creator",
            "agency",
            "marketing_team",
            "administrator",
        }:
            raise ValueError("Invalid role.")
        return value


class AdminUserStatusUpdate(BaseModel):
    is_active: bool


class AnalyticsTimeRange(BaseModel):
    period: str  # 7d, 30d, 3m, 12m


class RegistrationGrowthPoint(BaseModel):
    date: str
    count: int


class RoleDistributionItem(BaseModel):
    role: str
    count: int


class PlatformStatItem(BaseModel):
    platform: str
    connected_accounts: int


class ContentStatItem(BaseModel):
    label: str
    value: int


class AdminAnalytics(BaseModel):
    registration_growth: list[RegistrationGrowthPoint]
    role_distribution: list[RoleDistributionItem]
    active_vs_inactive: dict[str, int]
    platform_connections: list[PlatformStatItem]
    content_publishing: list[ContentStatItem]


class ActivityLogItem(BaseModel):
    id: int
    actor_name: str | None = None
    action: str
    target_type: str | None = None
    target_name: str | None = None
    details: str | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PaginatedActivityLogs(BaseModel):
    logs: list[ActivityLogItem]
    total: int
    page: int
    page_size: int
    pages: int


class AdminNotificationItem(BaseModel):
    id: int
    title: str
    message: str
    type: str
    is_read: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PaginatedNotifications(BaseModel):
    notifications: list[AdminNotificationItem]
    total: int
    unread_count: int


class SystemHealthItem(BaseModel):
    service: str
    status: str  # healthy, degraded, unhealthy
    detail: str | None = None


class SystemHealthResponse(BaseModel):
    overall: str
    services: list[SystemHealthItem]
    total_users: int
    connected_social_accounts: int
    recent_activities: int
