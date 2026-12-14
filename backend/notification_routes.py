import os
from typing import Optional
from fastapi import APIRouter, Header, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from database import engine
from auth_helper import get_authenticated_user

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])


class NotificationCreate(BaseModel):
    message: str = Field(min_length=1, max_length=500)
    type: str = Field(default="info", max_length=50)
    user_id: Optional[int] = None


@router.get("")
def list_notifications(
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)

    with engine.connect() as connection:
        result = connection.execute(
            text("""
                SELECT notification_id, user_id, message, type, is_read, created_at
                FROM notifications
                WHERE user_id = :user_id
                ORDER BY created_at DESC
                LIMIT 50
            """),
            {"user_id": user["user_id"]},
        )
        notifications = [dict(row) for row in result.mappings().all()]

        unread_count = connection.execute(
            text("""
                SELECT COUNT(*)
                FROM notifications
                WHERE user_id = :user_id AND is_read = FALSE
            """),
            {"user_id": user["user_id"]},
        ).scalar_one()

    return {
        "count": len(notifications),
        "unread_count": unread_count,
        "notifications": notifications,
    }


@router.patch("/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)

    with engine.begin() as connection:
        result = connection.execute(
            text("""
                UPDATE notifications
                SET is_read = TRUE
                WHERE notification_id = :notification_id
                  AND user_id = :user_id
                RETURNING notification_id, is_read
            """),
            {
                "notification_id": notification_id,
                "user_id": user["user_id"],
            },
        ).mappings().first()

        if not result:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Notification not found.",
            )

    return {"message": "Notification marked as read.", "notification": dict(result)}


@router.post("/read-all")
def mark_all_notifications_read(
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)

    with engine.begin() as connection:
        connection.execute(
            text("""
                UPDATE notifications
                SET is_read = TRUE
                WHERE user_id = :user_id AND is_read = FALSE
            """),
            {"user_id": user["user_id"]},
        )

    return {"message": "All notifications marked as read."}


@router.post("")
def create_notification(
    data: NotificationCreate,
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)

    target_user_id = data.user_id if (data.user_id and user["role"] == "admin") else user["user_id"]

    with engine.begin() as connection:
        result = connection.execute(
            text("""
                INSERT INTO notifications (user_id, message, type)
                VALUES (:user_id, :message, :type)
                RETURNING notification_id, user_id, message, type, is_read, created_at
            """),
            {
                "user_id": target_user_id,
                "message": data.message,
                "type": data.type,
            },
        )
        row = dict(result.mappings().one())

    return {"message": "Notification created.", "notification": row}

