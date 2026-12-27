"""Preference-aware in-app notification creation.

Every notification emitted for a user passes through :func:`notification_allowed`
so the toggles the user controls in Account Settings actually take effect at
emit time. ``pref_key=None`` categories (for example, security-relevant events)
are always delivered.

An optional best-effort external dispatcher mirrors new notifications to a
webhook or SMTP email when configured. When neither channel is configured the
dispatcher logs a structured line and delivery stays in-app only — missing
credentials are never an error.
"""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.models import CreatorProfile, Notification, User

logger = logging.getLogger("creatoriq.notifications")

# Maps a user-facing preference toggle (see account.DEFAULT_NOTIFICATION_PREFERENCES)
# to the notification categories it controls.
PREFERENCE_CATEGORIES: dict[str, tuple[str, ...]] = {
    "access_requests": ("access", "workspace"),
    "access_decisions": ("access", "workspace"),
    "reports": ("report",),
    "revenue": ("revenue",),
    "sync_failures": ("sync",),
    "security": ("security",),
}

CATEGORY_DEFAULT: dict[str, str | None] = {
    "access": "access_requests",
    "workspace": "access_requests",
    "report": "reports",
    "revenue": "revenue",
    "sync": "sync_failures",
    "security": "security",  # security events default to on and are not muted
    "performance": None,
}

ALWAYS_DELIVERED = {"security"}


def notification_allowed(user: User, category: str | None, pref_key: str | None = None) -> bool:
    """Return whether this user should receive a notification in ``category``.

    ``pref_key`` overrides the category-derived key so an emitter can decide
    which toggle applies (for example, an access *decision* maps to
    ``access_decisions`` while an access *request* maps to ``access_requests``).
    """
    if category in ALWAYS_DELIVERED:
        return True
    key = pref_key or CATEGORY_DEFAULT.get(category or "", None)
    if key is None:
        return True
    prefs = user.notification_preferences or {}
    return bool(prefs.get(key, True))


def create_notification(
    db: Session,
    *,
    user: User | None = None,
    profile: CreatorProfile | None = None,
    title: str,
    message: str,
    category: str,
    link: str | None = None,
    pref_key: str | None = None,
) -> Notification | None:
    """Create a notification for a user or creator profile if not muted.

    Exactly one of ``user`` / ``profile`` must be provided. Returns the created
    row, or ``None`` when the recipient disabled this notification category.
    """
    recipient: User | None = user
    if recipient is None and profile is not None:
        recipient = profile.user
    if recipient is None:
        return None
    if not notification_allowed(recipient, category, pref_key):
        return None
    notification = Notification(
        creator_profile_id=profile.id if profile is not None else None,
        user_id=user.id if (user is not None and profile is None) else None,
        title=title,
        message=message,
        category=category,
        link=link,
    )
    db.add(notification)
    deliver_external(
        recipient=recipient,
        title=title,
        message=message,
        category=category,
    )
    return notification


def deliver_external(
    *,
    recipient: User | None,
    title: str,
    message: str,
    category: str,
) -> None:
    """Best-effort webhook/email mirror of an in-app notification.

    Webhook takes priority when configured; SMTP is the fallback. Any delivery
    failure is logged and swallowed so a broken external channel can never
    break notification creation or a request. When nothing is configured a
    single structured log line records the in-app-only decision.
    """
    timeout = settings.notification_delivery_timeout_seconds

    if settings.notification_webhook_url:
        try:
            with httpx.Client(timeout=timeout) as client:
                response = client.post(
                    settings.notification_webhook_url,
                    json={
                        "title": title,
                        "message": message,
                        "category": category,
                        "recipient_email": recipient.email if recipient else None,
                    },
                )
                response.raise_for_status()
            return
        except Exception as exc:  # noqa: BLE001 - delivery must never raise
            logger.warning(
                "Notification webhook delivery failed: %s", exc
            )

    if settings.smtp_host:
        try:
            email = EmailMessage()
            email["Subject"] = f"CreatorIQ: {title}"
            email["From"] = settings.notifications_from_email
            email["To"] = recipient.email if recipient else ""
            email.set_content(
                f"{message}\n\nCategory: {category}\n"
                "Sent from the CreatorIQ workspace."
            )

            with smtplib.SMTP(
                settings.smtp_host, settings.smtp_port, timeout=timeout
            ) as server:
                server.starttls()
                if settings.smtp_username and settings.smtp_password:
                    server.login(
                        settings.smtp_username, settings.smtp_password
                    )
                server.send_message(email)
            return
        except Exception as exc:  # noqa: BLE001 - delivery must never raise
            logger.warning("Notification email delivery failed: %s", exc)

    logger.info(
        "No external notification channel configured; delivered in-app only "
        "(category=%s, title=%s)",
        category,
        title,
    )
