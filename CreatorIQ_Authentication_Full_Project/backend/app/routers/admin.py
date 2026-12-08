
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.models import (
    AdminActivityLog,
    AdminNotification,
    MarketingCampaign,
    User,
    YouTubeConnection,
)
from app.schemas import (
    AdminAnalytics,
    AdminDashboardStats,
    AdminNotificationItem,
    AdminUserDetail,
    AdminUserListItem,
    AdminUserStatusUpdate,
    AdminUserUpdateRequest,
    ActivityLogItem,
    PaginatedActivityLogs,
    PaginatedNotifications,
    PaginatedUsers,
    UserPublic,
)
from app.services.admin_activity import log_activity


router = APIRouter(
    prefix="/api/admin",
    tags=["Administrator"],
)


admin_required = require_roles("administrator")


# ---------------------------------------------------------------------------
# Dashboard statistics
# ---------------------------------------------------------------------------


@router.get("/dashboard")
def admin_dashboard(
    db: Session = Depends(get_db),
    admin: User = Depends(admin_required),
):
    total_users = db.scalar(select(func.count()).select_from(User)) or 0
    active_users = db.scalar(
        select(func.count()).select_from(User).where(User.is_active.is_(True))
    ) or 0
    inactive_users = total_users - active_users

    creators = db.scalar(
        select(func.count()).select_from(User).where(User.role == "creator")
    ) or 0
    agencies = db.scalar(
        select(func.count()).select_from(User).where(User.role == "agency")
    ) or 0
    marketing_teams = db.scalar(
        select(func.count()).select_from(User).where(User.role == "marketing_team")
    ) or 0
    administrators = db.scalar(
        select(func.count()).select_from(User).where(User.role == "administrator")
    ) or 0

    social_accounts = db.scalar(
        select(func.count()).select_from(YouTubeConnection)
    ) or 0
    total_posts = db.scalar(
        select(func.count()).select_from(MarketingCampaign)
    ) or 0

    return {
        "admin_name": admin.full_name,
        "total_users": total_users,
        "active_users": active_users,
        "inactive_users": inactive_users,
        "creators": creators,
        "agencies": agencies,
        "marketing_teams": marketing_teams,
        "administrators": administrators,
        "social_accounts_connected": social_accounts,
        "total_posts": total_posts,
        "platform_integrations": social_accounts,
    }


@router.get("/dashboard/stats", response_model=AdminDashboardStats)
def admin_dashboard_stats(
    db: Session = Depends(get_db),
    admin: User = Depends(admin_required),
):
    total_users = db.scalar(select(func.count()).select_from(User)) or 0
    active_users = db.scalar(
        select(func.count()).select_from(User).where(User.is_active.is_(True))
    ) or 0
    inactive_users = total_users - active_users

    creators = db.scalar(
        select(func.count()).select_from(User).where(User.role == "creator")
    ) or 0
    agencies = db.scalar(
        select(func.count()).select_from(User).where(User.role == "agency")
    ) or 0
    marketing_teams = db.scalar(
        select(func.count()).select_from(User).where(User.role == "marketing_team")
    ) or 0
    administrators = db.scalar(
        select(func.count()).select_from(User).where(User.role == "administrator")
    ) or 0

    social_accounts = db.scalar(
        select(func.count()).select_from(YouTubeConnection)
    ) or 0
    total_posts = db.scalar(
        select(func.count()).select_from(MarketingCampaign)
    ) or 0

    return AdminDashboardStats(
        admin_name=admin.full_name,
        total_users=total_users,
        active_users=active_users,
        inactive_users=inactive_users,
        creators=creators,
        agencies=agencies,
        marketing_teams=marketing_teams,
        administrators=administrators,
        social_accounts_connected=social_accounts,
        total_posts=total_posts,
        platform_integrations=social_accounts,
    )


# ---------------------------------------------------------------------------
# User management
# ---------------------------------------------------------------------------


