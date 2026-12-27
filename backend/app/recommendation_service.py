"""Deterministic recommendation engine for creator workspaces.

Every suggestion is derived from records the creator already owns: published-post
engagement, audience active-hours, follower growth and hashtag performance.
Nothing is invented: when an input is missing the recommendation reports
``available: false`` instead of fabricating a value.
"""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models import (
    AccountMetric,
    AudienceInsight,
    ContentMetric,
    ContentPost,
    CreatorProfile,
    SocialAccount,
)

HASHTAG_PATTERN = re.compile(r"#\w+")
TOP_SLOTS = 3
LOW_ENGAGEMENT_THRESHOLD = 2.0
_DENOMINATOR_FIELDS = ("views", "reach", "impressions")
_INTERACTION_FIELDS = ("likes", "comments", "shares", "saves")


def _metric_engagement_rate(metric: ContentMetric) -> float | None:
    """Engagement rate following the analytics-router convention.

    A rate exists when the row reports a usable denominator (views, reach or
    impressions) and at least one interaction field in ``metrics_available``.
    The stored ``engagement_rate`` column is used when present, otherwise the
    rate is recomputed from the row's fields.
    """
    available = set(metric.metrics_available or [])

    denominator_field = next(
        (
            field for field in _DENOMINATOR_FIELDS
            if field in available and int(getattr(metric, field) or 0) > 0
        ),
        None,
    ) or next(
        (field for field in _DENOMINATOR_FIELDS if field in available),
        None,
    )

    interactions = [
        field for field in _INTERACTION_FIELDS if field in available
    ]

    if denominator_field is None or not interactions:
        return None

    stored = metric.engagement_rate

    if stored:
        return float(stored)

    numerator = sum(int(getattr(metric, field) or 0) for field in interactions)
    denominator = int(getattr(metric, denominator_field) or 0)

    if denominator <= 0:
        return 0.0

    return round(numerator * 100 / denominator, 2)


def _profile_accounts(db: Session, profile_id: int) -> list[SocialAccount]:
    return (
        db.query(SocialAccount)
        .filter(SocialAccount.creator_profile_id == profile_id)
        .all()
    )


def _latest_metrics(db: Session, account_ids: list[int]) -> dict[int, ContentMetric]:
    """Latest recorded metric per post for the given accounts."""
    if not account_ids:
        return {}

    rows = (
        db.query(ContentMetric)
        .join(ContentPost, ContentMetric.content_post_id == ContentPost.id)
        .filter(ContentPost.social_account_id.in_(account_ids))
        .all()
    )

    latest: dict[int, ContentMetric] = {}

    for row in rows:
        current = latest.get(row.content_post_id)
        if current is None or row.recorded_on > current.recorded_on:
            latest[row.content_post_id] = row

    return latest


def _hour_label(hour: int) -> str:
    return f"{hour:02d}:00"


