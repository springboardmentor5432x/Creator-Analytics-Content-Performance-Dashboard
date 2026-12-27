from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_permissions
from app.models import AccountMetric, ContentMetric, ContentPost, ContentSnapshot, CreatorProfile, RevenueRecord, SocialAccount, User

router = APIRouter(prefix="/dashboard", tags=["Creator dashboard"])


def get_profile(db: Session, user: User) -> CreatorProfile | None:
    # The current dashboard is the creator dashboard from Milestone 1.
    # Agency/team/admin users must not accidentally see stale creator data
    # if an account's role was changed after it already had a CreatorProfile.
    if user.role != "creator":
        return None
    return db.query(CreatorProfile).filter(CreatorProfile.user_id == user.id).first()


def _dashboard_accounts(db: Session, profile_id: int) -> list[SocialAccount]:
    accounts = db.query(SocialAccount).filter(
        SocialAccount.creator_profile_id == profile_id,
        ~SocialAccount.platform.ilike("tiktok"),
    ).all()
    connected = [a for a in accounts if a.is_connected]
    if connected:
        return connected
    # Preserve seeded demo accounts (never synced, is_connected=False);
    # exclude disconnected live accounts (last_synced_at is not None).
    return [a for a in accounts if a.last_synced_at is None]


def profile_metrics_query(db: Session, profile_id: int, account_ids: list[int] | None = None):
    query = (
        db.query(ContentMetric)
        .join(ContentPost, ContentMetric.content_post_id == ContentPost.id)
        .join(SocialAccount, ContentPost.social_account_id == SocialAccount.id)
        .filter(
            SocialAccount.creator_profile_id == profile_id,
            ~SocialAccount.platform.ilike("tiktok"),
        )
    )
    if account_ids is not None:
        if not account_ids:
            return query.filter(SocialAccount.id == -1)
        query = query.filter(SocialAccount.id.in_(account_ids))
    return query


def money(value: Decimal | int | float) -> float:
    return round(float(value or 0), 2)


ALL_CONTENT_METRICS = (
    "views", "likes", "comments", "shares", "saves",
    "watch_time_seconds", "reach", "impressions",
)


def _available(metric: ContentMetric) -> set[str]:
    """Legacy rows predate metric availability; treat those as fully populated."""
    return set(metric.metrics_available or ALL_CONTENT_METRICS)


def _data_source(accounts: list[SocialAccount]) -> str:
    if not accounts:
        return "none"
    connected = [account.is_connected for account in accounts]
    if all(connected):
        return "live"
    if not any(connected):
        return "demo"
    return "mixed"


def _current_snapshot_metrics(db: Session, profile_id: int) -> tuple[dict, dict, dict]:
    totals = {
        "views": 0,
        "interactions": 0,
        "views_available": False,
        "interactions_available": False,
    }
    by_account: dict[int, dict] = {}
    by_post: dict[int, dict] = {}
    rows = (
        db.query(ContentSnapshot, ContentPost.social_account_id)
        .join(ContentPost, ContentSnapshot.content_post_id == ContentPost.id)
        .join(SocialAccount, ContentPost.social_account_id == SocialAccount.id)
        .filter(
            SocialAccount.creator_profile_id == profile_id,
            ~SocialAccount.platform.ilike("tiktok"),
        )
        .all()
    )
    for snapshot, account_id in rows:
        available = set(snapshot.metrics_available or [])
        current = {
            "views": 0,
            "interactions": 0,
            "views_available": False,
            "interactions_available": False,
        }
        if "views" in available:
            current["views"] = snapshot.latest_views
            current["views_available"] = True
        interaction_fields = available & {"likes", "comments", "shares", "saves"}
        if interaction_fields:
            current["interactions"] = sum(
                getattr(snapshot, f"latest_{field}") for field in interaction_fields
            )
            current["interactions_available"] = True
        for field in ("views", "interactions"):
            totals[field] += current[field]
            totals[f"{field}_available"] |= current[f"{field}_available"]
        account_current = by_account.setdefault(account_id, {
            "views": 0,
            "interactions": 0,
            "views_available": False,
            "interactions_available": False,
        })
        for field in ("views", "interactions"):
            account_current[field] += current[field]
            account_current[f"{field}_available"] |= current[f"{field}_available"]
        by_post[snapshot.content_post_id] = current
    return totals, by_account, by_post


