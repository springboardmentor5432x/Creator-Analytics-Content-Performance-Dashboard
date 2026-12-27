"""Administrator account management, governance overview and audit trail."""

from __future__ import annotations

from datetime import datetime, timezone
import secrets

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, text
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.database import get_db
from app.dependencies import ROLE_PERMISSIONS, require_roles
from app.models import (
    AdminNotification,
    AgencyTeamMember,
    ApplicationError,
    AuditLog,
    Campaign,
    CreatorProfile,
    Notification,
    OAuthCredential,
    PlatformSetting,
    SocialAccount,
    SyncJob,
    User,
    UserSession,
    WorkspaceAccess,
)
from app.profile_utils import ensure_role_profile, get_profile_values, get_role_profile
from app.schemas import (
    AdminResetPasswordRequest,
    AdminUserCreateRequest,
    AdminUserUpdateRequest,
    RoleUpdateRequest,
    UserResponse,
)
from app.security import hash_password

router = APIRouter(prefix="/admin", tags=["Administrator"])

TEMP_PASSWORD_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"


def _temporary_password(length: int = 16) -> str:
    body = "".join(secrets.choice(TEMP_PASSWORD_ALPHABET) for _ in range(length - 4))
    return f"{body}@A9"


def _active_admin_count(db: Session, exclude_id: int | None = None) -> int:
    query = db.query(func.count(User.id)).filter(
        User.role == "administrator", User.is_active.is_(True)
    )
    if exclude_id is not None:
        query = query.filter(User.id != exclude_id)
    return int(query.scalar() or 0)


def _detail(db: Session, user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "is_active": user.is_active,
        "created_at": user.created_at.isoformat(),
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        "timezone": user.timezone,
        "date_format": user.date_format,
        **get_profile_values(db, user),
        "has_profile": get_role_profile(db, user) is not None,
    }


