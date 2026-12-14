import os
from typing import Optional
from fastapi import APIRouter, Header, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from database import engine
from auth_helper import get_authenticated_user

router = APIRouter(prefix="/api/admin", tags=["Admin"])


class UserStatusUpdate(BaseModel):
    is_active: bool


class UserRoleUpdate(BaseModel):
    role: str = Field(pattern="^(creator|agency|marketing_team|admin)$")


@router.get("/dashboard")
def get_admin_dashboard(
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)
    if user["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required.",
        )

    with engine.connect() as connection:
        # User counts by role
        user_counts = connection.execute(text("""
            SELECT 
                COUNT(*) as total_users,
                COUNT(CASE WHEN role = 'creator' THEN 1 END) as creators,
                COUNT(CASE WHEN role = 'agency' THEN 1 END) as agencies,
                COUNT(CASE WHEN role = 'marketing_team' THEN 1 END) as marketing_teams,
                COUNT(CASE WHEN role = 'admin' THEN 1 END) as admins,
                COUNT(CASE WHEN is_active = TRUE THEN 1 END) as active_users,
                COUNT(CASE WHEN is_active = FALSE THEN 1 END) as inactive_users
            FROM users
        """)).mappings().one()

        # Campaigns
        campaign_counts = connection.execute(text("""
            SELECT 
                COUNT(*) as total_campaigns,
                COUNT(CASE WHEN status = 'active' THEN 1 END) as active_campaigns,
                COALESCE(SUM(total_budget), 0) as total_budget
            FROM campaigns
        """)).mappings().one()

        # Revenue
        revenue_sum = connection.execute(text("""
            SELECT COALESCE(SUM(amount), 0) FROM revenue
        """)).scalar_one()

        # Organizations
        org_count = connection.execute(text("""
            SELECT COUNT(*) FROM organizations
        """)).scalar_one()

        # Recent platform activity
        recent_activity = connection.execute(text("""
            SELECT 
                n.notification_id as id,
                n.message as activity,
                n.type,
                n.created_at,
                u.name as actor
            FROM notifications n
            JOIN users u ON u.user_id = n.user_id
            ORDER BY n.created_at DESC
            LIMIT 10
        """)).mappings().all()

        return {
            "stats": {
                "total_users": int(user_counts["total_users"]),
                "creators": int(user_counts["creators"]),
                "agencies": int(user_counts["agencies"]),
                "marketing_teams": int(user_counts["marketing_teams"]),
                "admins": int(user_counts["admins"]),
                "active_users": int(user_counts["active_users"]),
                "inactive_users": int(user_counts["inactive_users"]),
                "total_campaigns": int(campaign_counts["total_campaigns"]),
                "active_campaigns": int(campaign_counts["active_campaigns"]),
                "total_budget": float(campaign_counts["total_budget"]),
                "total_revenue": float(revenue_sum),
                "total_organizations": int(org_count),
                "system_status": "Operational",
            },
            "activity": [dict(a) for a in recent_activity],
        }


@router.get("/users")
def list_users(
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)
    if user["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required.",
        )

    with engine.connect() as connection:
        rows = connection.execute(text("""
            SELECT 
                u.user_id,
                u.name,
                u.email,
                u.role,
                u.is_active,
                u.created_at,
                u.updated_at,
                c.creator_name,
                o.organization_name
            FROM users u
            LEFT JOIN creators c ON c.user_id = u.user_id
            LEFT JOIN organization_members om ON om.user_id = u.user_id
            LEFT JOIN organizations o ON o.organization_id = om.organization_id
            ORDER BY u.created_at DESC
        """)).mappings().all()

        return {"count": len(rows), "users": [dict(r) for r in rows]}


@router.patch("/users/{user_id}/status")
def update_user_status(
    user_id: int,
    data: UserStatusUpdate,
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)
    if user["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required.",
        )

    if user["user_id"] == user_id:
        raise HTTPException(
            status_code=400,
            detail="You cannot deactivate your own administrator account.",
        )

    with engine.begin() as connection:
        res = connection.execute(
            text("""
                UPDATE users
                SET is_active = :is_active, updated_at = CURRENT_TIMESTAMP
                WHERE user_id = :user_id
                RETURNING user_id, name, email, role, is_active
            """),
            {"is_active": data.is_active, "user_id": user_id},
        ).mappings().first()

        if not res:
            raise HTTPException(status_code=404, detail="User not found.")

        # Notification
        status_text = "activated" if data.is_active else "deactivated"
        connection.execute(
            text("""
                INSERT INTO notifications (user_id, message, type)
                VALUES (:user_id, :message, 'account_status')
            """),
            {
                "user_id": user_id,
                "message": f"Your CreatorIQ account was {status_text} by an administrator.",
            },
        )

        return {"message": f"User account {status_text}.", "user": dict(res)}


@router.patch("/users/{user_id}/role")
def update_user_role(
    user_id: int,
    data: UserRoleUpdate,
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required.")

    with engine.begin() as connection:
        res = connection.execute(
            text("""
                UPDATE users
                SET role = :role, updated_at = CURRENT_TIMESTAMP
                WHERE user_id = :user_id
                RETURNING user_id, name, email, role, is_active
            """),
            {"role": data.role, "user_id": user_id},
        ).mappings().first()

        if not res:
            raise HTTPException(status_code=404, detail="User not found.")

        return {"message": f"User role updated to {data.role}.", "user": dict(res)}
