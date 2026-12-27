from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.public_analytics import (
    public_youtube_audience,
    public_youtube_content_analytics,
    public_youtube_growth,
)
from app.models import (
    AccountMetric,
    AudienceInsight,
    ContentMetric,
    ContentPost,
    ContentSnapshot,
    CreatorProfile,
    LinkedInCommunityCredential,
    SocialAccount,
    User,
)

router = APIRouter(prefix="/analytics", tags=["Content and audience analytics"])


def _profile(db: Session, user: User) -> CreatorProfile | None:
    if user.role != "creator":
        return None
    return db.query(CreatorProfile).filter_by(user_id=user.id).first()


def _sample_profile(db: Session) -> CreatorProfile | None:
    """The seeded sample creator whose data backs Demo mode.

    Demo mode is a shared, read-only sample dataset: any signed-in creator can
    preview it, clearly labelled, while their own live data stays untouched.
    """
    sample_user = (
        db.query(User)
        .filter(User.email == "demo@creatoriq.dev", User.role == "creator")
        .first()
    )
    if sample_user is None:
        return None
    return db.query(CreatorProfile).filter_by(user_id=sample_user.id).first()


def _profile_for_mode(
    db: Session, user: User, mode: str
) -> CreatorProfile | None:
    """Resolve whose records an analytics request reads.

    ``mode=demo`` always reads the shared sample creator's records (falling
    back to the requester's own when the sample creator is not seeded);
    ``mode=live`` reads the requester's own connected platforms.
    """
    if mode == "demo":
        sample = _sample_profile(db)
        if sample is not None:
            return sample
    return _profile(db, user)


def _accounts(
    db: Session,
    profile_id: int,
    platform: str | None = None,
    mode: Literal["live", "demo"] = "live",
) -> list[SocialAccount]:
    query = db.query(SocialAccount).filter_by(creator_profile_id=profile_id)
    query = query.filter(~SocialAccount.platform.ilike("tiktok"))
    if platform:
        query = query.filter(SocialAccount.platform.ilike(platform.strip()))
    query = query.filter(SocialAccount.is_connected.is_(mode == "live"))
    return query.all()


def _date_window(days: int) -> date:
    return date.today() - timedelta(days=days - 1)


def _account_ids(accounts: list[SocialAccount]) -> list[int]:
    return [account.id for account in accounts]


def _content_rows(db: Session, accounts: list[SocialAccount]) -> list[tuple[ContentPost, SocialAccount]]:
    ids = _account_ids(accounts)
    if not ids:
        return []
    return (
        db.query(ContentPost, SocialAccount)
        .join(SocialAccount, ContentPost.social_account_id == SocialAccount.id)
        .filter(ContentPost.social_account_id.in_(ids))
        .all()
    )