@router.get("/summary")
def summary(
    days: int = Query(default=7, ge=7, le=90),
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions("dashboard:read", "analytics:read")),
):
    profile = get_profile(db, user)
    if profile is None:
        return {
            "followers": 0,
            "views_7d": 0,
            "views_period": 0,
            "selected_days": days,
            "total_engagements": 0,
            "engagement_rate": 0,
            "engagement_rate_period": 0,
            "revenue_mtd": 0,
            "revenue_by_currency": [],
            "posts_count": 0,
            "platforms_count": 0,
            "demo_data": False,
            "data_source": "none",
            "data_status": "no_creator_profile_for_role",
            "current_views": 0,
            "current_interactions": 0,
            "metric_availability": {
                "views": False,
                "engagement_rate": False,
                "total_engagements": False,
                "followers": False,
                "current_views": False,
                "current_interactions": False,
            },
        }

    accounts = _dashboard_accounts(db, profile.id)
    account_ids = [a.id for a in accounts]
    snapshot_totals, _, _ = _current_snapshot_metrics(db, profile.id)
    today = date.today()
    start = today - timedelta(days=days - 1)
    rows = (
        profile_metrics_query(db, profile.id, account_ids)
        .filter(ContentMetric.recorded_on >= start, ContentMetric.recorded_on <= today)
        .all()
    )
    last_week_rows = [row for row in rows if row.recorded_on >= today - timedelta(days=6)]
    view_rows = [row for row in rows if "views" in _available(row)]
    week_view_rows = [row for row in last_week_rows if "views" in _available(row)]
    interaction_fields = ("likes", "comments", "shares", "saves")
    engagement_rows = [row for row in rows if set(interaction_fields) & _available(row)]
    week_engagement_rows = [row for row in last_week_rows if set(interaction_fields) & _available(row)]
    total_engagements = sum(
        int(getattr(row, field) or 0)
        for row in engagement_rows
        for field in interaction_fields
        if field in _available(row)
    )
    rates = [row.engagement_rate for row in engagement_rows]
    week_rates = [row.engagement_rate for row in week_engagement_rows]
    posts_count = db.query(ContentPost).join(SocialAccount).filter(
        SocialAccount.creator_profile_id == profile.id,
        SocialAccount.id.in_(account_ids) if account_ids else SocialAccount.id == -1,
        ~SocialAccount.platform.ilike("tiktok"),
    ).count()
    month_start = date.today().replace(day=1)
    revenue = db.query(RevenueRecord).filter(RevenueRecord.creator_profile_id == profile.id, RevenueRecord.recorded_on >= month_start).all()
    revenue_by_currency: dict[str, Decimal] = defaultdict(Decimal)
    for record in revenue:
        revenue_by_currency[record.currency] += record.amount
    source = _data_source(accounts)
    single_currency_total = (
        money(next(iter(revenue_by_currency.values())))
        if len(revenue_by_currency) == 1
        else (0 if not revenue_by_currency else None)
    )
    return {
        "followers": sum(account.followers_count for account in accounts),
        "views_7d": sum(row.views for row in week_view_rows),
        "views_period": sum(row.views for row in view_rows),
        "selected_days": days,
        "total_engagements": total_engagements,
        "engagement_rate": round(sum(week_rates) / len(week_rates), 2) if week_rates else 0,
        "engagement_rate_period": round(sum(rates) / len(rates), 2) if rates else 0,
        # Currency totals are kept separate. A single scalar is only returned
        # when the Creator has recorded exactly one currency.
        "revenue_mtd": single_currency_total,
        "revenue_by_currency": [
            {"currency": currency, "amount": money(amount)}
            for currency, amount in sorted(revenue_by_currency.items())
        ],
        "posts_count": posts_count,
        "platforms_count": len(accounts),
        "demo_data": source == "demo",
        "data_source": source,
        "data_status": "ok" if accounts else "no_connected_accounts",
        "current_views": snapshot_totals["views"],
        "current_interactions": snapshot_totals["interactions"],
        "metric_availability": {
            "views": bool(view_rows),
            "engagement_rate": bool(engagement_rows),
            "total_engagements": bool(engagement_rows),
            "followers": bool(accounts),
            "current_views": snapshot_totals["views_available"],
            "current_interactions": snapshot_totals["interactions_available"],
        },
    }