@router.get("/overview")
def admin_overview(
    _admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    role_rows = db.query(User.role, func.count(User.id)).group_by(User.role).all()
    roles = {role: int(count) for role, count in role_rows}
    access_rows = db.query(WorkspaceAccess.status, func.count(WorkspaceAccess.id)).group_by(
        WorkspaceAccess.status
    ).all()
    access = {status_value: int(count) for status_value, count in access_rows}
    total_users = int(db.query(func.count(User.id)).scalar() or 0)
    active_users = int(db.query(func.count(User.id)).filter(User.is_active.is_(True)).scalar() or 0)
    suspended_users = int(db.query(func.count(User.id)).filter(User.status == "suspended").scalar() or 0)
    connected_social = int(db.query(func.count(SocialAccount.id)).filter(SocialAccount.is_connected.is_(True)).scalar() or 0)
    total_social = int(db.query(func.count(SocialAccount.id)).scalar() or 0)
    total_sync_jobs = int(db.query(func.count(SyncJob.id)).scalar() or 0)
    completed_sync_jobs = int(db.query(func.count(SyncJob.id)).filter(SyncJob.status == "completed").scalar() or 0)
    failed_sync_jobs = int(db.query(func.count(SyncJob.id)).filter(SyncJob.status == "failed").scalar() or 0)
    pending_sync_jobs = int(db.query(func.count(SyncJob.id)).filter(SyncJob.status.in_(("pending", "running"))).scalar() or 0)
    open_errors = int(db.query(func.count(ApplicationError.id)).filter(ApplicationError.resolution_status == "open").scalar() or 0)
    unread_admin_notifications = int(db.query(func.count(AdminNotification.id)).filter(AdminNotification.is_read.is_(False)).scalar() or 0)
    platform_rows = db.query(SocialAccount.platform, func.count(SocialAccount.id)).filter(SocialAccount.is_connected.is_(True)).group_by(SocialAccount.platform).all()
    platform_distribution = [{"platform": p, "count": int(c)} for p, c in platform_rows]
    recent_audit = (
        db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(8).all()
    )
    recent_users = db.query(User).order_by(User.created_at.desc()).limit(5).all()
    administrators = roles.get("administrator", 0)
    distinct_roles = len([role for role, count in roles.items() if count])
    checklist = [
        {
            "key": "account_types",
            "title": "Create the correct account type",
            "complete": total_users > 1,
            "detail": f"{total_users} account{'s' if total_users != 1 else ''} provisioned across {distinct_roles} role{'s' if distinct_roles != 1 else ''}.",
        },
        {
            "key": "review_roles",
            "title": "Review roles",
            "complete": bool(db.query(AuditLog).filter(AuditLog.action.in_(("admin.role_changed", "admin.user_updated"))).first()),
            "detail": "Role changes are recorded in the audit trail.",
        },
        {
            "key": "protect_boundaries",
            "title": "Protect account boundaries",
            "complete": administrators >= 1,
            "detail": f"{administrators} active administrator account{'s' if administrators != 1 else ''}. Private creator analytics stay creator-owned.",
        },
    ]
    next_action = (
        "Invite an agency or creator account"
        if total_users <= 1
        else "Review pending collaboration requests"
        if access.get("pending", 0)
        else "Review the latest audit activity"
    )
    return {
        "totals": {
            "users": total_users,
            "active_users": active_users,
            "inactive_users": total_users - active_users,
            "suspended_users": suspended_users,
            "administrators": administrators,
            "connected_social_accounts": connected_social,
            "total_social_accounts": total_social,
            "total_sync_jobs": total_sync_jobs,
            "completed_sync_jobs": completed_sync_jobs,
            "failed_sync_jobs": failed_sync_jobs,
            "pending_sync_jobs": pending_sync_jobs,
            "open_errors": open_errors,
            "unread_notifications": unread_admin_notifications,
        },
        "platform_distribution": platform_distribution,
        "sync_summary": [
            {"status": "Completed", "count": completed_sync_jobs},
            {"status": "Failed", "count": failed_sync_jobs},
            {"status": "Pending/Running", "count": pending_sync_jobs},
        ],
        "roles": roles,
        "access": access,
        "checklist": checklist,
        "next_action": next_action,
        "recent_users": [_detail(db, user) for user in recent_users],
        "recent_activity": [
            {
                "id": event.id,
                "action": event.action,
                "actor_email": event.actor_email,
                "actor_role": event.actor_role,
                "target_type": event.target_type,
                "target_id": event.target_id,
                "created_at": event.created_at.isoformat(),
                "details": event.details or {},
            }
            for event in recent_audit
        ],
    }


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: AdminUserCreateRequest,
    request: Request,
    _admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    """Create an account with an explicitly assigned role; administrator-only."""
    email = str(payload.email).lower().strip()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role=payload.role,
        is_active=True,
    )
    db.add(user)
    db.flush()
    ensure_role_profile(
        db,
        user,
        payload.profile_name.strip() or payload.full_name.strip(),
        payload.focus_area.strip(),
    )
    record_audit(
        db,
        _admin,
        "admin.user_created",
        target_type="user",
        target_id=user.id,
        details={"email": email, "role": payload.role},
        request=request,
    )
    db.commit()
    db.refresh(user)
    return user