@router.get("/users", response_model=PaginatedUsers)
def list_users(
    db: Session = Depends(get_db),
    admin: User = Depends(admin_required),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str | None = Query(None),
    role: str | None = Query(None),
    status: str | None = Query(None),
):
    query = select(User)

    if search:
        term = f"%{search.strip()}%"
        query = query.where(
            or_(User.full_name.ilike(term), User.email.ilike(term))
        )

    if role:
        query = query.where(User.role == role)

    if status == "active":
        query = query.where(User.is_active.is_(True))
    elif status == "inactive":
        query = query.where(User.is_active.is_(False))

    count_query = select(func.count(User.id)).select_from(User)
    if query.whereclause is not None:
        count_query = count_query.where(query.whereclause)
    total = db.scalar(count_query) or 0

    offset = (page - 1) * page_size
    users = db.scalars(query.order_by(User.created_at.desc()).offset(offset).limit(page_size)).all()

    try:
        log_activity(
            db,
            action="admin_view_users",
            actor_id=admin.id,
            actor_name=admin.full_name,
            target_type="user",
            details=f"Listed users (page={page}, page_size={page_size}).",
            ip_address=None,
        )
    except Exception:
        pass

    pages = max(1, (total + page_size - 1) // page_size) if page_size else 1
    return PaginatedUsers(
        users=[
            AdminUserListItem(
                id=u.id,
                full_name=u.full_name,
                email=u.email,
                role=u.role,
                is_active=u.is_active,
                created_at=u.created_at,
            )
            for u in users
        ],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


@router.get("/users/{user_id}", response_model=AdminUserDetail)
def get_user_detail(
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(admin_required),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )
    return AdminUserDetail.model_validate(user)


@router.put("/users/{user_id}", response_model=UserPublic)
def update_user(
    user_id: int,
    payload: AdminUserUpdateRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(admin_required),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )

    changes = []
    if payload.full_name is not None:
        user.full_name = " ".join(payload.full_name.split())
        changes.append("full_name")
    if payload.role is not None:
        if payload.role == "administrator" and user.role != "administrator":
            # Prevent escalation to administrator unless caller is also admin
            # (admin_required already guarantees caller is admin)
            pass
        user.role = payload.role
        changes.append("role")
    if payload.is_active is not None:
        if user.id == admin.id and not payload.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You cannot deactivate your own account.",
            )
        user.is_active = payload.is_active
        changes.append("is_active")

    if not changes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields to update.",
        )

    db.commit()
    db.refresh(user)

    try:
        log_activity(
            db,
            action="admin_update_user",
            actor_id=admin.id,
            actor_name=admin.full_name,
            target_type="user",
            target_id=user.id,
            target_name=user.full_name,
            details=f"Updated fields: {', '.join(changes)}.",
            ip_address=None,
        )
    except Exception:
        pass

    return user


@router.patch("/users/{user_id}/status", response_model=UserPublic)
def update_user_status(
    user_id: int,
    payload: AdminUserStatusUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(admin_required),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )

    if user.id == admin.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot change your own account status.",
        )

    if user.role == "administrator":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Administrator accounts cannot be deactivated here.",
        )

    user.is_active = payload.is_active
    db.commit()
    db.refresh(user)

    action = "admin_activate_user" if payload.is_active else "admin_deactivate_user"
    try:
        log_activity(
            db,
            action=action,
            actor_id=admin.id,
            actor_name=admin.full_name,
            target_type="user",
            target_id=user.id,
            target_name=user.full_name,
            details=f"Account set to {'active' if payload.is_active else 'inactive'}.",
            ip_address=None,
        )
    except Exception:
        pass

    return user


@router.patch("/users/{user_id}/activate", response_model=UserPublic)
def activate_user(
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(admin_required),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )
    if user.id == admin.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot activate your own account.",
        )
    user.is_active = True
    db.commit()
    db.refresh(user)
    try:
        log_activity(
            db,
            action="admin_activate_user",
            actor_id=admin.id,
            actor_name=admin.full_name,
            target_type="user",
            target_id=user.id,
            target_name=user.full_name,
            details="Account activated.",
            ip_address=None,
        )
    except Exception:
        pass
    return user


@router.patch("/users/{user_id}/deactivate", response_model=UserPublic)
def deactivate_user(
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(admin_required),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )
    if user.id == admin.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot deactivate your own account.",
        )
    if user.role == "administrator":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Administrator accounts cannot be deactivated here.",
        )
    user.is_active = False
    db.commit()
    db.refresh(user)
    try:
        log_activity(
            db,
            action="admin_deactivate_user",
            actor_id=admin.id,
            actor_name=admin.full_name,
            target_type="user",
            target_id=user.id,
            target_name=user.full_name,
            details="Account deactivated.",
            ip_address=None,
        )
    except Exception:
        pass
    return user


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(admin_required),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )
    if user.id == admin.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot delete your own account.",
        )
    if user.role == "administrator":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Administrator accounts cannot be deleted here.",
        )

    target_name = user.full_name
    target_id = user.id

    try:
        log_activity(
            db,
            action="admin_delete_user",
            actor_id=admin.id,
            actor_name=admin.full_name,
            target_type="user",
            target_id=target_id,
            target_name=target_name,
            details="Account deleted.",
            ip_address=None,
        )
    except Exception:
        pass

    db.delete(user)
    db.commit()


# ---------------------------------------------------------------------------
# Analytics
# ---------------------------------------------------------------------------


def _date_range_bounds(period: str) -> tuple[datetime, datetime]:
    now = datetime.now(timezone.utc)
    if period == "7d":
        start = now - timedelta(days=7)
    elif period == "30d":
        start = now - timedelta(days=30)
    elif period == "3m":
        start = now - timedelta(days=90)
    elif period == "12m":
        start = now - timedelta(days=365)
    else:
        start = now - timedelta(days=30)
    return start, now