def best_posting_times(
    db: Session,
    profile: CreatorProfile,
) -> dict:
    """Top posting hours from real published-post engagement.

    Prefers engagement data from the creator's own posts; falls back to the
    audience active-hours signal when posts lack published timestamps or
    engagement metrics.
    """
    accounts = _profile_accounts(db, profile.id)
    account_ids = [account.id for account in accounts]

    per_hour_engagement: dict[int, list[float]] = defaultdict(list)
    posts_with_timestamps = 0

    if account_ids:
        posts = (
            db.query(ContentPost)
            .filter(ContentPost.social_account_id.in_(account_ids))
            .filter(ContentPost.published_at.is_not(None))
            .all()
        )

        latest = _latest_metrics(db, account_ids)

        for post in posts:
            metric = latest.get(post.id)

            if metric is None:
                continue

            rate = _metric_engagement_rate(metric)

            if rate is None:
                continue

            published = post.published_at

            if isinstance(published, datetime):
                hour = published.hour
            else:
                continue

            posts_with_timestamps += 1
            per_hour_engagement[hour].append(rate)

    if per_hour_engagement:
        scored = [
            {
                "hour": _hour_label(hour),
                "score": round(sum(rates) / len(rates), 2),
                "samples": len(rates),
            }
            for hour, rates in per_hour_engagement.items()
        ]

        scored.sort(key=lambda item: (-item["score"], -item["samples"], item["hour"]))

        return {
            "available": True,
            "source": "post_engagement",
            "slots": scored[:TOP_SLOTS],
            "note": (
                "Ranked by the average engagement rate of your own posts "
                "published in each hour (UTC)."
            ),
        }

    # Fallback: audience active-hours intensity, when the provider reported it.
    if account_ids:
        insights = (
            db.query(AudienceInsight)
            .filter(AudienceInsight.social_account_id.in_(account_ids))
            .all()
        )

        intensity: dict[int, float] = defaultdict(float)

        for insight in insights:
            for raw_hour, value in (insight.active_hours or {}).items():
                try:
                    hour = int(raw_hour)
                except (TypeError, ValueError):
                    continue

                if 0 <= hour <= 23:
                    intensity[hour] += float(value or 0.0)

        if intensity:
            scored = [
                {
                    "hour": _hour_label(hour),
                    "score": None,
                    "samples": 1,
                    "intensity": round(value, 2),
                }
                for hour, value in intensity.items()
            ]

            scored.sort(
                key=lambda item: (-item["intensity"], item["hour"]),
            )

            return {
                "available": True,
                "source": "audience_active_hours",
                "slots": scored[:TOP_SLOTS],
                "note": (
                    "Based on when your audience is most active, from provider-"
                    "reported audience data. Publish more posts to unlock "
                    "engagement-based timing."
                ),
            }

    return {
        "available": False,
        "source": None,
        "slots": [],
        "note": (
            "No published-post engagement or audience active-hour data yet. "
            "Connect a platform, sync it, and publish posts to unlock timing "
            "recommendations."
        ),
    }


def topic_suggestions(db: Session, profile: CreatorProfile) -> dict:
    """Hashtag/topic performance derived from the creator's own post titles."""
    accounts = _profile_accounts(db, profile.id)
    account_ids = [account.id for account in accounts]

    if not account_ids:
        return {"available": False, "topics": [], "note": "No connected platforms yet."}

    posts = (
        db.query(ContentPost)
        .filter(ContentPost.social_account_id.in_(account_ids))
        .all()
    )

    latest = _latest_metrics(db, account_ids)

    per_tag_engagement: dict[str, list[float]] = defaultdict(list)
    posts_with_engagement = 0

    for post in posts:
        metric = latest.get(post.id)

        if metric is None:
            continue

        rate = _metric_engagement_rate(metric)

        if rate is None:
            continue

        tags = set(match.group(0).lower() for match in HASHTAG_PATTERN.finditer(post.title or ""))

        if not tags:
            continue

        posts_with_engagement += 1

        for tag in tags:
            per_tag_engagement[tag].append(rate)

    if not per_tag_engagement:
        return {
            "available": False,
            "topics": [],
            "note": (
                "No hashtag-bearing posts with engagement metrics yet. Add "
                "hashtags to titles and sync to unlock topic performance."
            ),
        }

    scored = [
        {
            "tag": tag,
            "avg_engagement": round(sum(rates) / len(rates), 2),
            "samples": len(rates),
        }
        for tag, rates in per_tag_engagement.items()
    ]

    scored.sort(
        key=lambda item: (-item["avg_engagement"], -item["samples"], item["tag"]),
    )

    return {
        "available": True,
        "topics": scored[:TOP_SLOTS],
        "posts_analyzed": posts_with_engagement,
        "note": "Average engagement rate across your posts using each hashtag.",
    }


