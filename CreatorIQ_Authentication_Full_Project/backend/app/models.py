
from datetime import date, datetime, timezone

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utc_now():
    return datetime.now(timezone.utc)


# Supported application roles
CREATOR_ROLE = "creator"
AGENCY_ROLE = "agency"
MARKETING_TEAM_ROLE = "marketing_team"
ADMIN_ROLE = "administrator"

SUPPORTED_ROLES = {
    CREATOR_ROLE,
    AGENCY_ROLE,
    MARKETING_TEAM_ROLE,
    ADMIN_ROLE,
}


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    full_name: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
    )

    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        index=True,
        nullable=False,
    )

    password_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    role: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default=CREATOR_ROLE,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )

    bio: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    social_links: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    theme_preference: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="system",
    )

    email_notifications: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )


# ---------------------------------------------------------------------------
# YouTube integration (Milestone 2)
# ---------------------------------------------------------------------------


class YouTubeConnection(Base):
    """A creator's connected public YouTube channel (one per user)."""

    __tablename__ = "youtube_connections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    # One connection per user; one user per channel.
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    channel_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)

    title: Mapped[str] = mapped_column(String(255), nullable=False)
    custom_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    thumbnail_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    uploads_playlist_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # NULL means "not available" (never store 0 for a hidden/missing metric).
    subscriber_count: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    subscribers_hidden: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    view_count: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    video_count: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    connected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    last_refreshed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_refresh_error: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # OAuth 2.0 channel-owner tokens for YouTube Analytics API (private metrics)
    oauth_access_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    oauth_refresh_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    oauth_token_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    oauth_scope: Mapped[str | None] = mapped_column(Text, nullable=True)
    oauth_authorized_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Public channel demographic & audience indicators
    country: Mapped[str | None] = mapped_column(String(10), nullable=True)
    default_language: Mapped[str | None] = mapped_column(String(20), nullable=True)
    topic_categories: Mapped[str | None] = mapped_column(Text, nullable=True)

    videos: Mapped[list["YouTubeVideo"]] = relationship(
        back_populates="connection", cascade="all, delete-orphan"
    )
    snapshots: Mapped[list["YouTubeSnapshot"]] = relationship(
        back_populates="connection", cascade="all, delete-orphan"
    )