@router.get("/analytics", response_model=AdminAnalytics)
def admin_analytics(
    period: str = Query("30d", description="7d, 30d, 3m, or 12m"),
    db: Session = Depends(get_db),
    admin: User = Depends(admin_required),
):
    start, now = _date_range_bounds(period)

    # Registration growth over time (daily buckets)
    growth_rows = db.execute(
        select(
            func.date(User.created_at).label("date"),
            func.count(User.id).label("count"),
        )
        .where(User.created_at >= start)
        .group_by(func.date(User.created_at))
        .order_by(func.date(User.created_at))
    ).all()
    registration_growth = [
        {"date": str(row.date), "count": row.count} for row in growth_rows
    ]

    # Role distribution
    role_rows = db.execute(
        select(User.role, func.count(User.id)).group_by(User.role)
    ).all()
    role_distribution = [
        {"role": role, "count": count} for role, count in role_rows
    ]

    # Active vs inactive
    active_count = db.scalar(
        select(func.count()).select_from(User).where(User.is_active.is_(True))
    ) or 0
    inactive_count = db.scalar(
        select(func.count()).select_from(User).where(User.is_active.is_(False))
    ) or 0

    # Platform connections
    platform_rows = db.execute(
        select(
            func.coalesce(YouTubeConnection.channel_id, "youtube").label("platform"),
            func.count(YouTubeConnection.id),
        ).group_by(YouTubeConnection.channel_id)
    ).all()
    platform_connections = [
        {"platform": platform, "connected_accounts": count}
        for platform, count in platform_rows
    ]

    # Content publishing
    content_rows = db.execute(
        select(
            func.coalesce(MarketingCampaign.status, "unknown").label("status"),
            func.count(MarketingCampaign.id),
        ).group_by(MarketingCampaign.status)
    ).all()
    content_publishing = [
        {"label": status, "value": count} for status, count in content_rows
    ]

    return AdminAnalytics(
        registration_growth=registration_growth,
        role_distribution=role_distribution,
        active_vs_inactive={"active": active_count, "inactive": inactive_count},
        platform_connections=platform_connections,
        content_publishing=content_publishing,
    )


# ---------------------------------------------------------------------------
# Activity logs
# ---------------------------------------------------------------------------


@router.get("/activity-logs", response_model=PaginatedActivityLogs)
def get_activity_logs(
    db: Session = Depends(get_db),
    admin: User = Depends(admin_required),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    query = select(AdminActivityLog).order_by(AdminActivityLog.created_at.desc())
    total = db.scalar(select(func.count()).select_from(AdminActivityLog)) or 0
    offset = (page - 1) * page_size
    logs = db.scalars(query.offset(offset).limit(page_size)).all()

    pages = max(1, (total + page_size - 1) // page_size) if page_size else 1
    return PaginatedActivityLogs(
        logs=[
            ActivityLogItem.model_validate(log) for log in logs
        ],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------


@router.get("/notifications", response_model=PaginatedNotifications)
def get_notifications(
    db: Session = Depends(get_db),
    admin: User = Depends(admin_required),
):
    notifications = db.scalars(
        select(AdminNotification)
        .order_by(AdminNotification.created_at.desc())
    ).all()
    unread_count = db.scalar(
        select(func.count()).select_from(AdminNotification).where(
            AdminNotification.is_read.is_(False)
        )
    ) or 0
    return PaginatedNotifications(
        notifications=[
            AdminNotificationItem.model_validate(n) for n in notifications
        ],
        total=len(notifications),
        unread_count=unread_count,
    )


@router.post("/notifications", status_code=status.HTTP_201_CREATED)
def create_notification(
    title: str,
    message: str,
    type: str = "general",
    db: Session = Depends(get_db),
    admin: User = Depends(admin_required),
):
    notification = AdminNotification(
        title=title,
        message=message,
        type=type,
    )
    db.add(notification)
    db.commit()
    db.refresh(notification)
    return AdminNotificationItem.model_validate(notification)


@router.patch("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(admin_required),
):
    notification = db.get(AdminNotification, notification_id)
    if notification is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found.",
        )
    notification.is_read = True
    db.commit()
    return {"status": "read"}


# ---------------------------------------------------------------------------
# System health
# ---------------------------------------------------------------------------


@router.get("/system/health", response_model=None)
def system_health(
    db: Session = Depends(get_db),
    admin: User = Depends(admin_required),
):
    services = []
    overall = "healthy"

    # Database check
    try:
        db.execute(select(func.count()).select_from(User))
        services.append({
            "service": "PostgreSQL database",
            "status": "healthy",
            "detail": "Database connection is operational.",
        })
    except Exception as exc:
        overall = "degraded"
        services.append({
            "service": "PostgreSQL database",
            "status": "unhealthy",
            "detail": f"Database connection failed: {exc}",
        })

    # API check (self)
    services.append({
        "service": "Backend API",
        "status": "healthy",
        "detail": "FastAPI is responding.",
    })

    total_users = db.scalar(select(func.count()).select_from(User)) or 0
    connected_social = db.scalar(
        select(func.count()).select_from(YouTubeConnection)
    ) or 0
    recent_activities = db.scalar(
        select(func.count()).select_from(AdminActivityLog).where(
            AdminActivityLog.created_at >= datetime.now(timezone.utc) - timedelta(days=7)
        )
    ) or 0

    return {
        "overall": overall,
        "services": services,
        "total_users": total_users,
        "connected_social_accounts": connected_social,
        "recent_activities": recent_activities,
    }
