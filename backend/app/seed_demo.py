"""Idempotent demo/sample dataset seeding.

``seed_demo_data`` is safe to run repeatedly (startup and
``python -m app.scripts.seed_demo``): every item is created only when missing,
so existing databases are topped up — never duplicated — and user-created or
OAuth-connected records are never touched.

The sample creator ("Alex Creates", demo@creatoriq.dev) carries the complete
Demo Mode dataset used by the ``mode=demo`` analytics endpoints for any
signed-in creator: five platforms with 30 days of daily content metrics, all
five documented revenue streams, audience demographics, notifications, and a
sample report.
"""
import math
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy.orm import Session

from app.database import Base, SessionLocal, engine
from app.models import (
    AgencyProfile, AgencyTeamMember, AudienceInsight, Campaign, CampaignCreator,
    ContentMetric, ContentPost, CreatorProfile, MarketingTeamProfile,
    Notification, RevenueRecord, Report, SocialAccount, User, WorkspaceAccess,
)
from app.security import hash_password

HISTORY_DAYS = 30

# platform, handle, followers, per-platform engagement factor.
SAMPLE_ACCOUNTS = [
    ("YouTube", "@alexcreates", 28450, 1.40),
    ("Instagram", "@alex.creates", 17820, 1.00),
    ("Facebook", "Alex Creates", 9310, 0.85),
    ("X", "@alexcreates", 6120, 0.70),
    ("LinkedIn", "Alex Morgan", 8480, 0.75),
]

SAMPLE_POST_TITLES = {
    "YouTube": [
        "5 Python Tools I Use Every Day",
        "Build a Portfolio That Gets Noticed",
        "React vs Vue: What to Choose",
    ],
    "Instagram": [
        "A clean desk, a clear plan",
        "3 coding habits that actually help",
        "Behind the scenes: project day",
    ],
    "Facebook": [
        "Weekly dev log #12: shipping the refactor",
        "How I plan a content calendar",
        "Community Q&A: career switch stories",
    ],
    "X": [
        "Thread: lessons from 100 days of shipping",
        "The one metric I check every morning",
        "Hot take: consistency beats intensity",
    ],
    "LinkedIn": [
        "What 3 years of content taught me about focus",
        "Hiring junior devs: what actually matters",
        "From classroom to creator: my transition",
    ],
}

SAMPLE_REVENUE = [
    ("Sponsorships", Decimal("12500.00"), "INR", "DevTools.ai brand collaboration", 9),
    ("Sponsorships", Decimal("9800.00"), "INR", "Course launch sponsorship", 26),
    ("Ad revenue", Decimal("6840.00"), "INR", "Platform earnings", 3),
    ("Ad revenue", Decimal("5920.00"), "INR", "Platform earnings", 18),
    ("Affiliate marketing", Decimal("3260.00"), "INR", "Gear links commission", 7),
    ("Affiliate marketing", Decimal("2870.00"), "INR", "Course affiliate payout", 22),
    ("Brand collaborations", Decimal("15400.00"), "INR", "Keyboard brand collab", 14),
    ("Brand collaborations", Decimal("12100.00"), "INR", "Hosting partner collab", 31),
    ("Subscription revenue", Decimal("4950.00"), "INR", "Member tier renewals", 5),
    ("Subscription revenue", Decimal("4725.00"), "INR", "Member tier renewals", 20),
]

