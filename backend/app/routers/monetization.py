"""Revenue, exportable reporting, and in-app notification workflows."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, require_roles
from app.models import (
    AccountMetric,
    AudienceInsight,
    ContentMetric,
    ContentPost,
    CreatorProfile,
    Notification,
    Report,
    ReportSchedule,
    RevenueRecord,
    SocialAccount,
    User,
)
from app.report_exports import csv_bytes, pdf_bytes, xlsx_bytes
from app.notify import create_notification
from app.schemas import (
    ReportGenerateRequest,
    ReportScheduleCreateRequest,
    ReportScheduleUpdateRequest,
    RevenueCreateRequest,
    RevenueUpdateRequest,
)

router = APIRouter(tags=["Revenue, reporting and notifications"])


def _profile(db: Session, user: User) -> CreatorProfile:
    profile = (
        db.query(CreatorProfile)
        .filter(CreatorProfile.user_id == user.id)
        .one_or_none()
    )
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="A creator workspace is required for this feature.",
        )
    return profile


def _money(value: Decimal | int | float) -> float:
    return round(float(value or 0), 2)


def _record_data(record: RevenueRecord) -> dict:
    return {
        "id": record.id,
        "source": record.source,
        "amount": _money(record.amount),
        "currency": record.currency,
        "description": record.description,
        "recorded_on": record.recorded_on.isoformat(),
    }


def _notification_data(notification: Notification) -> dict:
    return {
        "id": notification.id,
        "title": notification.title,
        "message": notification.message,
        "category": notification.category,
        "link": notification.link,
        "is_read": notification.is_read,
        "created_at": notification.created_at.isoformat(),
    }


def _report_data(report: Report) -> dict:
    return {
        "id": report.id,
        "report_type": report.report_type,
        "title": report.title,
        "format": report.format.lower(),
        "days": report.days,
        "platform": report.platform,
        "status": report.status,
        "created_at": report.created_at.isoformat(),
        "download_url": f"/reports/{report.id}/download" if report.status in {"ready", "sample"} else None,
        "preview_url": f"/reports/{report.id}/preview",
    }


def _schedule_data(schedule: ReportSchedule) -> dict:
    return {
        "id": schedule.id,
        "report_type": schedule.report_type,
        "format": schedule.format.lower(),
        "days": schedule.days,
        "cadence": schedule.cadence,
        "is_active": schedule.is_active,
        "last_run_at": schedule.last_run_at.isoformat() if schedule.last_run_at else None,
        "next_run_on": schedule.next_run_on.isoformat(),
        "created_at": schedule.created_at.isoformat(),
    }


def _date_window(days: int) -> date:
    return date.today() - timedelta(days=days - 1)


def _report_accounts(db: Session, profile_id: int, platform: str | None = None) -> list[SocialAccount]:
    accounts = (
        db.query(SocialAccount)
        .filter(
            SocialAccount.creator_profile_id == profile_id,
            ~SocialAccount.platform.ilike("tiktok"),
        )
        .all()
    )
    connected = [a for a in accounts if a.is_connected]
    selected = connected if connected else [a for a in accounts if a.last_synced_at is None]
    if platform and platform.strip():
        target = platform.strip().lower()
        selected = [a for a in selected if (a.platform or "").lower() == target]
    return selected


def _resolve_period(days: int, start_date: date | None = None, end_date: date | None = None) -> tuple[date, date, int]:
    if start_date and end_date:
        span = max(1, (end_date - start_date).days + 1)
        return start_date, end_date, span
    end = end_date or date.today()
    start = end - timedelta(days=days - 1)
    return start, end, days


def _aggregate_window_metrics(
    db: Session,
    accounts: list[SocialAccount],
    start: date,
    end: date,
) -> dict[str, object]:
    account_ids = [a.id for a in accounts]
    totals: dict[str, int] = defaultdict(int)
    available_fields: set[str] = set()
    by_platform: dict[str, dict[str, int]] = defaultdict(lambda: {"views": 0, "likes": 0, "comments": 0, "shares": 0, "reach": 0})
    daily_buckets: dict[date, dict[str, object]] = defaultdict(lambda: {"views": 0, "likes": 0, "comments": 0, "shares": 0, "reach": 0, "available": set()})
    follower_buckets: dict[date, int] = defaultdict(int)
    has_follower_history = False
    row_count = 0

    if account_ids:
        cm_rows = (
            db.query(ContentMetric, SocialAccount)
            .join(ContentPost, ContentMetric.content_post_id == ContentPost.id)
            .join(SocialAccount, ContentPost.social_account_id == SocialAccount.id)
            .filter(
                SocialAccount.id.in_(account_ids),
                ContentMetric.recorded_on >= start,
                ContentMetric.recorded_on <= end,
            )
            .all()
        )
        for metric, acct in cm_rows:
            row_count += 1
            avail = set(metric.metrics_available or ("views", "likes", "comments", "shares", "saves", "reach", "impressions"))
            available_fields.update(avail)
            daily_buckets[metric.recorded_on]["available"].update(avail)
            for field in ("views", "likes", "comments", "shares", "saves", "reach", "impressions", "watch_time_seconds"):
                if field in avail:
                    val = int(getattr(metric, field) or 0)
                    totals[field] += val
                    if field in ("views", "likes", "comments", "shares", "reach"):
                        by_platform[acct.platform][field] += val
                        daily_buckets[metric.recorded_on][field] = int(daily_buckets[metric.recorded_on][field]) + val

        acct_rows = (
            db.query(AccountMetric, SocialAccount)
            .join(SocialAccount, AccountMetric.social_account_id == SocialAccount.id)
            .filter(
                SocialAccount.id.in_(account_ids),
                AccountMetric.recorded_on >= start,
                AccountMetric.recorded_on <= end,
            )
            .all()
        )
        for am, acct in acct_rows:
            avail = set(am.metrics_available or [])
            if {"followers_gained", "followers_lost"} <= avail:
                has_follower_history = True
                follower_buckets[am.recorded_on] += int(am.followers_gained or 0) - int(am.followers_lost or 0)
            if {"subscribers_gained", "subscribers_lost"} <= avail:
                has_follower_history = True
                follower_buckets[am.recorded_on] += int(am.subscribers_gained or 0) - int(am.subscribers_lost or 0)
            if am.source in ("linkedin_member_creator_daily_analytics", "youtube_analytics_api"):
                row_count += 1
                if "views" in avail or "impressions" in avail:
                    v = int(am.views or 0)
                    totals["views"] += v
                    available_fields.add("views")
                    by_platform[acct.platform]["views"] += v
                    daily_buckets[am.recorded_on]["views"] = int(daily_buckets[am.recorded_on]["views"]) + v
                    daily_buckets[am.recorded_on]["available"].add("views")
                for src, dst in (("reactions", "likes"), ("likes", "likes"), ("comments", "comments"), ("reshares", "shares"), ("shares", "shares")):
                    if src in avail:
                        v = int(getattr(am, dst) or 0)
                        totals[dst] += v
                        available_fields.add(dst)
                        by_platform[acct.platform][dst] += v
                        daily_buckets[am.recorded_on][dst] = int(daily_buckets[am.recorded_on][dst]) + v
                        daily_buckets[am.recorded_on]["available"].add(dst)

    return {
        "totals": totals,
        "available": available_fields,
        "by_platform": by_platform,
        "daily_buckets": daily_buckets,
        "follower_buckets": follower_buckets,
        "has_follower_history": has_follower_history,
        "row_count": row_count,
    }


def build_report_context(
    db: Session,
    profile: CreatorProfile,
    report_type: str = "performance",
    days: int = 30,
    platform: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    title: str | None = None,
    report_id: int | None = None,
    created_at: datetime | None = None,
) -> dict[str, object]:
    start, end, span = _resolve_period(days, start_date, end_date)
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=span - 1)
    accounts = _report_accounts(db, profile.id, platform=platform)
    current = _aggregate_window_metrics(db, accounts, start, end)
    previous = _aggregate_window_metrics(db, accounts, prev_start, prev_end)

    totals = current["totals"]
    avail = current["available"]
    prev_totals = previous["totals"]
    prev_avail = previous["available"]
    has_prev_window = previous["row_count"] > 0

    owner = db.query(User).filter(User.id == profile.user_id).first()
    account_name = profile.display_name or (owner.full_name if owner else "Creator Workspace")
    platform_names = sorted({a.platform for a in accounts if a.platform})
    platform_label = platform if platform else (", ".join(platform_names) if platform_names else "No connected platforms")
    period_label = f"{start.isoformat()} to {end.isoformat()} ({span} days)"
    data_source = "live" if any(a.is_connected for a in accounts) else ("demo" if accounts else "none")

    interaction_sum = sum(totals.get(f, 0) for f in ("likes", "comments", "shares", "saves") if f in avail)
    has_interactions = bool({"likes", "comments", "shares", "saves"} & avail)
    eng_denom = totals.get("views", 0) if "views" in avail and totals.get("views", 0) > 0 else (totals.get("reach", 0) if "reach" in avail and totals.get("reach", 0) > 0 else 0)
    engagement_rate = round(interaction_sum * 100 / eng_denom, 2) if has_interactions and eng_denom > 0 else None

    prev_eng_rate = None
    if has_prev_window and ({"likes", "comments", "shares", "saves"} & prev_avail):
        prev_inter = sum(prev_totals.get(f, 0) for f in ("likes", "comments", "shares", "saves") if f in prev_avail)
        prev_denom = prev_totals.get("views", 0) or prev_totals.get("reach", 0)
        if prev_denom > 0:
            prev_eng_rate = round(prev_inter * 100 / prev_denom, 2)

    ordered_fields = ("views", "likes", "comments", "shares", "saves", "reach", "impressions")
    kpis = []
    comparison_rows = []
    for field in ordered_fields:
        is_avail = field in avail
        val = int(totals[field]) if is_avail else None
        prev_val = int(prev_totals[field]) if (has_prev_window and field in prev_avail) else None
        pct_change = None
        if val is not None and prev_val is not None and prev_val > 0:
            pct_change = round((val - prev_val) * 100 / prev_val, 1)
        label = field.replace("_", " ").title()
        kpis.append({
            "key": field,
            "label": f"Total {label}",
            "value": val,
            "display_value": f"{val:,}" if val is not None else "Unavailable",
            "note": f"Over {span} days" if val is not None else "Not reported by provider",
        })
        comparison_rows.append({
            "metric": label,
            "value": val,
            "display_value": f"{val:,}" if val is not None else "N/A",
            "previous_value": prev_val,
            "previous_display": f"{prev_val:,}" if prev_val is not None else "N/A",
            "change_percent": pct_change,
            "change_display": f"{'+' if pct_change > 0 else ''}{pct_change}%" if pct_change is not None else "N/A",
            "period_label": f"{span} days",
        })

    eng_change = None
    if engagement_rate is not None and prev_eng_rate is not None and prev_eng_rate > 0:
        eng_change = round(engagement_rate - prev_eng_rate, 2)
    kpis.append({
        "key": "engagement_rate",
        "label": "Engagement Rate",
        "value": engagement_rate,
        "display_value": f"{engagement_rate:.2f}%" if engagement_rate is not None else "Unavailable",
        "note": "Interactions / views" if engagement_rate is not None else "Insufficient denominator",
    })
    comparison_rows.append({
        "metric": "Engagement Rate",
        "value": engagement_rate,
        "display_value": f"{engagement_rate:.2f}%" if engagement_rate is not None else "N/A",
        "previous_value": prev_eng_rate,
        "previous_display": f"{prev_eng_rate:.2f}%" if prev_eng_rate is not None else "N/A",
        "change_percent": eng_change,
        "change_display": f"{'+' if eng_change > 0 else ''}{eng_change} pts" if eng_change is not None else "N/A",
        "period_label": f"{span} days",
    })

    daily_series = []
    valid_series_days = 0
    for offset in range(span):
        day = start + timedelta(days=offset)
        b = current["daily_buckets"].get(day)
        if not b or not b["available"]:
            daily_series.append({"date": day.isoformat(), "label": day.strftime("%b %d"), "views": None, "likes": None, "comments": None, "reach": None})
            continue
        b_avail = b["available"]
        if "views" in b_avail:
            valid_series_days += 1
        daily_series.append({
            "date": day.isoformat(),
            "label": day.strftime("%b %d"),
            "views": int(b["views"]) if "views" in b_avail else None,
            "likes": int(b["likes"]) if "likes" in b_avail else None,
            "comments": int(b["comments"]) if "comments" in b_avail else None,
            "reach": int(b["reach"]) if "reach" in b_avail else None,
        })

    engagement_breakdown = [
        {"label": field.title(), "value": int(totals[field])}
        for field in ("likes", "comments", "shares", "saves")
        if field in avail
    ]
    platform_comparison = [
        {
            "platform": acct.platform,
            "handle": acct.handle,
            "followers": int(acct.followers_count or 0),
            "views": int(current["by_platform"].get(acct.platform, {}).get("views", 0)),
            "engagements": (
                int(current["by_platform"].get(acct.platform, {}).get("likes", 0))
                + int(current["by_platform"].get(acct.platform, {}).get("comments", 0))
                + int(current["by_platform"].get(acct.platform, {}).get("shares", 0))
            ),
        }
        for acct in accounts
    ]
    follower_growth = [
        {"date": d.isoformat(), "label": d.strftime("%b %d"), "net_change": int(val)}
        for d, val in sorted(current["follower_buckets"].items())
    ] if current["has_follower_history"] else []

    insights: list[dict[str, str]] = []
    if platform_comparison:
        top_plat = max(platform_comparison, key=lambda p: p["views"])
        if top_plat["views"] > 0:
            insights.append({
                "title": "Top-performing platform",
                "detail": f"{top_plat['platform']} generated {top_plat['views']:,} views in the selected reporting window.",
            })
    if engagement_rate is not None:
        insights.append({
            "title": "Engagement efficiency",
            "detail": f"Measured engagement rate was {engagement_rate:.2f}% across {interaction_sum:,} recorded interactions.",
        })
    if has_prev_window and "views" in avail and "views" in prev_avail and prev_totals["views"] > 0:
        delta = round((totals["views"] - prev_totals["views"]) * 100 / prev_totals["views"], 1)
        direction = "increased" if delta >= 0 else "decreased"
        insights.append({
            "title": "Period-over-period views",
            "detail": f"Views {direction} by {abs(delta)}% compared with the prior {span}-day window ({prev_totals['views']:,} -> {totals['views']:,}).",
        })
    missing = [f.replace("_", " ") for f in ordered_fields if f not in avail]
    if missing:
        insights.append({
            "title": "Unavailable provider metrics",
            "detail": f"The connected provider(s) did not report {', '.join(missing)} for this period; shown honestly as N/A.",
        })
    if not insights:
        insights.append({
            "title": "Data availability",
            "detail": "No metric rows were synced for the selected reporting period.",
        })

    type_titles = {
        "performance": "Creator Performance Report",
        "content": "Content Analytics Report",
        "audience": "Audience Insights Report",
        "growth": "Growth & Trends Report",
        "revenue": "Creator Revenue Report",
    }
    resolved_title = title or type_titles.get(report_type, "Creator Performance Report")
    gen_dt = created_at or datetime.now(timezone.utc)

    return {
        "meta": {
            "title": resolved_title,
            "report_type": report_type,
            "report_code": f"RPT-{report_id:04d}" if report_id else "RPT-PREVIEW",
            "account_name": account_name,
            "platform_label": platform_label,
            "period_label": period_label,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "days": span,
            "generated_at": gen_dt.strftime("%Y-%m-%d %H:%M UTC"),
            "data_source": data_source,
            "disclaimer": "CreatorIQ Analytics · Metrics come strictly from stored provider records; missing data is marked N/A.",
        },
        "kpis": kpis,
        "comparison_rows": comparison_rows,
        "daily_series": daily_series,
        "time_series_points": valid_series_days,
        "has_time_series": valid_series_days >= 2,
        "engagement_breakdown": engagement_breakdown,
        "platform_comparison": platform_comparison,
        "follower_growth": follower_growth,
        "insights": insights,
    }


def _report_rows(
    db: Session,
    profile: CreatorProfile,
    report_type: str,
    days: int,
    platform: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[dict[str, object]]:
    start, end, span = _resolve_period(days, start_date, end_date)
    if report_type == "revenue":
        records = (
            db.query(RevenueRecord)
            .filter(
                RevenueRecord.creator_profile_id == profile.id,
                RevenueRecord.recorded_on >= start,
                RevenueRecord.recorded_on <= end,
            )
            .order_by(RevenueRecord.recorded_on.desc(), RevenueRecord.id.desc())
            .all()
        )
        return [
            {
                "date": record.recorded_on.isoformat(),
                "source": record.source,
                "amount": _money(record.amount),
                "currency": record.currency,
                "description": record.description or "",
            }
            for record in records
        ]

    if report_type == "audience":
        accounts = _report_accounts(db, profile.id, platform=platform)
        rows: list[dict[str, object]] = []
        for account in sorted(accounts, key=lambda a: a.platform):
            insight = (
                db.query(AudienceInsight)
                .filter(AudienceInsight.social_account_id == account.id)
                .order_by(AudienceInsight.recorded_on.desc())
                .first()
            )
            rows.append(
                {
                    "platform": account.platform,
                    "handle": account.handle,
                    "followers": account.followers_count,
                    "insight_date": insight.recorded_on.isoformat() if insight else "Unavailable",
                    "reach": insight.reach if insight and "reach" in (insight.metrics_available or []) else "Unavailable",
                    "impressions": insight.impressions if insight and "impressions" in (insight.metrics_available or []) else "Unavailable",
                }
            )
        return rows

    accounts = _report_accounts(db, profile.id, platform=platform)
    agg = _aggregate_window_metrics(db, accounts, start, end)
    totals = agg["totals"]
    avail = agg["available"]
    return [
        {
            "metric": field.replace("_", " ").title(),
            "value": totals[field] if field in avail else "Unavailable",
            "period_days": span,
        }
        for field in ("views", "likes", "comments", "shares", "saves", "reach", "impressions")
    ]


def _make_report(
    db: Session,
    profile: CreatorProfile,
    report_type: str,
    format_name: str,
    days: int,
    platform: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> Report:
    _, _, span = _resolve_period(days, start_date, end_date)
    plat_suffix = f" ({platform})" if platform else ""
    title = f"{report_type.title()} report{plat_suffix} - last {span} days"
    report = Report(
        creator_profile_id=profile.id,
        report_type=report_type,
        title=title,
        format=format_name.upper(),
        days=span,
        platform=platform,
        rows=_report_rows(db, profile, report_type, span, platform=platform, start_date=start_date, end_date=end_date),
        status="ready",
    )
    db.add(report)
    db.flush()
    report.file_url = f"/api/reports/{report.id}/download"
    return report


def _advance_schedule(schedule: ReportSchedule) -> None:
    schedule.last_run_at = datetime.now(timezone.utc)
    schedule.next_run_on = date.today() + timedelta(days=7 if schedule.cadence == "weekly" else 30)


def run_due_schedules(db: Session) -> int:
    """Generate due reports. Called hourly while the local API is running."""
    schedules = (
        db.query(ReportSchedule)
        .filter(
            ReportSchedule.is_active.is_(True),
            ReportSchedule.next_run_on <= date.today(),
        )
        .all()
    )
    for schedule in schedules:
        profile = schedule.creator_profile
        report = _make_report(db, profile, schedule.report_type, schedule.format.lower(), schedule.days)
        _advance_schedule(schedule)
        create_notification(
            db,
            profile=profile,
            title="Scheduled report is ready",
            message=f"{report.title} is ready to download.",
            category="report",
            link="Reports",
        )
    if schedules:
        db.commit()
    return len(schedules)


@router.get("/revenue/records")
def list_revenue_records(
    days: int = Query(default=90, ge=7, le=365),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    profile = _profile(db, user)
    records = (
        db.query(RevenueRecord)
        .filter(
            RevenueRecord.creator_profile_id == profile.id,
            RevenueRecord.recorded_on >= _date_window(days),
        )
        .order_by(RevenueRecord.recorded_on.desc(), RevenueRecord.id.desc())
        .all()
    )
    return {"records": [_record_data(record) for record in records]}


@router.post("/revenue/records", status_code=status.HTTP_201_CREATED)
def create_revenue_record(
    payload: RevenueCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    profile = _profile(db, user)
    record = RevenueRecord(
        creator_profile_id=profile.id,
        source=payload.source,
        amount=Decimal(str(payload.amount)),
        currency=payload.currency.upper(),
        description=payload.description.strip() if payload.description else None,
        recorded_on=payload.recorded_on,
    )
    db.add(record)
    db.flush()
    create_notification(
        db,
        profile=profile,
        title="Revenue entry recorded",
        message=f"{record.source} income was added to your revenue dashboard.",
        category="revenue",
        link="Revenue",
    )
    db.commit()
    db.refresh(record)
    return _record_data(record)


@router.patch("/revenue/records/{record_id}")
def update_revenue_record(
    record_id: int,
    payload: RevenueUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    profile = _profile(db, user)
    record = (
        db.query(RevenueRecord)
        .filter(RevenueRecord.id == record_id, RevenueRecord.creator_profile_id == profile.id)
        .one_or_none()
    )
    if record is None:
        raise HTTPException(status_code=404, detail="Revenue record not found.")
    changes = payload.model_dump(exclude_unset=True)
    if "amount" in changes:
        record.amount = Decimal(str(changes["amount"]))
    if "currency" in changes:
        record.currency = changes["currency"].upper()
    for field in ("source", "description", "recorded_on"):
        if field in changes:
            value = changes[field]
            setattr(record, field, value.strip() if field == "description" and value else value)
    db.commit()
    db.refresh(record)
    return _record_data(record)


@router.delete("/revenue/records/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_revenue_record(
    record_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    profile = _profile(db, user)
    record = (
        db.query(RevenueRecord)
        .filter(RevenueRecord.id == record_id, RevenueRecord.creator_profile_id == profile.id)
        .one_or_none()
    )
    if record is None:
        raise HTTPException(status_code=404, detail="Revenue record not found.")
    db.delete(record)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/revenue/summary")
def revenue_summary(
    days: int = Query(default=30, ge=7, le=365),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    profile = _profile(db, user)
    start = _date_window(days)
    records = (
        db.query(RevenueRecord)
        .filter(RevenueRecord.creator_profile_id == profile.id, RevenueRecord.recorded_on >= start)
        .all()
    )
    totals_by_currency: dict[str, Decimal] = defaultdict(Decimal)
    source_totals: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    daily_totals: dict[tuple[date, str], Decimal] = defaultdict(Decimal)
    for record in records:
        totals_by_currency[record.currency] += record.amount
        source_totals[(record.currency, record.source)] += record.amount
        daily_totals[(record.recorded_on, record.currency)] += record.amount
    return {
        "days": days,
        "totals_by_currency": [
            {"currency": currency, "amount": _money(amount)}
            for currency, amount in sorted(totals_by_currency.items())
        ],
        "by_source": [
            {"currency": currency, "source": source, "amount": _money(amount)}
            for (currency, source), amount in sorted(source_totals.items())
        ],
        "daily": [
            {"date": entry_date.isoformat(), "currency": currency, "amount": _money(amount)}
            for (entry_date, currency), amount in sorted(daily_totals.items())
        ],
    }


def _notification_filter(db: Session, user: User):
    """Scope notifications to the signed-in account, whatever its role.

    Creators receive notifications through their CreatorProfile; agency,
    marketing-team, and administrator accounts receive them through user_id.
    """
    if user.role == "creator":
        profile = _profile(db, user)
        return Notification.creator_profile_id == profile.id
    return Notification.user_id == user.id


@router.get("/notifications")
def list_notifications(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    scope = _notification_filter(db, user)
    notifications = (
        db.query(Notification)
        .filter(scope)
        .order_by(Notification.is_read.asc(), Notification.created_at.desc())
        .limit(limit)
        .all()
    )
    return {
        "notifications": [_notification_data(notification) for notification in notifications],
        "unread_count": sum(not notification.is_read for notification in notifications),
    }


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    notification = (
        db.query(Notification)
        .filter(Notification.id == notification_id, _notification_filter(db, user))
        .one_or_none()
    )
    if notification is None:
        raise HTTPException(status_code=404, detail="Notification not found.")
    notification.is_read = True
    db.commit()
    db.refresh(notification)
    return _notification_data(notification)


@router.post("/notifications/read-all", status_code=status.HTTP_204_NO_CONTENT)
def mark_all_notifications_read(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    scope = _notification_filter(db, user)
    (
        db.query(Notification)
        .filter(scope, Notification.is_read.is_(False))
        .update({Notification.is_read: True}, synchronize_session=False)
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/reports")
def list_reports(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    profile = _profile(db, user)
    reports = (
        db.query(Report)
        .filter(Report.creator_profile_id == profile.id)
        .order_by(Report.created_at.desc())
        .all()
    )
    return {"reports": [_report_data(report) for report in reports]}


@router.get("/reports/preview")
def preview_report_live(
    report_type: str = Query(default="performance"),
    days: int = Query(default=30, ge=1, le=730),
    platform: str | None = Query(default=None, max_length=40),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    profile = _profile(db, user)
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=422, detail="start_date cannot be after end_date.")
    return build_report_context(
        db,
        profile,
        report_type=report_type,
        days=days,
        platform=platform,
        start_date=start_date,
        end_date=end_date,
    )


@router.get("/reports/{report_id}/preview")
def preview_saved_report(
    report_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    profile = _profile(db, user)
    report = (
        db.query(Report)
        .filter(Report.id == report_id, Report.creator_profile_id == profile.id)
        .one_or_none()
    )
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found.")
    return build_report_context(
        db,
        profile,
        report_type=report.report_type,
        days=report.days,
        platform=report.platform,
        title=report.title,
        report_id=report.id,
        created_at=report.created_at,
    )


@router.post("/reports/generate", status_code=status.HTTP_201_CREATED)
def generate_report(
    payload: ReportGenerateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    profile = _profile(db, user)
    report = _make_report(
        db,
        profile,
        payload.report_type,
        payload.format,
        payload.days,
        platform=payload.platform,
        start_date=payload.start_date,
        end_date=payload.end_date,
    )
    create_notification(
        db,
        profile=profile,
        title="Report ready for download",
        message=f"{report.title} has been prepared as {report.format}.",
        category="report",
        link="Reports",
    )
    db.commit()
    db.refresh(report)
    return _report_data(report)


@router.get("/reports/schedules")
def list_report_schedules(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    profile = _profile(db, user)
    schedules = (
        db.query(ReportSchedule)
        .filter(ReportSchedule.creator_profile_id == profile.id)
        .order_by(ReportSchedule.created_at.desc())
        .all()
    )
    return {"schedules": [_schedule_data(schedule) for schedule in schedules]}


@router.post("/reports/schedules", status_code=status.HTTP_201_CREATED)
def create_report_schedule(
    payload: ReportScheduleCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    profile = _profile(db, user)
    schedule = ReportSchedule(
        creator_profile_id=profile.id,
        report_type=payload.report_type,
        format=payload.format.upper(),
        days=payload.days,
        cadence=payload.cadence,
        next_run_on=date.today() + timedelta(days=7 if payload.cadence == "weekly" else 30),
    )
    db.add(schedule)
    db.commit()
    db.refresh(schedule)
    return _schedule_data(schedule)


@router.patch("/reports/schedules/{schedule_id}")
def update_report_schedule(
    schedule_id: int,
    payload: ReportScheduleUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    profile = _profile(db, user)
    schedule = (
        db.query(ReportSchedule)
        .filter(ReportSchedule.id == schedule_id, ReportSchedule.creator_profile_id == profile.id)
        .one_or_none()
    )
    if schedule is None:
        raise HTTPException(status_code=404, detail="Report schedule not found.")
    schedule.is_active = payload.is_active
    db.commit()
    db.refresh(schedule)
    return _schedule_data(schedule)


@router.post("/reports/schedules/{schedule_id}/run")
def run_report_schedule(
    schedule_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    profile = _profile(db, user)
    schedule = (
        db.query(ReportSchedule)
        .filter(ReportSchedule.id == schedule_id, ReportSchedule.creator_profile_id == profile.id)
        .one_or_none()
    )
    if schedule is None:
        raise HTTPException(status_code=404, detail="Report schedule not found.")
    report = _make_report(db, profile, schedule.report_type, schedule.format.lower(), schedule.days)
    _advance_schedule(schedule)
    db.add(
        Notification(
            creator_profile_id=profile.id,
            title="Scheduled report is ready",
            message=f"{report.title} is ready to download.",
            category="report",
        )
    )
    db.commit()
    db.refresh(report)
    return _report_data(report)


@router.get("/reports/{report_id}/download")
def download_report(
    report_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    profile = _profile(db, user)
    report = (
        db.query(Report)
        .filter(Report.id == report_id, Report.creator_profile_id == profile.id)
        .one_or_none()
    )
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found.")
    days = report.days
    report_type = report.report_type if report.report_type in {"performance", "content", "audience", "growth", "revenue"} else "performance"
    # Reports generated before snapshot storage was introduced still export
    # successfully, while newly generated reports are immutable snapshots.
    rows = report.rows if report.rows is not None else _report_rows(db, profile, report_type, days, platform=report.platform)
    format_name = report.format.lower()
    safe_stem = f"creatoriq-{report_type}-{days}d-{date.today().isoformat()}"
    if format_name == "xlsx":
        payload, media_type, extension = xlsx_bytes(rows, report.title), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"
    elif format_name == "csv":
        payload, media_type, extension = csv_bytes(rows), "text/csv; charset=utf-8", "csv"
    else:
        context = build_report_context(
            db,
            profile,
            report_type=report_type,
            days=days,
            platform=report.platform,
            title=report.title,
            report_id=report.id,
            created_at=report.created_at,
        )
        payload, media_type, extension = pdf_bytes(report.title, rows, context=context), "application/pdf", "pdf"
    return StreamingResponse(
        BytesIO(payload),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{safe_stem}.{extension}"'},
    )