def growth_strategies(db: Session, profile: CreatorProfile) -> list[dict]:
    """Deterministic, data-grounded growth cards. Never fabricated."""
    accounts = _profile_accounts(db, profile.id)
    account_ids = [account.id for account in accounts]
    cards: list[dict] = []

    if not account_ids:
        cards.append({
            "title": "Connect your first platform",
            "why": "No connected accounts are sending data into this workspace yet.",
            "action": "Open Connected accounts and link a platform, then run Sync.",
            "priority": "high",
        })
        return cards

    today = date.today()
    thirty_days_ago = today - timedelta(days=30)

    # Follower trend from provider-reported daily deltas.
    growth_rows = (
        db.query(AccountMetric)
        .filter(AccountMetric.social_account_id.in_(account_ids))
        .filter(AccountMetric.recorded_on >= thirty_days_ago)
        .all()
    )

    if growth_rows:
        gained = sum(row.followers_gained or 0 for row in growth_rows)
        lost = sum(row.followers_lost or 0 for row in growth_rows)

        if lost > gained:
            cards.append({
                "title": "Address follower churn",
                "why": (
                    f"Over the last 30 days your accounts lost {lost} followers "
                    f"and gained {gained}."
                ),
                "action": (
                    "Review your three least-engaging recent posts and adjust "
                    "the format before publishing new content."
                ),
                "priority": "high",
            })
        elif gained > 0:
            cards.append({
                "title": "Double down on what is growing",
                "why": f"Net follower growth of {gained - lost} in the last 30 days.",
                "action": (
                    "Identify your top-engaging post format from Content "
                    "analytics and repeat it this week."
                ),
                "priority": "medium",
            })
    else:
        cards.append({
            "title": "Sync daily metrics",
            "why": "No provider-reported daily follower data is stored yet.",
            "action": "Run Sync on your connected accounts to import daily growth.",
            "priority": "medium",
        })

    # Engagement level across recent posts.
    latest = _latest_metrics(db, account_ids)
    engagement_rates = [
        rate
        for rate in (
            _metric_engagement_rate(metric)
            for metric in latest.values()
        )
        if rate is not None
    ]

    if engagement_rates:
        average = sum(engagement_rates) / len(engagement_rates)

        if average < LOW_ENGAGEMENT_THRESHOLD:
            cards.append({
                "title": "Lift engagement above the baseline",
                "why": (
                    f"Average engagement rate is {average:.1f}% across your "
                    "recent posts."
                ),
                "action": (
                    "Add a question or save-worthy summary to your next three "
                    "captions and compare engagement after a week."
                ),
                "priority": "high",
            })

    # Publishing consistency: last 30 days vs the previous 30 days.
    posts = (
        db.query(ContentPost)
        .filter(ContentPost.social_account_id.in_(account_ids))
        .filter(ContentPost.published_at.is_not(None))
        .all()
    )

    previous_window_start = today - timedelta(days=60)

    recent = sum(
        1
        for post in posts
        if post.published_at.date() >= thirty_days_ago
    )
    previous = sum(
        1
        for post in posts
        if previous_window_start <= post.published_at.date() < thirty_days_ago
    )

    if posts and previous > 0 and recent < previous / 2:
        cards.append({
            "title": "Restore publishing consistency",
            "why": (
                f"You published {recent} posts in the last 30 days versus "
                f"{previous} in the previous 30."
            ),
            "action": (
                "Schedule at least one extra post per week; a consistent "
                "cadence is the strongest predictor of follower retention."
            ),
            "priority": "medium",
        })

    # Audience insight coverage.
    audience_rows = (
        db.query(AudienceInsight)
        .filter(AudienceInsight.social_account_id.in_(account_ids))
        .count()
    )

    if audience_rows == 0:
        cards.append({
            "title": "Unlock audience insights",
            "why": "No audience demographics or active-hour data is stored yet.",
            "action": (
                "Sync a connected provider that reports audience analytics "
                "(YouTube Analytics, Instagram Insights) to populate this."
            ),
            "priority": "medium",
        })

    if not cards:
        cards.append({
            "title": "Keep the current momentum",
            "why": (
                "Follower growth is non-negative, engagement is healthy and "
                "your publishing cadence is steady."
            ),
            "action": (
                "Check the Recommendations page after your next sync for "
                "fresh, data-based suggestions."
            ),
            "priority": "low",
        })

    return cards


def build_recommendations(db: Session, profile: CreatorProfile) -> dict:
    posting_times = best_posting_times(db, profile)
    topics = topic_suggestions(db, profile)
    strategies = growth_strategies(db, profile)

    accounts = _profile_accounts(db, profile.id)
    account_ids = [account.id for account in accounts]

    post_count = 0
    if account_ids:
        post_count = (
            db.query(ContentPost)
            .filter(ContentPost.social_account_id.in_(account_ids))
            .count()
        )

    audience_rows = 0
    if account_ids:
        audience_rows = (
            db.query(AudienceInsight)
            .filter(AudienceInsight.social_account_id.in_(account_ids))
            .count()
        )

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "posting_times": posting_times,
        "topics": topics,
        "strategies": strategies,
        "data_coverage": {
            "connected_accounts": len(accounts),
            "posts": post_count,
            "audience_days": audience_rows,
        },
    }