@router.get("/trends")
def trends(
    days: int = Query(default=7, ge=7, le=90),
    platform: str | None = Query(default=None, max_length=30),
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions("dashboard:read", "analytics:read")),
):
    profile = get_profile(db, user)
    if profile is None:
        return {
            "days": [],
            "data_source": "none",
            "time_series_points": 0,
            "has_time_series": False,
            "metric_availability": {"views": False, "engagement_rate": False, "likes": False, "comments": False, "shares": False, "reach": False},
        }
    accounts = _dashboard_accounts(db, profile.id)
    if platform and platform.strip():
        target = platform.strip().lower()
        accounts = [a for a in accounts if (a.platform or "").lower() == target]
    account_ids = [a.id for a in accounts]
    today = date.today()
    start = today - timedelta(days=days - 1)
    rows = (
        profile_metrics_query(db, profile.id, account_ids)
        .filter(ContentMetric.recorded_on >= start, ContentMetric.recorded_on <= today)
        .all()
    )
    interaction_fields = {"likes", "comments", "shares", "saves"}
    totals: dict[date, dict[str, object]] = defaultdict(
        lambda: {
            "views": 0,
            "likes": 0,
            "comments": 0,
            "shares": 0,
            "reach": 0,
            "eng_num": 0,
            "eng_den": 0,
            "eng_rates": [],
            "available": set(),
        }
    )
    for row in rows:
        available = _available(row)
        bucket = totals[row.recorded_on]
        bucket["available"].update(available)
        for field in ("views", "likes", "comments", "shares", "reach"):
            if field in available:
                bucket[field] = int(bucket[field]) + int(getattr(row, field) or 0)
        present_interactions = interaction_fields & available
        if present_interactions:
            bucket["available"].add("engagement_rate")
            bucket["eng_rates"].append(float(row.engagement_rate or 0))
            denom = int(row.views or 0) or int(row.reach or 0) or int(row.impressions or 0)
            if denom > 0:
                bucket["eng_den"] = int(bucket["eng_den"]) + denom
                bucket["eng_num"] = int(bucket["eng_num"]) + sum(
                    int(getattr(row, f) or 0) for f in present_interactions
                )

    if account_ids:
        acct_rows = (
            db.query(AccountMetric)
            .filter(
                AccountMetric.social_account_id.in_(account_ids),
                AccountMetric.recorded_on >= start,
                AccountMetric.recorded_on <= today,
            )
            .all()
        )
        for row in acct_rows:
            if row.source not in ("linkedin_member_creator_daily_analytics", "youtube_analytics_api"):
                continue
            available = set(row.metrics_available or [])
            bucket = totals[row.recorded_on]
            if "views" in available or "impressions" in available:
                bucket["views"] = int(bucket["views"]) + int(row.views or 0)
                bucket["available"].add("views")
            for src_key, dst_key in (("reactions", "likes"), ("likes", "likes"), ("comments", "comments"), ("reshares", "shares"), ("shares", "shares")):
                if src_key in available:
                    bucket[dst_key] = int(bucket[dst_key]) + int(getattr(row, dst_key) or 0)
                    bucket["available"].add(dst_key)
            if ("views" in available or "impressions" in available) and int(row.views or 0) > 0 and ({"reactions", "likes", "comments", "reshares", "shares"} & available):
                bucket["available"].add("engagement_rate")
                bucket["eng_den"] = int(bucket["eng_den"]) + int(row.views or 0)
                bucket["eng_num"] = int(bucket["eng_num"]) + int(row.likes or 0) + int(row.comments or 0) + int(row.shares or 0)

    result = []
    time_series_points = 0
    for offset in range(days):
        day = start + timedelta(days=offset)
        bucket = totals.get(day)
        if not bucket or not bucket["available"]:
            result.append({
                "date": day.isoformat(),
                "label": day.strftime("%b %d"),
                "views": None,
                "likes": None,
                "comments": None,
                "shares": None,
                "reach": None,
                "engagement_rate": None,
            })
            continue
        avail = bucket["available"]
        has_views = "views" in avail
        has_eng = "engagement_rate" in avail
        if has_views or has_eng:
            time_series_points += 1
        eng_val = None
        if has_eng:
            if int(bucket["eng_den"]) > 0:
                eng_val = round(int(bucket["eng_num"]) * 100 / int(bucket["eng_den"]), 2)
            elif bucket["eng_rates"]:
                eng_val = round(sum(bucket["eng_rates"]) / len(bucket["eng_rates"]), 2)
            else:
                eng_val = 0.0
        result.append({
            "date": day.isoformat(),
            "label": day.strftime("%b %d"),
            "views": int(bucket["views"]) if has_views else None,
            "likes": int(bucket["likes"]) if "likes" in avail else None,
            "comments": int(bucket["comments"]) if "comments" in avail else None,
            "shares": int(bucket["shares"]) if "shares" in avail else None,
            "reach": int(bucket["reach"]) if "reach" in avail else None,
            "engagement_rate": eng_val,
        })
    all_avail = set()
    for bucket in totals.values():
        all_avail.update(bucket["available"])
    return {
        "days": result,
        "data_source": _data_source(accounts),
        "time_series_points": time_series_points,
        "has_time_series": time_series_points >= 2,
        "metric_availability": {
            "views": "views" in all_avail,
            "engagement_rate": "engagement_rate" in all_avail,
            "likes": "likes" in all_avail,
            "comments": "comments" in all_avail,
            "shares": "shares" in all_avail,
            "reach": "reach" in all_avail,
        },
    }