SAMPLE_NOTIFICATIONS = [
    ("Weekly performance is ready", "Your demo workspace has a fresh 7-day overview.", "performance", 1),
    ("Sponsorship marked paid", "DevTools.ai collaboration of ₹12,500 was marked paid.", "revenue", 4),
    ("Sync completed", "Sample YouTube and Instagram accounts refreshed their metrics.", "sync", 2),
]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    """Treat stored naive timestamps (SQLite) as UTC for comparisons."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _sample_engagement_multiplier(content_post_id: int, recorded_on: date) -> float:
    phase = recorded_on.toordinal() * 0.48 + content_post_id * 0.85
    return 0.84 + 0.34 * (0.5 + 0.5 * math.sin(phase))


def _sample_metric_row(
    *,
    content_post_id: int,
    recorded_on: date,
    base_views: int,
    watch_per_view: int,
) -> ContentMetric:
    eng_mult = _sample_engagement_multiplier(content_post_id, recorded_on)
    likes = int(base_views * 0.075 * eng_mult)
    comments = int(base_views * 0.012 * (0.9 + 0.2 * math.cos(recorded_on.toordinal() * 0.6)))
    shares = int(base_views * 0.009 * eng_mult)
    saves = int(base_views * 0.014 * eng_mult)
    reach = int(base_views * (0.78 + 0.08 * (0.5 + 0.5 * math.sin(recorded_on.toordinal() * 0.35))))
    return ContentMetric(
        content_post_id=content_post_id,
        recorded_on=recorded_on,
        views=base_views,
        likes=likes,
        comments=comments,
        shares=shares,
        saves=saves,
        watch_time_seconds=base_views * watch_per_view,
        reach=reach,
        impressions=int(base_views * 1.22),
        engagement_rate=round((likes + comments + shares + saves) / max(reach, 1) * 100, 2),
        metrics_available=[
            "views", "likes", "comments", "shares", "saves",
            "watch_time_seconds", "reach", "impressions",
        ],
    )


def _ensure_account(
    db: Session, profile: CreatorProfile, platform: str, handle: str, followers: int
) -> tuple[SocialAccount, bool]:
    """Return the sample account for a platform, creating it when missing."""
    account = (
        db.query(SocialAccount)
        .filter_by(creator_profile_id=profile.id, platform=platform, is_connected=False)
        .first()
    )
    if account is not None:
        if not account.followers_count:
            account.followers_count = followers
        return account, False

    account = SocialAccount(
        creator_profile_id=profile.id,
        platform=platform,
        handle=handle,
        followers_count=followers,
        profile_url=f"https://{platform.lower()}.com/{handle.lstrip('@')}",
        is_connected=False,
    )
    db.add(account)
    db.flush()
    return account, True


def _ensure_post_with_history(
    db: Session,
    account: SocialAccount,
    title: str,
    post_index: int,
    platform_factor: float,
) -> ContentPost:
    """Create the post when missing and guarantee HISTORY_DAYS of metrics."""
    post = (
        db.query(ContentPost)
        .filter_by(social_account_id=account.id, title=title)
        .first()
    )
    if post is None:
        post = ContentPost(
            social_account_id=account.id,
            title=title,
            content_type="Short video" if account.platform != "YouTube" or post_index == 0 else "Video",
            post_url=None,
            published_at=_utc_now() - timedelta(days=HISTORY_DAYS + 2 + post_index),
        )
        db.add(post)
        db.flush()
    elif post.published_at is None or _as_utc(post.published_at) > _utc_now() - timedelta(
        days=HISTORY_DAYS
    ):
        # Keep the publish date ahead of the metric history so Content Manager
        # status stays coherent with the 30-day timeline.
        post.published_at = _utc_now() - timedelta(days=HISTORY_DAYS + 2 + post_index)

    existing_rows = {
        metric.recorded_on: metric
        for metric in db.query(ContentMetric).filter(
            ContentMetric.content_post_id == post.id
        ).all()
    }

    # Deterministic rising trend with realistic day-of-week cadence across the window.
    multipliers = [1.0, 0.73, 0.52]
    watch_per_view = 18 if account.platform == "YouTube" else 9
    today = date.today()
    for offset in range(HISTORY_DAYS - 1, -1, -1):
        recorded = today - timedelta(days=offset)
        growth = 0.55 + (HISTORY_DAYS - 1 - offset) * 0.012
        cadence = 0.88 + 0.24 * (0.5 + 0.5 * math.sin(recorded.toordinal() * 0.65 + post_index * 1.1))
        base_views = int(
            (1250 + (2 - post_index) * 440)
            * multipliers[post_index]
            * platform_factor
            * growth
            * cadence
        )
        fresh = _sample_metric_row(
            content_post_id=post.id,
            recorded_on=recorded,
            base_views=base_views,
            watch_per_view=watch_per_view,
        )
        if recorded in existing_rows:
            if not account.is_connected:
                existing = existing_rows[recorded]
                existing.views = fresh.views
                existing.likes = fresh.likes
                existing.comments = fresh.comments
                existing.shares = fresh.shares
                existing.saves = fresh.saves
                existing.watch_time_seconds = fresh.watch_time_seconds
                existing.reach = fresh.reach
                existing.impressions = fresh.impressions
                existing.engagement_rate = fresh.engagement_rate
            continue
        db.add(fresh)
    return post


def _ensure_audience_insight(db: Session, account: SocialAccount) -> None:
    today = date.today()
    existing = (
        db.query(AudienceInsight)
        .filter_by(social_account_id=account.id, recorded_on=today)
        .first()
    )
    if existing is not None:
        if not existing.metrics_available:
            existing.metrics_available = [
                "age_distribution", "gender_distribution",
                "geographic_distribution", "device_distribution",
                "active_hours", "reach", "impressions",
            ]
        return

    db.add(AudienceInsight(
        social_account_id=account.id,
        recorded_on=today,
        age_distribution={"18-24": 42, "25-34": 36, "35-44": 15, "45+": 7},
        gender_distribution={"women": 48, "men": 49, "unspecified": 3},
        geographic_distribution={
            "India": 61, "United States": 16, "United Kingdom": 8, "Other": 15,
        },
        device_distribution={"mobile": 78, "desktop": 17, "tablet": 5},
        active_hours={"09": 18, "12": 27, "18": 41, "21": 14},
        impressions=18000,
        reach=14600,
        metrics_available=[
            "age_distribution", "gender_distribution",
            "geographic_distribution", "device_distribution",
            "active_hours", "reach", "impressions",
        ],
    ))


def ensure_sample_content(db: Session, profile: CreatorProfile) -> None:
    """Idempotently guarantee the full sample content + audience dataset."""
    for platform, handle, followers, factor in SAMPLE_ACCOUNTS:
        account, created = _ensure_account(db, profile, platform, handle, followers)
        _ensure_audience_insight(db, account)
        for post_index, title in enumerate(SAMPLE_POST_TITLES[platform]):
            _ensure_post_with_history(db, account, title, post_index, factor)


def ensure_sample_extras(db: Session, profile: CreatorProfile) -> None:
    """Idempotently guarantee revenue, notifications, and a sample report."""
    existing_sources = {
        record.source
        for record in db.query(RevenueRecord)
        .filter(RevenueRecord.creator_profile_id == profile.id)
        .all()
    }
    for source, amount, currency, description, days_ago in SAMPLE_REVENUE:
        if source in existing_sources:
            continue
        db.add(RevenueRecord(
            creator_profile_id=profile.id,
            source=source,
            amount=amount,
            currency=currency,
            description=description,
            recorded_on=date.today() - timedelta(days=days_ago),
        ))

    existing_titles = {
        notification.title
        for notification in db.query(Notification)
        .filter(Notification.creator_profile_id == profile.id)
        .all()
    }
    for title, message, category, days_ago in SAMPLE_NOTIFICATIONS:
        if title in existing_titles:
            continue
        db.add(Notification(
            creator_profile_id=profile.id,
            title=title,
            message=message,
            category=category,
            created_at=_utc_now() - timedelta(days=days_ago),
        ))

    if not db.query(Report).filter(Report.creator_profile_id == profile.id).first():
        db.add(Report(
            creator_profile_id=profile.id,
            report_type="weekly_analytics",
            title="Weekly Creator Performance",
            format="PDF",
            days=7,
            status="sample",
        ))


def _seed_role_workspaces(db: Session) -> None:
    """Seed the admin and the agency/marketing demo role accounts."""
    admin = db.query(User).filter(User.email == "admin@creatoriq.dev").first()
    if admin is None:
        admin = User(
            email="admin@creatoriq.dev",
            full_name="CreatorIQ Administrator",
            hashed_password=hash_password("CreatorIQAdmin@123"),
            role="administrator",
            is_active=True,
        )
        db.add(admin)
    else:
        admin.role = "administrator"
        admin.is_active = True

    role_demo_accounts = [
        ("agency@creatoriq.dev", "Taylor Agency", "AgencyDemo@123", "agency",
         "Taylor Agency Workspace", "Creator & brand partnerships"),
        ("marketing@creatoriq.dev", "Jordan Marketing", "MarketingDemo@123", "marketing_team",
         "Jordan Marketing Workspace", "Content marketing"),
    ]
    for email, full_name, password, role, profile_name, focus_area in role_demo_accounts:
        demo_user = db.query(User).filter(User.email == email).first()
        if demo_user is None:
            demo_user = User(
                email=email,
                full_name=full_name,
                hashed_password=hash_password(password),
                role=role,
                is_active=True,
            )
            db.add(demo_user)
            db.flush()
        else:
            demo_user.role = role
            demo_user.is_active = True

        legacy_creator_profile = db.query(CreatorProfile).filter(
            CreatorProfile.user_id == demo_user.id
        ).first()
        legacy_name = (
            legacy_creator_profile.display_name if legacy_creator_profile else profile_name
        )
        legacy_focus = (
            legacy_creator_profile.niche if legacy_creator_profile else focus_area
        )
        if role == "agency":
            role_profile = db.query(AgencyProfile).filter(
                AgencyProfile.user_id == demo_user.id
            ).first()
            if role_profile is None:
                role_profile = AgencyProfile(
                    user_id=demo_user.id,
                    agency_name=legacy_name,
                    service_focus=legacy_focus,
                    bio="Seeded agency workspace for reviewing creator analytics with consent.",
                    website="https://creatoriq.dev/agency",
                    contact_number="+91 90000 00000",
                    business_email=email,
                    country="India",
                    address="CreatorIQ Demo, Bengaluru",
                )
                db.add(role_profile)
            else:
                role_profile.agency_name = role_profile.agency_name or legacy_name
                role_profile.service_focus = role_profile.service_focus or legacy_focus
                role_profile.bio = role_profile.bio or "Seeded agency workspace for reviewing creator analytics with consent."
                role_profile.website = role_profile.website or "https://creatoriq.dev/agency"
                role_profile.contact_number = role_profile.contact_number or "+91 90000 00000"
                role_profile.business_email = role_profile.business_email or email
                role_profile.country = role_profile.country or "India"
                role_profile.address = role_profile.address or "CreatorIQ Demo, Bengaluru"
        else:
            role_profile = db.query(MarketingTeamProfile).filter(
                MarketingTeamProfile.user_id == demo_user.id
            ).first()
            if role_profile is None:
                role_profile = MarketingTeamProfile(
                    user_id=demo_user.id,
                    team_name=legacy_name,
                    focus_area=legacy_focus,
                    bio="Seeded marketing workspace for campaign and creator analytics review.",
                )
                db.add(role_profile)
            else:
                role_profile.team_name = role_profile.team_name or legacy_name
                role_profile.focus_area = role_profile.focus_area or legacy_focus
                role_profile.bio = role_profile.bio or "Seeded marketing workspace for campaign and creator analytics review."


def _seed_demo_collaborations(db: Session, creator_profile: CreatorProfile) -> None:
    """Give the seeded agency and marketing accounts approved demo access."""
    agency_user = db.query(User).filter(User.email == "agency@creatoriq.dev").first()
    marketing_user = db.query(User).filter(User.email == "marketing@creatoriq.dev").first()
    if agency_user is None or marketing_user is None:
        return

    granted = [
        "profile", "followers", "content", "audience",
        "growth", "revenue", "platforms",
    ]
    for collaborator in (agency_user, marketing_user):
        access = db.query(WorkspaceAccess).filter(
            WorkspaceAccess.creator_profile_id == creator_profile.id,
            WorkspaceAccess.collaborator_user_id == collaborator.id,
        ).first()
        if access is None:
            access = WorkspaceAccess(
                creator_profile_id=creator_profile.id,
                collaborator_user_id=collaborator.id,
                collaborator_role=collaborator.role,
                status="approved",
                request_note="Seeded demo access for the shared sample creator.",
                requested_permissions=list(granted),
                granted_permissions=list(granted),
                decided_at=_utc_now(),
            )
            db.add(access)
        else:
            access.collaborator_role = collaborator.role
            access.status = "approved"
            access.requested_permissions = list(granted)
            access.granted_permissions = list(granted)
            access.decided_at = access.decided_at or _utc_now()

    # Agency team members and a sample campaign make the agency workspace
    # non-empty on first sign-in.
    for full_name, email, role, status in (
        ("Taylor Agency Owner", "owner@creatoriq.dev", "agency_owner", "active"),
        ("Demo Analyst", "analyst@creatoriq.dev", "analyst", "invited"),
    ):
        member = db.query(AgencyTeamMember).filter(
            AgencyTeamMember.agency_user_id == agency_user.id,
            AgencyTeamMember.email == email,
        ).first()
        if member is None:
            db.add(AgencyTeamMember(
                agency_user_id=agency_user.id,
                email=email,
                full_name=full_name,
                role=role,
                status=status,
                joined_at=_utc_now() if status == "active" else None,
            ))

    campaign = db.query(Campaign).filter(
        Campaign.agency_user_id == agency_user.id,
        Campaign.name == "CreatorIQ Demo Campaign",
    ).first()
    if campaign is None:
        campaign = Campaign(
            agency_user_id=agency_user.id,
            name="CreatorIQ Demo Campaign",
            brand="CreatorIQ",
            description="Seeded demo campaign for the agency workspace.",
            start_date=date.today() - timedelta(days=30),
            end_date=date.today(),
            budget=Decimal("50000.00"),
            currency="INR",
            platforms=["YouTube", "Instagram"],
            objectives="Showcase the seeded sample creator performance.",
            status="active",
        )
        db.add(campaign)
        db.flush()
    assignment = db.query(CampaignCreator).filter(
        CampaignCreator.campaign_id == campaign.id,
        CampaignCreator.creator_profile_id == creator_profile.id,
    ).first()
    if assignment is None:
        db.add(CampaignCreator(
            campaign_id=campaign.id,
            creator_profile_id=creator_profile.id,
            status="assigned",
            notes="Seeded demo assignment.",
        ))

    # Account-scoped notifications for the non-creator demo roles.
    for user, title, message in (
        (agency_user, "Demo workspace ready", "Your seeded agency workspace has sample creator access."),
        (marketing_user, "Demo workspace ready", "Your seeded marketing workspace has sample creator access."),
    ):
        existing = db.query(Notification).filter(
            Notification.user_id == user.id,
            Notification.title == title,
        ).first()
        if existing is None:
            db.add(Notification(
                user_id=user.id,
                title=title,
                message=message,
                category="performance",
                created_at=_utc_now(),
            ))


def seed_demo_data(db: Session) -> None:
    _seed_role_workspaces(db)

    sample_user = db.query(User).filter(User.email == "demo@creatoriq.dev").first()
    if sample_user is None:
        sample_user = User(
            email="demo@creatoriq.dev",
            full_name="Alex Morgan",
            hashed_password=hash_password("CreatorIQ@123"),
            role="creator",
            is_active=True,
        )
        db.add(sample_user)
        db.flush()

    profile = (
        db.query(CreatorProfile).filter_by(user_id=sample_user.id).first()
    )
    if profile is None:
        profile = CreatorProfile(
            user_id=sample_user.id,
            display_name="Alex Creates",
            niche="Technology & Education",
            bio="Demo workspace for creator performance analytics.",
        )
        db.add(profile)
        db.flush()

    ensure_sample_content(db, profile)
    ensure_sample_extras(db, profile)

    # Legacy rows created before the richer dataset may lack availability
    # metadata; patch them so nothing renders as fabricated or hidden.
    sample_account_ids = [
        account.id
        for account in db.query(SocialAccount).filter_by(
            creator_profile_id=profile.id, is_connected=False,
        ).all()
    ]
    if sample_account_ids:
        sample_post_ids = [
            post.id
            for post in db.query(ContentPost).filter(
                ContentPost.social_account_id.in_(sample_account_ids)
            ).all()
        ]
        if sample_post_ids:
            for metric in db.query(ContentMetric).filter(
                ContentMetric.content_post_id.in_(sample_post_ids)
            ).all():
                if not metric.metrics_available:
                    metric.metrics_available = [
                        "views", "likes", "comments", "shares", "saves",
                        "watch_time_seconds", "reach", "impressions",
                    ]
        for insight in db.query(AudienceInsight).filter(
            AudienceInsight.social_account_id.in_(sample_account_ids)
        ).all():
            if not insight.metrics_available:
                insight.metrics_available = [
                    "age_distribution", "gender_distribution",
                    "geographic_distribution", "device_distribution",
                    "active_hours", "reach", "impressions",
                ]

    _seed_demo_collaborations(db, profile)
    db.commit()
 
 
def main() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_demo_data(db)
    print("Creator demo: demo@creatoriq.dev / CreatorIQ@123")
    print("Agency demo: agency@creatoriq.dev / AgencyDemo@123")
    print("Marketing demo: marketing@creatoriq.dev / MarketingDemo@123")
    print("Admin demo: admin@creatoriq.dev / CreatorIQAdmin@123 (local review only)")


if __name__ == "__main__":
    main()