class YouTubeVideo(Base):
    """A recently published video retrieved from the connected channel."""

    __tablename__ = "youtube_videos"
    __table_args__ = (
        UniqueConstraint("connection_id", "video_id", name="uq_youtube_video_per_connection"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    connection_id: Mapped[int] = mapped_column(
        ForeignKey("youtube_connections.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    video_id: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    thumbnail_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # NULL = unavailable (e.g. likes hidden, comments disabled).
    view_count: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    like_count: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    comment_count: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    # Video category, languages, topics and tags for audience interest analysis
    category_id: Mapped[str | None] = mapped_column(String(10), nullable=True)
    default_audio_language: Mapped[str | None] = mapped_column(String(20), nullable=True)
    tags: Mapped[str | None] = mapped_column(Text, nullable=True)
    topic_categories: Mapped[str | None] = mapped_column(Text, nullable=True)

    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    connection: Mapped[YouTubeConnection] = relationship(back_populates="videos")


class YouTubeSnapshot(Base):
    """One dated channel-statistics snapshot (at most one per channel per UTC day)."""

    __tablename__ = "youtube_snapshots"
    __table_args__ = (
        UniqueConstraint("connection_id", "snapshot_date", name="uq_youtube_snapshot_per_day"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    connection_id: Mapped[int] = mapped_column(
        ForeignKey("youtube_connections.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    snapshot_date: Mapped[date] = mapped_column(Date, nullable=False)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    subscriber_count: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    view_count: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    video_count: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # Authorized YouTube Analytics data (exact counts from channel owner, not
    # rounded public Data API numbers). Only populated when OAuth is authorized.
    subscribers_gained: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    subscribers_lost: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    connection: Mapped[YouTubeConnection] = relationship(back_populates="snapshots")


# ---------------------------------------------------------------------------
# Instagram Public Creator Analytics Models
# ---------------------------------------------------------------------------


class InstagramCreatorProfile(Base):
    """A publicly tracked Instagram creator profile."""

    __tablename__ = "instagram_creator_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    provider_id: Mapped[str | None] = mapped_column(String(128), nullable=True)

    full_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    biography: Mapped[str | None] = mapped_column(Text, nullable=True)
    profile_pic_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    external_url: Mapped[str | None] = mapped_column(String(512), nullable=True)

    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_private: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    followers_count: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    following_count: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    media_count: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    last_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    media: Mapped[list["InstagramMedia"]] = relationship(
        back_populates="profile", cascade="all, delete-orphan"
    )
    snapshots: Mapped[list["InstagramSnapshot"]] = relationship(
        back_populates="profile", cascade="all, delete-orphan"
    )


class InstagramMedia(Base):
    """A recently published public media item (post or reel) from an Instagram creator."""

    __tablename__ = "instagram_media"
    __table_args__ = (
        UniqueConstraint("profile_id", "media_id", name="uq_instagram_media_per_profile"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("instagram_creator_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    media_id: Mapped[str] = mapped_column(String(128), nullable=False)
    shortcode: Mapped[str | None] = mapped_column(String(64), nullable=True)
    caption: Mapped[str | None] = mapped_column(Text, nullable=True)
    media_type: Mapped[str | None] = mapped_column(String(32), nullable=True)  # "IMAGE", "VIDEO", "REEL", "CAROUSEL"
    thumbnail_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    permalink: Mapped[str | None] = mapped_column(String(512), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    like_count: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    comment_count: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    view_count: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    engagement_rate: Mapped[float | None] = mapped_column(Float, nullable=True)

    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    profile: Mapped[InstagramCreatorProfile] = relationship(back_populates="media")


class InstagramSnapshot(Base):
    """A dated snapshot of an Instagram creator's follower and performance metrics."""

    __tablename__ = "instagram_snapshots"
    __table_args__ = (
        UniqueConstraint("profile_id", "snapshot_date", name="uq_instagram_snapshot_per_day"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("instagram_creator_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    snapshot_date: Mapped[date] = mapped_column(Date, nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    followers_count: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    following_count: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    media_count: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    avg_likes: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_comments: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_engagement_rate: Mapped[float | None] = mapped_column(Float, nullable=True)

    profile: Mapped[InstagramCreatorProfile] = relationship(back_populates="snapshots")


# ---------------------------------------------------------------------------
# Collaboration tracker (creator workspace)
# ---------------------------------------------------------------------------

COLLAB_STATUSES = ("pitched", "negotiating", "active", "completed", "declined")


class Collaboration(Base):
    """A brand/partner collaboration a creator is tracking."""

    __tablename__ = "collaborations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    brand_name: Mapped[str] = mapped_column(String(120), nullable=False)
    contact_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pitched")
    budget: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


# ---------------------------------------------------------------------------
# Agency Workspace Models
# ---------------------------------------------------------------------------


class AgencyProfile(Base):
    """Profile details for an agency account."""

    __tablename__ = "agency_profiles"

    agency_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )
    agency_name: Mapped[str] = mapped_column(String(150), nullable=False)
    website: Mapped[str | None] = mapped_column(Text, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    contact_number: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    user: Mapped["User"] = relationship()


class AgencyClient(Base):
    """Client managed by an agency."""

    __tablename__ = "agency_clients"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    agency_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    company: Mapped[str | None] = mapped_column(String(150), nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Active")
    website: Mapped[str | None] = mapped_column(String(255), nullable=True)
    social_accounts: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    creators: Mapped[list["AgencyClientCreator"]] = relationship(
        back_populates="client", cascade="all, delete-orphan"
    )
    campaigns: Mapped[list["AgencyCampaign"]] = relationship(back_populates="client")


class AgencyClientCreator(Base):
    """Connection between an agency client and a creator."""

    __tablename__ = "agency_client_creators"
    __table_args__ = (
        UniqueConstraint("client_id", "creator_id", name="uq_client_creator"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[int] = mapped_column(
        ForeignKey("agency_clients.id", ondelete="CASCADE"), index=True, nullable=False
    )
    creator_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    client: Mapped["AgencyClient"] = relationship(back_populates="creators")
    creator: Mapped["User"] = relationship()


class AgencyCreator(Base):
    """Creator in an agency's roster or invited creators."""

    __tablename__ = "agency_creators"
    __table_args__ = (
        UniqueConstraint("agency_id", "creator_email", name="uq_agency_creator_email"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    agency_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    creator_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    creator_name: Mapped[str] = mapped_column(String(150), nullable=False)
    creator_email: Mapped[str] = mapped_column(String(255), nullable=False)
    platform: Mapped[str] = mapped_column(String(50), nullable=False, default="YouTube")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Active")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    creator: Mapped["User | None"] = relationship(foreign_keys=[creator_id])


class AgencyCampaign(Base):
    """Marketing or promotion campaign managed by an agency."""

    __tablename__ = "agency_campaigns"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    agency_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    client_id: Mapped[int | None] = mapped_column(
        ForeignKey("agency_clients.id", ondelete="SET NULL"), index=True, nullable=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Active")
    budget: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="USD")
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    target_views: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    target_engagement_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_conversions: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    client: Mapped[AgencyClient | None] = relationship(back_populates="campaigns")
    creators: Mapped[list["AgencyCampaignCreator"]] = relationship(
        back_populates="campaign", cascade="all, delete-orphan"
    )


class AgencyCampaignCreator(Base):
    """Assignment of a creator to a campaign."""

    __tablename__ = "agency_campaign_creators"
    __table_args__ = (
        UniqueConstraint("campaign_id", "creator_id", name="uq_campaign_creator"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    campaign_id: Mapped[int] = mapped_column(
        ForeignKey("agency_campaigns.id", ondelete="CASCADE"), index=True, nullable=False
    )
    creator_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    deliverables: Mapped[str | None] = mapped_column(Text, nullable=True)
    fee: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Assigned")
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    campaign: Mapped[AgencyCampaign] = relationship(back_populates="creators")
    creator: Mapped[User] = relationship()


class AgencyNotification(Base):
    """Notifications sent to an agency user."""

    __tablename__ = "agency_notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    agency_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    type: Mapped[str] = mapped_column(String(50), nullable=False, default="general")
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


# ---------------------------------------------------------------------------
# Marketing Team Workspace Models
# ---------------------------------------------------------------------------


class MarketingProfile(Base):
    """Profile details for a marketing team user."""

    __tablename__ = "marketing_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )
    team_name: Mapped[str] = mapped_column(String(150), nullable=False, default="Marketing Team")
    company: Mapped[str | None] = mapped_column(String(150), nullable=True)
    department: Mapped[str | None] = mapped_column(String(100), nullable=True)
    contact_number: Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    user: Mapped["User"] = relationship()


class MarketingCampaign(Base):
    """Marketing campaigns managed by a marketing team."""

    __tablename__ = "marketing_campaigns"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    brand_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    objectives: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Active")
    budget: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    spent: Mapped[int | None] = mapped_column(BigInteger, default=0, nullable=True)
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="USD")
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    target_views: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    target_engagement_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_reach: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    platform: Mapped[str | None] = mapped_column(String(50), nullable=True)
    target_audience: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    creators: Mapped[list["MarketingCampaignCreator"]] = relationship(
        back_populates="campaign", cascade="all, delete-orphan"
    )


class MarketingCampaignCreator(Base):
    """Assignment of a creator to a marketing campaign."""

    __tablename__ = "marketing_campaign_creators"
    __table_args__ = (
        UniqueConstraint("campaign_id", "creator_id", name="uq_mkt_campaign_creator"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    campaign_id: Mapped[int] = mapped_column(
        ForeignKey("marketing_campaigns.id", ondelete="CASCADE"), index=True, nullable=False
    )
    creator_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    deliverables: Mapped[str | None] = mapped_column(Text, nullable=True)
    fee: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Assigned")
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    campaign: Mapped[MarketingCampaign] = relationship(back_populates="creators")
    creator: Mapped[User] = relationship()


class MarketingCreatorShortlist(Base):
    """Creators shortlisted by a marketing team member for upcoming campaigns."""

    __tablename__ = "marketing_creator_shortlist"
    __table_args__ = (
        UniqueConstraint("user_id", "creator_id", name="uq_mkt_shortlist"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    creator_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    creator: Mapped[User] = relationship(foreign_keys=[creator_id])


class MarketingStrategy(Base):
    """Strategic marketing plans and roadmaps."""

    __tablename__ = "marketing_strategies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    objective: Mapped[str] = mapped_column(String(255), nullable=False)
    target_audience: Mapped[str | None] = mapped_column(String(255), nullable=True)
    platforms: Mapped[str | None] = mapped_column(String(255), nullable=True)
    content_strategy: Mapped[str | None] = mapped_column(Text, nullable=True)
    planned_budget: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="USD")
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    assigned_team_member: Mapped[str | None] = mapped_column(String(150), nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="In Planning")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class MarketingCollaboration(Base):
    """Influencer collaboration and content approval tracking."""

    __tablename__ = "marketing_collaborations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    creator_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    campaign_id: Mapped[int | None] = mapped_column(
        ForeignKey("marketing_campaigns.id", ondelete="SET NULL"), index=True, nullable=True
    )
    brand_name: Mapped[str] = mapped_column(String(150), nullable=False)
    deliverables: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Requested")
    deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    content_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_status: Mapped[str] = mapped_column(String(30), nullable=False, default="Pending")
    feedback: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    creator: Mapped[User] = relationship(foreign_keys=[creator_id])
    campaign: Mapped[MarketingCampaign | None] = relationship()


class CampaignContent(Base):
    """A YouTube/Instagram post linked to a marketing campaign."""

    __tablename__ = "campaign_contents"
    __table_args__ = (
        UniqueConstraint("campaign_id", "platform_content_id", name="uq_campaign_content"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    campaign_id: Mapped[int] = mapped_column(
        ForeignKey("marketing_campaigns.id", ondelete="CASCADE"), index=True, nullable=False
    )
    creator_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    platform: Mapped[str] = mapped_column(String(30), nullable=False)  # youtube/instagram
    content_url: Mapped[str] = mapped_column(Text, nullable=False)
    platform_content_id: Mapped[str] = mapped_column(String(128), nullable=False)
    title: Mapped[str | None] = mapped_column(String(500), nullable=True)
    actual_views: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    actual_likes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    actual_comments: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    analytics_status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")
    last_refreshed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class CampaignAnalyticsSnapshot(Base):
    """Historical analytics snapshot for a campaign."""

    __tablename__ = "campaign_analytics_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    campaign_id: Mapped[int] = mapped_column(
        ForeignKey("marketing_campaigns.id", ondelete="CASCADE"), index=True, nullable=False
    )
    actual_views: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    target_views: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    progress_percent: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    remaining_views: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class MarketingNotification(Base):
    """Notifications sent to a marketing team user."""

    __tablename__ = "marketing_notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    type: Mapped[str] = mapped_column(String(50), nullable=False, default="general")
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


# ---------------------------------------------------------------------------
# Marketing Team Content Calendar (Content Plans)
# ---------------------------------------------------------------------------


class MarketingContentPlan(Base):
    """Content calendar / content plan items for marketing teams."""

    __tablename__ = "marketing_content_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    platform: Mapped[str] = mapped_column(String(50), nullable=False, default="YouTube")
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="Planned"
    )  # Planned, Pending Approval, Approved, Published
    publish_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    publish_time: Mapped[str | None] = mapped_column(String(10), nullable=True)
    content_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    campaign_id: Mapped[int | None] = mapped_column(
        ForeignKey("marketing_campaigns.id", ondelete="SET NULL"), index=True, nullable=True
    )
    creator_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


# ---------------------------------------------------------------------------
# Marketing Team Audience Segments
# ---------------------------------------------------------------------------


class MarketingAudienceSegment(Base):
    """Audience segments for marketing intelligence."""

    __tablename__ = "marketing_audience_segments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    segment_name: Mapped[str] = mapped_column(String(150), nullable=False)
    platform: Mapped[str] = mapped_column(String(50), nullable=False, default="YouTube")
    audience_size: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    age_group: Mapped[str | None] = mapped_column(String(50), nullable=True)
    gender: Mapped[str | None] = mapped_column(String(20), nullable=True)
    location: Mapped[str | None] = mapped_column(String(100), nullable=True)
    interests: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


# ---------------------------------------------------------------------------
# Marketing Team Leads and Conversions
# ---------------------------------------------------------------------------


class MarketingLead(Base):
    """Leads and conversion tracking for marketing campaigns."""

    __tablename__ = "marketing_leads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    campaign_id: Mapped[int | None] = mapped_column(
        ForeignKey("marketing_campaigns.id", ondelete="SET NULL"), index=True, nullable=True
    )
    lead_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    lead_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source: Mapped[str] = mapped_column(String(100), nullable=False, default="organic")
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="new"
    )  # new, contacted, qualified, converted, lost
    conversion_value: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="USD")
    converted_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


# ---------------------------------------------------------------------------
# Admin activity monitoring models
# ---------------------------------------------------------------------------


class AdminActivityLog(Base):
    """Immutable log of administrator and system activity."""

    __tablename__ = "admin_activity_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    actor_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    actor_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    action: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    target_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    target_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    target_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False, index=True
    )

    actor: Mapped["User | None"] = relationship(foreign_keys=[actor_id])


class AdminNotification(Base):
    """System notifications visible to administrators."""

    __tablename__ = "admin_notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    type: Mapped[str] = mapped_column(String(50), nullable=False, default="general")
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False, index=True
    )