@router.get("/platforms")
def platforms(
    days: int = Query(default=7, ge=7, le=90),
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions("dashboard:read", "analytics:read")),
):
    profile = get_profile(db, user)
    if profile is None:
        return {"platforms": [], "data_source": "none", "metric_availability": {"views": False, "followers": False}}
    accounts = _dashboard_accounts(db, profile.id)
    account_ids = [a.id for a in accounts]
    _, snapshots_by_account, _ = _current_snapshot_metrics(db, profile.id)
    today = date.today()
    start = today - timedelta(days=days - 1)
    week_start = today - timedelta(days=6)
    rows = (
        db.query(
            ContentMetric.views,
            ContentMetric.metrics_available,
            ContentPost.social_account_id,
            ContentMetric.recorded_on,
        )
        .join(ContentPost, ContentMetric.content_post_id == ContentPost.id)
        .join(SocialAccount, ContentPost.social_account_id == SocialAccount.id)
        .filter(
            SocialAccount.creator_profile_id == profile.id,
            SocialAccount.id.in_(account_ids) if account_ids else SocialAccount.id == -1,
            ~SocialAccount.platform.ilike("tiktok"),
            ContentMetric.recorded_on >= start,
            ContentMetric.recorded_on <= today,
        )
        .all()
    )
    views_by_account: dict[int, int] = defaultdict(int)
    week_views_by_account: dict[int, int] = defaultdict(int)
    views_seen: set[int] = set()
    week_views_seen: set[int] = set()
    for views, metrics_available, account_id, recorded_on in rows:
        if "views" in set(metrics_available or ALL_CONTENT_METRICS):
            views_by_account[account_id] += views
            views_seen.add(account_id)
            if recorded_on >= week_start:
                week_views_by_account[account_id] += views
                week_views_seen.add(account_id)
    output = []
    for account in accounts:
        current = snapshots_by_account.get(account.id, {})
        output.append({
            "platform": account.platform,
            "handle": account.handle,
            "followers": account.followers_count,
            "views_7d": week_views_by_account[account.id],
            "views_period": views_by_account[account.id],
            "current_views": current.get("views", 0),
            "current_interactions": current.get("interactions", 0),
            "selected_days": days,
            "connected": account.is_connected,
            "data_source": "live" if account.is_connected else "demo",
            "last_synced_at": account.last_synced_at.isoformat() if account.last_synced_at else None,
            "metric_availability": {
                "views": account.id in views_seen,
                "views_7d": account.id in week_views_seen,
                "followers": True,
                "current_views": current.get("views_available", False),
                "current_interactions": current.get("interactions_available", False),
            },
        })
    output.sort(key=lambda row: row["views_period"], reverse=True)
    return {
        "platforms": output,
        "data_source": _data_source(accounts),
        "metric_availability": {"views": bool(views_seen), "followers": bool(accounts)},
    }