@router.get("/content")
def content_analytics(
    days: int = Query(default=30, ge=7, le=90),
    platform: str | None = Query(default=None, max_length=30),
    mode: Literal["live", "demo"] = Query(default="live"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    public_youtube = public_youtube_content_analytics(
        db, user, platform, mode
    )
    profile = _profile_for_mode(db, user, mode)
    if profile is None:
        return {
            "days": days,
            "totals": {},
            "posts": [],
            "live_account_aggregates": [],
            "is_demo": False,
            "data_source": (
                "youtube_public"
                if public_youtube["creator_count"]
                else "none"
            ),
            "public_youtube": public_youtube,
        }
    accounts = _accounts(db, profile.id, platform, mode)
    posts = _content_rows(db, accounts)
    start = _date_window(days)
    result = []
    totals = defaultdict(int)
    totals_availability = defaultdict(bool)
    total_engagement_numerator = 0
    total_engagement_denominator = 0
    has_any_engagement_data = False
    source_flags = set()
    post_account_ids = {post.social_account_id for post, _ in posts}
    for post, account in posts:
        metric_rows = (
            db.query(ContentMetric)
            .filter(ContentMetric.content_post_id == post.id, ContentMetric.recorded_on >= start)
            .order_by(ContentMetric.recorded_on)
            .all()
        )
        all_rows = db.query(ContentMetric).filter(ContentMetric.content_post_id == post.id).all()
        snapshot = db.query(ContentSnapshot).filter_by(content_post_id=post.id).one_or_none()
        fields = ["views", "likes", "comments", "shares", "saves", "watch_time_seconds", "reach", "impressions"]
        row_availability = {
            field for row in metric_rows for field in (row.metrics_available or [])
        }
        sums = {
            field: sum(
                int(getattr(row, field) or 0)
                for row in metric_rows
                if field in (row.metrics_available or [])
            )
            for field in fields
        }
        for field in fields:
            totals[field] += sums[field]
            totals_availability[field] = totals_availability[field] or field in row_availability
        engagement_numerator = 0
        engagement_denominator = 0
        has_engagement_data = False
        for row in metric_rows:
            row_available = set(row.metrics_available or [])
            denominator_field = next(
                (
                    field for field in ("views", "reach", "impressions")
                    if field in row_available and int(getattr(row, field) or 0) > 0
                ),
                None,
            ) or next(
                (field for field in ("views", "reach", "impressions") if field in row_available),
                None,
            )
            interactions_available = [
                field for field in ("likes", "comments", "shares", "saves")
                if field in row_available
            ]
            if denominator_field is None or not interactions_available:
                continue
            engagement_denominator += int(getattr(row, denominator_field) or 0)
            engagement_numerator += sum(int(getattr(row, field) or 0) for field in interactions_available)
            has_engagement_data = True
        total_engagement_denominator += engagement_denominator
        total_engagement_numerator += engagement_numerator
        has_any_engagement_data = has_any_engagement_data or has_engagement_data
        engagement = (
            round(engagement_numerator * 100 / engagement_denominator, 2)
            if has_engagement_data and engagement_denominator
            else (0.0 if has_engagement_data else None)
        )
        source_flags.add("live" if account.is_connected else "demo")
        latest_metric = max(all_rows, key=lambda row: row.recorded_on, default=None)
        available_for_post = {field: field in row_availability for field in fields}
        available_for_post["engagement_rate"] = engagement is not None
        result.append({
            "id": post.id,
            "title": post.title,
            "platform": account.platform,
            "handle": account.handle,
            "content_type": post.content_type,
            "post_url": post.post_url,
            "published_at": post.published_at.isoformat() if post.published_at else None,
            "views_period": sums["views"],
            "likes_period": sums["likes"],
            "comments_period": sums["comments"],
            "shares_period": sums["shares"],
            "saves_period": sums["saves"],
            "watch_time_seconds_period": sums["watch_time_seconds"],
            "reach_period": sums["reach"],
            "impressions_period": sums["impressions"],
            "views_total": snapshot.latest_views if snapshot else sum(row.views for row in all_rows),
            "likes_total": snapshot.latest_likes if snapshot else sum(row.likes for row in all_rows),
            "comments_total": snapshot.latest_comments if snapshot else sum(row.comments for row in all_rows),
            "engagement_rate": engagement,
            "metric_availability": available_for_post,
            "last_recorded_on": latest_metric.recorded_on.isoformat() if latest_metric else None,
            "source": "live" if account.is_connected else "demo",
        })
    result.sort(key=lambda item: (item["views_period"], item["views_total"]), reverse=True)

    live_account_aggregates = []
    for account in accounts:
        if not account.is_connected:
            continue
        # Surface LinkedIn Community aggregate analytics when per-post content is
        # unavailable/restricted (no fabricated posts). Do not double-count if this
        # account already has post-level metrics in the result set.
        if account.platform == "LinkedIn":
            has_post_metrics = account.id in post_account_ids
            cred = db.query(LinkedInCommunityCredential).filter_by(social_account_id=account.id).one_or_none()
            state = dict(cred.profile_data or {}) if cred else {}
            agg = dict(state.get("analytics_totals") or state.get("analytics") or {})
            if agg:
                available = {k for k, v in agg.items() if v is not None}
                interactions = sum(int(agg.get(k) or 0) for k in ("reactions", "comments", "reshares") if agg.get(k) is not None)
                denom = int(agg.get("impressions") or 0) or int(agg.get("members_reached") or 0)
                engagement = round(interactions * 100 / denom, 2) if denom > 0 and {"impressions", "members_reached"} & available and {"reactions", "comments", "reshares"} & available else None
                live_account_aggregates.append({
                    "account_id": account.id,
                    "platform": account.platform,
                    "handle": state.get("full_name") or account.handle,
                    "followers": state.get("followers") if state.get("followers") is not None else account.followers_count,
                    "analytics": agg,
                    "post_list_access_status": state.get("post_list_access_status"),
                    "posts_count": state.get("posts_count"),
                    "last_synced_at": state.get("last_synced_at") or (account.last_synced_at.isoformat() if account.last_synced_at else None),
                    "is_sample_data": False,
                    "engagement_rate": engagement,
                    "metric_availability": {
                        "impressions": agg.get("impressions") is not None,
                        "members_reached": agg.get("members_reached") is not None,
                        "reactions": agg.get("reactions") is not None,
                        "comments": agg.get("comments") is not None,
                        "reshares": agg.get("reshares") is not None,
                        "engagement_rate": engagement is not None,
                    },
                })
                source_flags.add("live")
                if not has_post_metrics:
                    # Map aggregate creator metrics into content-style totals for summary KPIs.
                    if agg.get("impressions") is not None:
                        totals["impressions"] += int(agg.get("impressions") or 0)
                        totals_availability["impressions"] = True
                    if agg.get("members_reached") is not None:
                        totals["reach"] += int(agg.get("members_reached") or 0)
                        totals_availability["reach"] = True
                    if agg.get("reactions") is not None:
                        totals["likes"] += int(agg.get("reactions") or 0)
                        totals_availability["likes"] = True
                    if agg.get("comments") is not None:
                        totals["comments"] += int(agg.get("comments") or 0)
                        totals_availability["comments"] = True
                    if agg.get("reshares") is not None:
                        totals["shares"] += int(agg.get("reshares") or 0)
                        totals_availability["shares"] = True
                    if engagement is not None and denom > 0:
                        total_engagement_numerator += interactions
                        total_engagement_denominator += denom
                        has_any_engagement_data = True
            elif account.is_connected:
                source_flags.add("live")

    average_engagement = (
        round(total_engagement_numerator * 100 / total_engagement_denominator, 2)
        if has_any_engagement_data and total_engagement_denominator
        else (0.0 if has_any_engagement_data else None)
    )
    all_sources = set(source_flags)
    if public_youtube["creator_count"]:
        all_sources.add("youtube_public")

    metric_availability = {
        field: any(bool(item.get("metric_availability", {}).get(field)) for item in result)
        for field in ["views", "likes", "comments", "shares", "saves", "watch_time_seconds", "reach", "impressions", "engagement_rate"]
    }
    # Include account-level aggregate availability (e.g. LinkedIn without per-post rows)
    if live_account_aggregates:
        for agg_row in live_account_aggregates:
            m = agg_row.get("metric_availability") or {}
            if m.get("impressions"):
                metric_availability["impressions"] = True
            if m.get("members_reached"):
                metric_availability["reach"] = True
            if m.get("reactions"):
                metric_availability["likes"] = True
            if m.get("comments"):
                metric_availability["comments"] = True
            if m.get("reshares"):
                metric_availability["shares"] = True
            if m.get("engagement_rate"):
                metric_availability["engagement_rate"] = True

    return {
        "days": days,
        "platform": platform,
        "totals": {**dict(totals), "posts_count": len(result), "average_engagement_rate": average_engagement},
        "posts": result,
        "live_account_aggregates": live_account_aggregates,
        "public_youtube": public_youtube,
        "is_demo": bool(source_flags) and source_flags == {"demo"},
        "data_source": "mixed" if len(all_sources) > 1 else next(iter(all_sources), "none"),
        "metric_availability": metric_availability,
    }


@router.get("/audience")
def audience_analytics(
    platform: str | None = Query(default=None, max_length=30),
    mode: Literal["live", "demo"] = Query(default="live"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    public_youtube = public_youtube_audience(db, user, platform, mode)
    profile = _profile_for_mode(db, user, mode)
    if profile is None:
        return {
            "accounts": [],
            "data_source": (
                "youtube_public" if public_youtube["creators"] else "none"
            ),
            "public_youtube": public_youtube,
        }
    accounts = _accounts(db, profile.id, platform, mode)
    result = []
    sources = set()
    for account in accounts:
        insight = (
            db.query(AudienceInsight)
            .filter_by(social_account_id=account.id)
            .order_by(AudienceInsight.recorded_on.desc())
            .first()
        )
        source = "live" if account.is_connected else "demo"
        sources.add(source)
        insight_available = set(insight.metrics_available or []) if insight else set()
        if insight:
            for field in (
                "age_distribution", "gender_distribution",
                "geographic_distribution", "device_distribution", "active_hours",
            ):
                if getattr(insight, field):
                    insight_available.add(field)
            if not account.is_connected:
                if insight.reach:
                    insight_available.add("reach")
                if insight.impressions:
                    insight_available.add("impressions")
        reach = insight.reach if insight else None
        impressions = insight.impressions if insight else None
        # Surface live LinkedIn Community aggregate reach/impressions when no
        # provider audience-insight record provides them.
        if account.is_connected and account.platform == "LinkedIn":
            cred = db.query(LinkedInCommunityCredential).filter_by(social_account_id=account.id).one_or_none()
            state = dict(cred.profile_data or {}) if cred else {}
            agg = dict(state.get("analytics_totals") or state.get("analytics") or {})
            if reach is None and agg.get("members_reached") is not None:
                reach = int(agg.get("members_reached") or 0)
                insight_available.add("reach")
            if impressions is None and agg.get("impressions") is not None:
                impressions = int(agg.get("impressions") or 0)
                insight_available.add("impressions")
        data = {
            "account_id": account.id,
            "platform": account.platform,
            "handle": account.handle,
            "followers_count": account.followers_count,
            "last_synced_at": account.last_synced_at.isoformat() if account.last_synced_at else None,
            "source": source,
            "recorded_on": insight.recorded_on.isoformat() if insight else None,
            "age_distribution": insight.age_distribution if insight else {},
            "gender_distribution": insight.gender_distribution if insight else {},
            "geographic_distribution": insight.geographic_distribution if insight else {},
            "device_distribution": insight.device_distribution if insight else {},
            "active_hours": insight.active_hours if insight else {},
            "reach": reach,
            "impressions": impressions,
            "available_metrics": {
                "age_distribution": "age_distribution" in insight_available,
                "gender_distribution": "gender_distribution" in insight_available,
                "geographic_distribution": "geographic_distribution" in insight_available,
                "device_distribution": "device_distribution" in insight_available,
                "active_hours": "active_hours" in insight_available,
                "reach": "reach" in insight_available,
                "impressions": "impressions" in insight_available,
            },
        }
        result.append(data)
    if public_youtube["creators"]:
        sources.add("youtube_public")

    return {
        "accounts": result,
        "public_youtube": public_youtube,
        "data_source": "mixed" if len(sources) > 1 else next(iter(sources), "none"),
        "note": "Demographics and account insights depend on each platform's granted API permissions. Metrics marked unavailable are not estimated or replaced with zero-valued claims.",
    }


@router.get("/growth")
def growth_trends(
    days: int = Query(default=30, ge=7, le=90),
    platform: str | None = Query(default=None, max_length=30),
    mode: Literal["live", "demo"] = Query(default="live"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    public_youtube = public_youtube_growth(
        db, user, days, platform, mode
    )
    profile = _profile_for_mode(db, user, mode)
    if profile is None:
        return {
            "days": [],
            "insights": [],
            "data_source": (
                "youtube_public" if public_youtube["creators"] else "none"
            ),
            "public_youtube": public_youtube,
        }
    accounts = _accounts(db, profile.id, platform, mode)
    account_ids = _account_ids(accounts)
    post_account = {
        post.id: account for post, account in _content_rows(db, accounts)
    }
    post_ids = list(post_account)
    start = _date_window(days)
    trend = defaultdict(lambda: {
        "values": defaultdict(int),
        "available": set(),
        "engagement_numerator": 0,
        "engagement_denominator": 0,
    })
    if post_ids:
        metric_rows = db.query(ContentMetric).filter(ContentMetric.content_post_id.in_(post_ids), ContentMetric.recorded_on >= start).all()
        for row in metric_rows:
            bucket = trend[row.recorded_on]
            account = post_account[row.content_post_id]
            available = set(row.metrics_available or [])
            bucket["available"].update(available)
            for field in ("views", "likes", "comments", "shares", "saves", "watch_time_seconds"):
                if field in available:
                    bucket["values"][field] += int(getattr(row, field) or 0)
            denominator_field = next(
                (
                    field for field in ("views", "reach", "impressions")
                    if field in available and int(getattr(row, field) or 0) > 0
                ),
                None,
            ) or next(
                (field for field in ("views", "reach", "impressions") if field in available),
                None,
            )
            interaction_fields = [
                field for field in ("likes", "comments", "shares", "saves")
                if field in available
            ]
            if denominator_field is not None and interaction_fields:
                bucket["engagement_denominator"] += int(getattr(row, denominator_field) or 0)
                bucket["engagement_numerator"] += sum(
                    int(getattr(row, field) or 0) for field in interaction_fields
                )
                bucket["available"].add("engagement_rate")
    if account_ids:
        account_rows = db.query(AccountMetric).filter(AccountMetric.social_account_id.in_(account_ids), AccountMetric.recorded_on >= start).all()
        for row in account_rows:
            bucket = trend[row.recorded_on]
            available = set(row.metrics_available or [])
            if {"followers_gained", "followers_lost"} <= available:
                bucket["values"]["net_followers"] += int(row.followers_gained or 0) - int(row.followers_lost or 0)
                bucket["available"].add("net_followers")
            if {"subscribers_gained", "subscribers_lost"} <= available:
                bucket["values"]["net_subscribers"] += int(row.subscribers_gained or 0) - int(row.subscribers_lost or 0)
                bucket["available"].add("net_subscribers")
            # LinkedIn Community aggregate analytics are stored at account level (no
            # per-post ContentMetric rows when individual posts are unavailable).
            # Include only real daily-series rows; exclude total-snapshot rows to
            # avoid plotting lifetime totals as a single day's value.
            if row.source == "linkedin_member_creator_daily_analytics":
                metric_map = (
                    ("impressions", "views", row.views),
                    ("reactions", "likes", row.likes),
                    ("comments", "comments", row.comments),
                    ("reshares", "shares", row.shares),
                )
                for available_key, trend_field, value in metric_map:
                    if available_key in available or trend_field in available:
                        bucket["values"][trend_field] += int(value or 0)
                        bucket["available"].add(trend_field)
                # Derive engagement rate from available daily aggregate interactions/views.
                has_views = ("impressions" in available or "views" in available) and int(row.views or 0) > 0
                interaction_keys = [k for k in ("reactions", "comments", "reshares", "likes", "comments", "shares") if k in available]
                if has_views and {"reactions", "comments", "reshares"} & available:
                    bucket["engagement_denominator"] += int(row.views or 0)
                    bucket["engagement_numerator"] += int(row.likes or 0) + int(row.comments or 0) + int(row.shares or 0)
                    bucket["available"].add("engagement_rate")
    daily = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        bucket = trend[day]
        available = bucket["available"]
        values = bucket["values"]
        engagement_rate = (
            round(bucket["engagement_numerator"] * 100 / bucket["engagement_denominator"], 2)
            if "engagement_rate" in available and bucket["engagement_denominator"]
            else (0.0 if "engagement_rate" in available else None)
        )
        daily.append({
            "date": day.isoformat(),
            "label": day.strftime("%b %d"),
            "views": values["views"] if "views" in available else None,
            "likes": values["likes"] if "likes" in available else None,
            "comments": values["comments"] if "comments" in available else None,
            "shares": values["shares"] if "shares" in available else None,
            "watch_time_seconds": values["watch_time_seconds"] if "watch_time_seconds" in available else None,
            "engagement_rate": engagement_rate,
            "net_followers": values["net_followers"] if "net_followers" in available else None,
            "net_subscribers": values["net_subscribers"] if "net_subscribers" in available else None,
            "metric_availability": {
                field: field in available
                for field in (
                    "views", "net_followers", "net_subscribers",
                    "engagement_rate", "watch_time_seconds",
                )
            },
        })
    sources = {"live" if account.is_connected else "demo" for account in accounts}
    if public_youtube["creators"]:
        sources.add("youtube_public")
    nonzero = [item for item in daily if item["views"] is not None and item["views"] > 0]
    insights = []
    if nonzero:
        best = max(nonzero, key=lambda item: item["views"])
        insights.append({"kind": "top_day", "label": f"Highest-view day: {best['label']}", "value": best["views"]})
        values = [item["views"] for item in daily]
        if values[0] is not None and values[-1] is not None and values[0] > 0:
            change = round((values[-1] - values[0]) * 100 / values[0], 2)
            insights.append({"kind": "views_change", "label": "Change from first to last day in range", "value_percent": change})
    return {
        "days": daily,
        "insights": insights,
        "platform": platform,
        "public_youtube": public_youtube,
        "data_source": "mixed" if len(sources) > 1 else next(iter(sources), "none"),
        "is_demo": bool(sources) and sources == {"demo"},
        "metric_availability": {
            field: any(item["metric_availability"][field] for item in daily)
            for field in ("views", "net_followers", "net_subscribers", "engagement_rate", "watch_time_seconds")
        },
    }


@router.get("/hashtags")
def hashtag_analysis(
    platform: str | None = Query(default=None, max_length=30),
    mode: Literal["live", "demo"] = Query(default="live"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Extract hashtags from stored posts and public YouTube metadata.

    Beyond raw usage counts this returns per-hashtag engagement lift (average
    engagement rate of posts carrying the tag) and top co-occurrence pairs.
    Unavailable engagement inputs are simply omitted, never estimated.
    """
    profile = _profile_for_mode(db, user, mode)
    counts = defaultdict(int)
    sources = set()

    tag_engagement: dict[str, list[float]] = defaultdict(list)
    co_occurrence: defaultdict[tuple[str, str], int] = defaultdict(int)

    def _register_tags(post: ContentPost, engagement: float | None) -> set[str]:
        tags = {
            tag.lower()
            for tag in re.findall(
                r"(?<!\w)#([A-Za-z0-9_]{2,50})", post.title or ""
            )
        }
        for tag in tags:
            counts[tag] += 1
            if engagement is not None:
                tag_engagement[tag].append(engagement)
        ordered = sorted(tags)
        for index, first in enumerate(ordered):
            for second in ordered[index + 1:]:
                co_occurrence[(first, second)] += 1
        return tags

    if profile is not None:
        rows = _content_rows(db, _accounts(db, profile.id, platform, mode))
        account_ids = [account.id for _, account in rows]

        latest_metrics: dict[int, ContentMetric] = {}
        if account_ids:
            for metric in (
                db.query(ContentMetric)
                .filter(ContentMetric.content_post_id.in_([post.id for post, _ in rows]))
                .all()
            ):
                current = latest_metrics.get(metric.content_post_id)
                if current is None or metric.recorded_on > current.recorded_on:
                    latest_metrics[metric.content_post_id] = metric

        for post, account in rows:
            metric = latest_metrics.get(post.id)
            engagement = None

            if metric is not None:
                available = set(metric.metrics_available or [])
                denominator_field = next(
                    (
                        field for field in ("views", "reach", "impressions")
                        if field in available and int(getattr(metric, field) or 0) > 0
                    ),
                    None,
                ) or next(
                    (field for field in ("views", "reach", "impressions") if field in available),
                    None,
                )
                interactions = [
                    field for field in ("likes", "comments", "shares", "saves")
                    if field in available
                ]
                if denominator_field is not None and interactions:
                    denominator = int(getattr(metric, denominator_field) or 0)
                    numerator = sum(int(getattr(metric, field) or 0) for field in interactions)
                    engagement = (
                        round(numerator * 100 / denominator, 2)
                        if denominator > 0
                        else 0.0
                    )

            if _register_tags(post, engagement):
                sources.add("live" if account.is_connected else "demo")

    public_youtube = public_youtube_content_analytics(
        db, user, platform, mode
    )
    for item in public_youtube["hashtags"]:
        counts[item["tag"]] += item["content_count"]
    if public_youtube["creator_count"]:
        sources.add("youtube_public")

    performance = [
        {
            "tag": tag,
            "content_count": counts[tag],
            "avg_engagement": round(sum(rates) / len(rates), 2),
            "engagement_samples": len(rates),
        }
        for tag, rates in tag_engagement.items()
    ]
    performance.sort(
        key=lambda item: (-item["avg_engagement"], -item["content_count"], item["tag"])
    )

    pairs = [
        {"tags": list(pair), "count": count}
        for pair, count in co_occurrence.items()
    ]
    pairs.sort(key=lambda item: (-item["count"], item["tags"]))

    return {
        "hashtags": [
            {"tag": tag, "content_count": count}
            for tag, count in sorted(
                counts.items(), key=lambda pair: (-pair[1], pair[0])
            )
        ],
        "performance": performance[:10],
        "co_occurrence": pairs[:8],
        "data_source": (
            "mixed" if len(sources) > 1 else next(iter(sources), "none")
        ),
        "public_youtube": {
            "creator_count": public_youtube["creator_count"],
            "hashtags": public_youtube["hashtags"],
            "source": public_youtube["source"],
        },
        "note": (
            "Hashtags are counted once per stored content item. Engagement "
            "lift uses the stored engagement rate of posts carrying each tag; "
            "public YouTube analysis uses tracked video titles and descriptions."
        ),
    }


@router.get("/forecast")
def reach_forecast(
    days: int = Query(default=30, ge=7, le=90),
    horizon: int = Query(default=14, ge=1, le=30),
    platform: str | None = Query(default=None, max_length=30),
    mode: Literal["live", "demo"] = Query(default="live"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Deterministic reach/views forecast with a widening confidence band.

    A least-squares linear trend is fitted to the days that actually have
    stored views data. No randomness is involved, so repeated calls with the
    same inputs return identical forecasts. Fewer than five days with data
    yields ``available: false`` instead of an invented trend.
    """
    profile = _profile_for_mode(db, user, mode)

    observations: dict[date, int] = {}

    if profile is not None:
        accounts = _accounts(db, profile.id, platform, mode)
        account_ids = _account_ids(accounts)
        post_ids = [post.id for post, _ in _content_rows(db, accounts)]

        if post_ids:
            rows = (
                db.query(ContentMetric)
                .filter(ContentMetric.content_post_id.in_(post_ids))
                .filter(ContentMetric.recorded_on >= _date_window(days))
                .all()
            )
            for row in rows:
                if "views" not in (row.metrics_available or []):
                    continue
                observations[row.recorded_on] = (
                    observations.get(row.recorded_on, 0) + int(row.views or 0)
                )

    series = sorted(observations.items())

    if len(series) < 5:
        return {
            "available": False,
            "metric": "views",
            "history": [],
            "forecast": [],
            "confidence": None,
            "data_points": len(series),
            "note": (
                "At least five days of stored views data are required before "
                "a trend forecast can be produced. Sync a connected platform "
                "and let daily metrics accumulate."
            ),
        }

    values = [float(value) for _, value in series]
    count = len(values)
    index_mean = (count - 1) / 2
    value_mean = sum(values) / count

    variance = sum((index - index_mean) ** 2 for index in range(count))
    covariance = sum(
        (index - index_mean) * (value - value_mean)
        for index, value in enumerate(values)
    )

    slope = covariance / variance if variance else 0.0
    intercept = value_mean - slope * index_mean

    residuals = [
        value - (intercept + slope * index)
        for index, value in enumerate(values)
    ]
    residual_sigma = (
        sum(residual ** 2 for residual in residuals) / count
    ) ** 0.5

    # ~80% two-sided normal interval, widened with sqrt of the step so
    # uncertainty grows the further the forecast extends.
    band_multiplier = 1.2816

    last_day = series[-1][0]
    forecast = []
    for step in range(1, horizon + 1):
        predicted = max(0.0, intercept + slope * (count - 1 + step))
        band = band_multiplier * residual_sigma * (step ** 0.5)
        forecast.append({
            "date": (last_day + timedelta(days=step)).isoformat(),
            "label": (last_day + timedelta(days=step)).strftime("%b %d"),
            "predicted": round(predicted, 2),
            "lower": round(max(0.0, predicted - band), 2),
            "upper": round(predicted + band, 2),
        })

    return {
        "available": True,
        "metric": "views",
        "history": [
            {"date": day.isoformat(), "label": day.strftime("%b %d"), "views": value}
            for day, value in series
        ],
        "forecast": forecast,
        "confidence": "80%",
        "data_points": count,
        "trend": (
            "rising" if slope > 0.01 else "declining" if slope < -0.01 else "stable"
        ),
        "note": (
            "Deterministic linear trend fitted to stored daily views "
            f"({count} days of data). The shaded band widens with horizon "
            "distance and is not a guarantee of future performance."
        ),
    }