@router.get("/users", response_model=list[UserResponse])
def list_users(
    q: str | None = Query(default=None, max_length=120),
    role: str | None = Query(default=None, max_length=30),
    account_status: str | None = Query(default=None, alias="status", pattern="^(active|inactive)$"),
    limit: int = Query(default=100, ge=1, le=500),
    _admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    """List basic account metadata. Password hashes are never returned."""
    query = db.query(User)
    if q:
        term = f"%{q.strip().lower()}%"
        query = query.filter(
            or_(func.lower(User.email).like(term), func.lower(User.full_name).like(term))
        )
    if role:
        query = query.filter(User.role == role)
    if account_status == "active":
        query = query.filter(User.is_active.is_(True))
    elif account_status == "inactive":
        query = query.filter(User.is_active.is_(False))
    return query.order_by(User.id.asc()).limit(limit).all()


@router.get("/users/{user_id}")
def get_user(
    user_id: int,
    _admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    return _detail(db, user)


@router.patch("/users/{user_id}", response_model=UserResponse)
def update_user(
    user_id: int,
    payload: AdminUserUpdateRequest,
    request: Request,
    admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    """Edit account metadata and, when supplied, the role."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    changes = payload.model_dump(exclude_unset=True)
    next_role = changes.pop("role", None)
    if next_role is not None and next_role != user.role:
        previous_role = user.role
        if user.id == admin.id and next_role != "administrator":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="You cannot remove your own administrator role.",
            )
        if user.role == "administrator" and user.is_active and _active_admin_count(db, exclude_id=user.id) == 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="At least one active administrator account must remain.",
            )
        ensure_role_profile(db, user)
        previous_profile = get_profile_values(db, user)
        user.role = next_role
        ensure_role_profile(
            db,
            user,
            previous_profile.get("profile_name") or user.full_name,
            previous_profile.get("focus_area") or "General",
            previous_profile.get("bio"),
        )
        record_audit(
            db,
            admin,
            "admin.role_changed",
            target_type="user",
            target_id=user.id,
            details={"email": user.email, "from": previous_role, "to": next_role},
            request=request,
        )

    email = changes.pop("email", None)
    if email is not None:
        email = str(email).lower().strip()
        if db.query(User).filter(User.email == email, User.id != user.id).first():
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")
        user.email = email

    full_name = changes.pop("full_name", None)
    if full_name is not None:
        user.full_name = full_name.strip()

    ensure_role_profile(db, user)
    try:
        from app.profile_utils import update_role_profile

        update_role_profile(db, user, changes)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    record_audit(
        db,
        admin,
        "admin.user_updated",
        target_type="user",
        target_id=user.id,
        details={"email": user.email, "fields": sorted(payload.model_fields_set)},
        request=request,
    )
    db.commit()
    db.refresh(user)
    return user


@router.patch("/users/{user_id}/role", response_model=UserResponse)
def update_user_role(
    user_id: int,
    payload: RoleUpdateRequest,
    request: Request,
    admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    """Change a user's role; only an administrator may call this route."""
    return update_user(
        user_id,
        AdminUserUpdateRequest(role=payload.role),
        request,
        admin,
        db,
    )


@router.post("/users/{user_id}/activate", response_model=UserResponse)
def activate_user(
    user_id: int,
    request: Request,
    admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    user.is_active = True
    record_audit(
        db, admin, "admin.user_activated",
        target_type="user", target_id=user.id,
        details={"email": user.email}, request=request,
    )
    db.commit()
    db.refresh(user)
    return user


@router.post("/users/{user_id}/deactivate", response_model=UserResponse)
def deactivate_user(
    user_id: int,
    request: Request,
    admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    if user.id == admin.id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="You cannot deactivate your own account.")
    if user.role == "administrator" and user.is_active and _active_admin_count(db, exclude_id=user.id) == 0:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="At least one active administrator account must remain.")
    user.is_active = False
    record_audit(
        db, admin, "admin.user_deactivated",
        target_type="user", target_id=user.id,
        details={"email": user.email}, request=request,
    )
    db.commit()
    db.refresh(user)
    return user


@router.post("/users/{user_id}/reset-password")
def reset_user_password(
    user_id: int,
    payload: AdminResetPasswordRequest,
    request: Request,
    admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    temporary = payload.new_password or _temporary_password()
    user.hashed_password = hash_password(temporary)
    user.token_version = int(user.token_version or 0) + 1
    record_audit(
        db, admin, "admin.password_reset",
        target_type="user", target_id=user.id,
        details={"email": user.email}, request=request,
    )
    db.commit()
    return {
        "user_id": user.id,
        "email": user.email,
        "temporary_password": temporary,
        "message": "Share this temporary password securely. It is shown only once.",
    }


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: int,
    request: Request,
    admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    if user.id == admin.id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="You cannot delete your own account.")
    if user.role == "administrator" and user.is_active and _active_admin_count(db, exclude_id=user.id) == 0:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="At least one active administrator account must remain.")

    # Clean up rows that reference this account without an ORM cascade.
    from app.models import CreatorProfile

    creator_profile_ids = [
        profile_id
        for (profile_id,) in db.query(CreatorProfile.id).filter(CreatorProfile.user_id == user.id).all()
    ]
    access_query = db.query(WorkspaceAccess).filter(
        WorkspaceAccess.collaborator_user_id == user.id
    )
    if creator_profile_ids:
        access_query = db.query(WorkspaceAccess).filter(
            (WorkspaceAccess.collaborator_user_id == user.id)
            | (WorkspaceAccess.creator_profile_id.in_(creator_profile_ids))
        )
    access_query.delete(synchronize_session=False)
    db.query(AgencyTeamMember).filter(
        (AgencyTeamMember.agency_user_id == user.id) | (AgencyTeamMember.member_user_id == user.id)
    ).delete(synchronize_session=False)
    db.query(Campaign).filter(Campaign.agency_user_id == user.id).delete(synchronize_session=False)
    db.query(Notification).filter(Notification.user_id == user.id).delete(synchronize_session=False)
    db.query(AuditLog).filter(AuditLog.actor_user_id == user.id).update(
        {AuditLog.actor_user_id: None}, synchronize_session=False
    )
    details = {"email": user.email, "role": user.role}
    record_audit(
        db, admin, "admin.user_deleted",
        target_type="user", target_id=user.id,
        details=details, request=request,
    )
    db.delete(user)
    db.commit()
    return None


@router.get("/audit-logs")
def list_audit_logs(
    action: str | None = Query(default=None, max_length=80),
    actor_email: str | None = Query(default=None, max_length=255),
    limit: int = Query(default=100, ge=1, le=500),
    _admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    query = db.query(AuditLog)
    if action:
        query = query.filter(AuditLog.action.like(f"%{action}%"))
    if actor_email:
        query = query.filter(func.lower(AuditLog.actor_email).like(f"%{actor_email.lower()}%"))
    events = query.order_by(AuditLog.created_at.desc()).limit(limit).all()
    return {
        "logs": [
            {
                "id": event.id,
                "action": event.action,
                "actor_user_id": event.actor_user_id,
                "actor_email": event.actor_email,
                "actor_role": event.actor_role,
                "target_type": event.target_type,
                "target_id": event.target_id,
                "details": event.details or {},
                "created_at": event.created_at.isoformat(),
            }
            for event in events
        ]
    }


class ErrorResolutionRequest(BaseModel):
    resolution_status: str = Field(pattern="^(open|acknowledged|resolved)$")
    resolution_note: str | None = Field(default=None, max_length=1000)


class PlatformConfigRequest(BaseModel):
    sync_interval_minutes: int = Field(default=60, ge=5, le=1440)
    max_sync_retries: int = Field(default=3, ge=0, le=10)
    job_timeout_seconds: int = Field(default=30, ge=5, le=300)
    log_retention_days: int = Field(default=90, ge=7, le=3650)
    maintenance_mode: bool = False


@router.post("/users/{user_id}/suspend", response_model=UserResponse)
def suspend_user(
    user_id: int,
    request: Request,
    admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    if user.id == admin.id:
        raise HTTPException(status_code=409, detail="You cannot suspend your own account.")
    if user.role == "administrator" and user.is_active and _active_admin_count(db, exclude_id=user.id) == 0:
        raise HTTPException(status_code=409, detail="At least one active administrator account must remain.")
    user.is_active = False
    user.status = "suspended"
    user.token_version = int(user.token_version or 0) + 1
    record_audit(db, admin, "admin.user_suspended", target_type="user", target_id=user.id, details={"email": user.email}, request=request)
    db.commit()
    db.refresh(user)
    return user


@router.post("/users/{user_id}/unsuspend", response_model=UserResponse)
def unsuspend_user(
    user_id: int,
    request: Request,
    admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    user.is_active = True
    user.status = "active"
    record_audit(db, admin, "admin.user_unsuspended", target_type="user", target_id=user.id, details={"email": user.email}, request=request)
    db.commit()
    db.refresh(user)
    return user


@router.post("/users/{user_id}/soft-delete", response_model=UserResponse)
def soft_delete_user(
    user_id: int,
    request: Request,
    admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    if user.id == admin.id:
        raise HTTPException(status_code=409, detail="You cannot delete your own account.")
    if user.role == "administrator" and user.is_active and _active_admin_count(db, exclude_id=user.id) == 0:
        raise HTTPException(status_code=409, detail="At least one active administrator account must remain.")
    user.is_active = False
    user.status = "deleted"
    user.deleted_at = datetime.now(timezone.utc)
    user.token_version = int(user.token_version or 0) + 1
    record_audit(db, admin, "admin.user_soft_deleted", target_type="user", target_id=user.id, details={"email": user.email}, request=request)
    db.commit()
    db.refresh(user)
    return user


@router.post("/users/{user_id}/revoke-sessions")
def revoke_user_sessions(
    user_id: int,
    request: Request,
    admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    user.token_version = int(user.token_version or 0) + 1
    now = datetime.now(timezone.utc)
    db.query(UserSession).filter(UserSession.user_id == user.id, UserSession.is_active.is_(True)).update(
        {UserSession.is_active: False, UserSession.revoked_at: now}, synchronize_session=False
    )
    record_audit(db, admin, "admin.sessions_revoked", target_type="user", target_id=user.id, details={"email": user.email}, request=request)
    db.commit()
    return {"ok": True, "user_id": user.id, "token_version": user.token_version}


@router.get("/roles")
def list_roles_and_permissions(_admin: User = Depends(require_roles("administrator"))):
    return {
        "roles": [
            {"role": role, "permissions": list(perms)}
            for role, perms in ROLE_PERMISSIONS.items()
        ]
    }


@router.get("/social-accounts")
def list_all_social_accounts(
    platform: str | None = Query(default=None, max_length=30),
    connected: bool | None = Query(default=None),
    _admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    query = db.query(SocialAccount, CreatorProfile, User).join(
        CreatorProfile, SocialAccount.creator_profile_id == CreatorProfile.id
    ).join(User, CreatorProfile.user_id == User.id)
    if platform:
        query = query.filter(SocialAccount.platform.ilike(platform.strip()))
    if connected is not None:
        query = query.filter(SocialAccount.is_connected.is_(connected))
    rows = query.order_by(SocialAccount.id.desc()).limit(200).all()
    items = []
    for account, profile, owner in rows:
        cred = db.query(OAuthCredential).filter_by(social_account_id=account.id).one_or_none()
        items.append({
            "id": account.id,
            "owner_user_id": owner.id,
            "owner_email": owner.email,
            "owner_name": owner.full_name,
            "profile_name": profile.display_name,
            "platform": account.platform,
            "handle": account.handle,
            "followers_count": account.followers_count,
            "is_connected": account.is_connected,
            "has_credential": cred is not None,
            "token_expires_at": cred.expires_at.isoformat() if cred and cred.expires_at else None,
            "last_synced_at": account.last_synced_at.isoformat() if account.last_synced_at else None,
            "created_at": account.created_at.isoformat(),
        })
    return {"accounts": items}


@router.post("/social-accounts/{social_account_id}/toggle")
def toggle_social_account(
    social_account_id: int,
    request: Request,
    admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    account = db.get(SocialAccount, social_account_id)
    if account is None:
        raise HTTPException(status_code=404, detail="Social account not found.")
    account.is_connected = not bool(account.is_connected)
    action = "admin.integration_enabled" if account.is_connected else "admin.integration_disabled"
    record_audit(db, admin, action, target_type="social_account", target_id=account.id, details={"platform": account.platform, "handle": account.handle}, request=request)
    db.commit()
    return {"id": account.id, "is_connected": account.is_connected}


@router.get("/sync-jobs")
def list_sync_jobs(
    platform: str | None = Query(default=None, max_length=30),
    job_status: str | None = Query(default=None, alias="status", max_length=30),
    limit: int = Query(default=100, ge=1, le=500),
    _admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    query = db.query(SyncJob)
    if platform:
        query = query.filter(SyncJob.platform.ilike(platform.strip()))
    if job_status:
        query = query.filter(SyncJob.status == job_status.strip())
    jobs = query.order_by(SyncJob.created_at.desc()).limit(limit).all()
    return {
        "jobs": [
            {
                "id": j.id,
                "user_id": j.user_id,
                "social_account_id": j.social_account_id,
                "platform": j.platform,
                "trigger_type": j.trigger_type,
                "status": j.status,
                "records_processed": j.records_processed,
                "records_failed": j.records_failed,
                "error_category": j.error_category,
                "error_details": j.error_details,
                "retry_count": j.retry_count,
                "started_at": j.started_at.isoformat(),
                "ended_at": j.ended_at.isoformat() if j.ended_at else None,
            }
            for j in jobs
        ]
    }


@router.post("/sync-jobs/{job_id}/retry")
def retry_sync_job(
    job_id: int,
    request: Request,
    admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    job = db.get(SyncJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Sync job not found.")
    job.status = "pending"
    job.retry_count = int(job.retry_count or 0) + 1
    job.error_category = None
    job.error_details = None
    record_audit(db, admin, "admin.sync_retry_triggered", target_type="sync_job", target_id=job.id, details={"platform": job.platform}, request=request)
    db.commit()
    return {"id": job.id, "status": job.status, "retry_count": job.retry_count}


@router.post("/sync-jobs/{job_id}/cancel")
def cancel_sync_job(
    job_id: int,
    request: Request,
    admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    job = db.get(SyncJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Sync job not found.")
    if job.status not in ("pending", "running"):
        raise HTTPException(status_code=409, detail="Only pending or running jobs can be cancelled.")
    job.status = "cancelled"
    job.ended_at = datetime.now(timezone.utc)
    record_audit(db, admin, "admin.sync_cancelled", target_type="sync_job", target_id=job.id, details={"platform": job.platform}, request=request)
    db.commit()
    return {"id": job.id, "status": job.status}


@router.get("/system-health")
def system_health(
    _admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    failed_jobs = int(db.query(func.count(SyncJob.id)).filter(SyncJob.status == "failed").scalar() or 0)
    open_errors = int(db.query(func.count(ApplicationError.id)).filter(ApplicationError.resolution_status == "open").scalar() or 0)
    from app.routers.integrations import _provider_configuration_status
    providers = _provider_configuration_status().get("providers", [])
    return {
        "api_status": "healthy",
        "database_status": "healthy" if db_ok else "critical",
        "scheduler_status": "healthy",
        "failed_sync_jobs": failed_jobs,
        "open_errors": open_errors,
        "providers": [{"id": p["id"], "name": p["name"], "configured": p["configured"]} for p in providers],
    }


@router.get("/errors")
def list_application_errors(
    severity: str | None = Query(default=None, max_length=20),
    platform: str | None = Query(default=None, max_length=30),
    limit: int = Query(default=100, ge=1, le=500),
    _admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    query = db.query(ApplicationError)
    if severity:
        query = query.filter(ApplicationError.severity == severity.strip())
    if platform:
        query = query.filter(ApplicationError.platform.ilike(platform.strip()))
    rows = query.order_by(ApplicationError.created_at.desc()).limit(limit).all()
    return {
        "errors": [
            {
                "id": e.id,
                "severity": e.severity,
                "component": e.component,
                "user_id": e.user_id,
                "platform": e.platform,
                "correlation_id": e.correlation_id,
                "error_category": e.error_category,
                "message": e.message,
                "resolution_status": e.resolution_status,
                "resolution_note": e.resolution_note,
                "created_at": e.created_at.isoformat(),
            }
            for e in rows
        ]
    }


@router.patch("/errors/{error_id}")
def update_application_error(
    error_id: int,
    payload: ErrorResolutionRequest,
    request: Request,
    admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    err = db.get(ApplicationError, error_id)
    if err is None:
        raise HTTPException(status_code=404, detail="Error record not found.")
    err.resolution_status = payload.resolution_status
    if payload.resolution_note is not None:
        err.resolution_note = payload.resolution_note
    if payload.resolution_status == "resolved":
        err.resolved_by_user_id = admin.id
        err.resolved_at = datetime.now(timezone.utc)
    record_audit(db, admin, "admin.error_updated", target_type="application_error", target_id=err.id, details={"status": err.resolution_status}, request=request)
    db.commit()
    return {"id": err.id, "resolution_status": err.resolution_status, "resolution_note": err.resolution_note}


@router.get("/notifications")
def list_admin_notifications(
    _admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    rows = db.query(AdminNotification).order_by(AdminNotification.created_at.desc()).limit(100).all()
    return {
        "notifications": [
            {
                "id": n.id,
                "severity": n.severity,
                "title": n.title,
                "message": n.message,
                "category": n.category,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat(),
            }
            for n in rows
        ]
    }


@router.post("/notifications/{notification_id}/read")
def mark_admin_notification_read(
    notification_id: int,
    _admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    n = db.get(AdminNotification, notification_id)
    if n is None:
        raise HTTPException(status_code=404, detail="Notification not found.")
    n.is_read = True
    db.commit()
    return {"id": n.id, "is_read": True}


@router.get("/security")
def admin_security_overview(
    _admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    sessions = db.query(UserSession).order_by(UserSession.last_seen_at.desc()).limit(100).all()
    sec_events = (
        db.query(AuditLog)
        .filter(AuditLog.action.in_(("auth.login_failed", "admin.password_reset", "admin.sessions_revoked", "admin.user_suspended")))
        .order_by(AuditLog.created_at.desc())
        .limit(50)
        .all()
    )
    return {
        "sessions": [
            {
                "id": s.id,
                "user_id": s.user_id,
                "ip_address": s.ip_address,
                "user_agent": s.user_agent,
                "is_active": s.is_active,
                "created_at": s.created_at.isoformat(),
                "last_seen_at": s.last_seen_at.isoformat(),
            }
            for s in sessions
        ],
        "security_events": [
            {
                "id": e.id,
                "action": e.action,
                "actor_email": e.actor_email,
                "details": e.details or {},
                "created_at": e.created_at.isoformat(),
            }
            for e in sec_events
        ],
    }


@router.get("/config")
def get_platform_config(
    _admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    row = db.get(PlatformSetting, "operational")
    defaults = PlatformConfigRequest().model_dump()
    if row is not None and isinstance(row.value, dict):
        defaults.update(row.value)
    return defaults


@router.put("/config")
def update_platform_config(
    payload: PlatformConfigRequest,
    request: Request,
    admin: User = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    row = db.get(PlatformSetting, "operational")
    data = payload.model_dump()
    if row is None:
        row = PlatformSetting(key="operational", value=data, updated_by_user_id=admin.id)
        db.add(row)
    else:
        row.value = data
        row.updated_by_user_id = admin.id
    record_audit(db, admin, "admin.config_updated", target_type="platform_setting", target_id=None, details=data, request=request)
    db.commit()
    return data