@router.get("/top-content")
def top_content(
    limit: int = Query(default=5, ge=1, le=20),
    days: int = Query(default=7, ge=7, le=90),
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions("dashboard:read", "analytics:read")),
):
    profile = get_profile(db, user)
    if profile is None:
        return {"posts": [], "data_source": "none", "metric_availability": {"views": False, "engagement_rate": False}}
    accounts = _dashboard_accounts(db, profile.id)
    account_ids = [a.id for a in accounts]
    today = date.today()
    start = today - timedelta(days=days - 1)
    week_start = today - timedelta(days=6)
    metrics = (
        profile_metrics_query(db, profile.id, account_ids)
        .filter(ContentMetric.recorded_on >= start, ContentMetric.recorded_on <= today)
        .all()
    )
    interaction_fields = {"likes", "comments", "shares", "saves"}
    views_by_post: dict[int, int] = defaultdict(int)
    week_views_by_post: dict[int, int] = defaultdict(int)
    engagement_by_post: dict[int, list[float]] = defaultdict(list)
    views_seen: set[int] = set()
    week_views_seen: set[int] = set()
    engagement_seen: set[int] = set()
    for metric in metrics:
        available = _available(metric)
        if "views" in available:
            views_by_post[metric.content_post_id] += metric.views
            views_seen.add(metric.content_post_id)
            if metric.recorded_on >= week_start:
                week_views_by_post[metric.content_post_id] += metric.views
                week_views_seen.add(metric.content_post_id)
        if interaction_fields & available:
            engagement_by_post[metric.content_post_id].append(metric.engagement_rate)
            engagement_seen.add(metric.content_post_id)
    posts = db.query(ContentPost, SocialAccount.platform).join(SocialAccount).filter(
        SocialAccount.creator_profile_id == profile.id,
        SocialAccount.id.in_(account_ids) if account_ids else SocialAccount.id == -1,
        ~SocialAccount.platform.ilike("tiktok"),
    ).all()
    _, _, snapshots_by_post = _current_snapshot_metrics(db, profile.id)
    result = []
    for post, platform in posts:
        current = snapshots_by_post.get(post.id, {})
        result.append({
            "id": post.id,
            "title": post.title,
            "platform": platform,
            "content_type": post.content_type,
            "views_7d": week_views_by_post[post.id],
            "views_period": views_by_post[post.id],
            "current_views": current.get("views", 0),
            "current_interactions": current.get("interactions", 0),
            "selected_days": days,
            "engagement_rate": round(sum(engagement_by_post[post.id]) / len(engagement_by_post[post.id]), 2) if engagement_by_post[post.id] else 0,
            "metric_availability": {
                "views": post.id in views_seen,
                "views_7d": post.id in week_views_seen,
                "engagement_rate": post.id in engagement_seen,
                "current_views": current.get("views_available", False),
                "current_interactions": current.get("interactions_available", False),
            },
        })
    result.sort(key=lambda row: row["views_period"], reverse=True)
    accounts = db.query(SocialAccount).filter(SocialAccount.creator_profile_id == profile.id).all()
    return {
        "posts": result[:limit],
        "data_source": _data_source(accounts),
        "metric_availability": {
            "views": bool(views_seen),
            "engagement_rate": bool(engagement_seen),
        },
    }
