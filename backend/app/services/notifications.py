"""Transactional notification intent, durable in-app delivery, and channel providers."""
from __future__ import annotations

import logging
import smtplib
import ssl
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Notification, NotificationOutbox, NotificationPreference, User

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 6


class DevelopmentEmailProvider:
    """Safe logger that explicitly does not send messages."""

    def send(self, user: User, row: NotificationOutbox) -> dict:
        logger.info("simulated_email recipient=%s event=%s", _masked(user.email), row.event_type)
        return {"provider": "development_logger", "outcome": "simulated"}


class SMTPEmailProvider:
    """Configured SMTP adapter; successful submission means server accepted the message."""

    def send(self, user: User, row: NotificationOutbox) -> dict:
        settings = get_settings()
        if not user.email:
            return {"provider": "smtp", "outcome": "skipped_no_address"}
        msg = EmailMessage()
        msg["Subject"] = row.title
        msg["From"] = settings.email_from_address
        msg["To"] = user.email
        msg.set_content(row.message)
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as client:
            client.starttls(context=ssl.create_default_context())
            if settings.smtp_username:
                client.login(settings.smtp_username, settings.smtp_password)
            client.send_message(msg)
        return {"provider": "smtp", "outcome": "accepted"}


def enqueue_notification(
    db: Session,
    *,
    user_id: UUID,
    category: str,
    event_type: str,
    event_key: str,
    title: str,
    message: str,
    related_entity_type: str | None = None,
    related_entity_id: UUID | None = None,
) -> None:
    """Insert an idempotent outbox row in the caller's business transaction; never commits."""
    db.execute(
        insert(NotificationOutbox)
        .values(
            event_key=event_key,
            user_id=user_id,
            category=category,
            event_type=event_type,
            title=title,
            message=message,
            related_entity_type=related_entity_type,
            related_entity_id=related_entity_id,
            status="pending",
            attempt_count=0,
            next_attempt_at=datetime.now(UTC),
        )
        .on_conflict_do_nothing(index_elements=[NotificationOutbox.event_key])
    )


def enqueue_for_roles(db: Session, *, roles: tuple[str, ...], **event) -> None:
    """Target role holders without exposing the roles mechanism to feature services."""
    from app.db.models import UserRoleAssignment

    users = db.scalars(select(UserRoleAssignment.user_id).where(UserRoleAssignment.role.in_(roles)))
    for user_id in set(users):
        recipient_event = {**event, "event_key": f"{event['event_key']}:{user_id}"}
        enqueue_notification(
            db, user_id=user_id, **recipient_event
        )


def _masked(email: str) -> str:
    name, _, domain = email.partition("@")
    return f"{name[:1]}***@{domain}" if domain else "***"


def _send_email(user: User, row: NotificationOutbox) -> dict:
    settings = get_settings()
    if settings.environment.lower() not in {"production", "prod"}:
        return DevelopmentEmailProvider().send(user, row)
    return SMTPEmailProvider().send(user, row)


def process_outbox_row(db: Session, row_id: UUID) -> bool:
    """Process one row at-least-once; unique event keys make in-app persistence idempotent."""
    row = db.scalar(
        select(NotificationOutbox)
        .where(NotificationOutbox.id == row_id)
        .with_for_update(skip_locked=True)
    )
    if row is None or row.status in {"processed", "dead"}:
        return False
    now = datetime.now(UTC)
    if row.status == "processing" and row.locked_until and row.locked_until > now:
        return False
    if row.next_attempt_at > now:
        return False
    row.attempt_count += 1
    row.status = "processing"
    row.locked_until = now + timedelta(minutes=5)
    db.commit()
    try:
        row = db.get(NotificationOutbox, row_id)
        if row is None:
            return False
        user = db.get(User, row.user_id)
        if user is None:
            row.status, row.processed_at = "dead", now
            row.last_error = "Recipient no longer exists."
            db.commit()
            return False
        preference = db.scalar(
            select(NotificationPreference).where(NotificationPreference.user_id == user.id)
        )
        in_app = preference is None or preference.in_app_enabled or row.category == "safety"
        email_requested = (
            preference is not None
            and preference.email_enabled
            and _category_enabled(preference, row.category)
        )
        if in_app:
            db.execute(
                insert(Notification)
                .values(
                    user_id=row.user_id,
                    event_key=row.event_key,
                    category=row.category,
                    event_type=row.event_type,
                    title=row.title,
                    message=row.message,
                    related_entity_type=row.related_entity_type,
                    related_entity_id=row.related_entity_id,
                    delivery_metadata={"in_app": "persisted"},
                )
                .on_conflict_do_nothing(index_elements=[Notification.event_key])
            )
        # Persist the primary in-app channel before attempting external email.
        db.commit()
        if email_requested:
            row.provider_outcome = {
                "email": _send_email(user, row),
                "in_app": "persisted" if in_app else "disabled",
            }
        else:
            row.provider_outcome = {
                "email": "not_requested",
                "in_app": "persisted" if in_app else "disabled",
            }
        row.status, row.processed_at, row.locked_until, row.last_error = (
            "processed",
            now,
            None,
            None,
        )
        db.commit()
        return True
    except (smtplib.SMTPException, OSError, RuntimeError, SQLAlchemyError) as exc:
        db.rollback()
        row = db.get(NotificationOutbox, row_id)
        if row is None:
            return False
        row.last_error = type(exc).__name__
        row.locked_until = None
        if row.attempt_count >= MAX_ATTEMPTS:
            row.status, row.processed_at = "dead", datetime.now(UTC)
        else:
            row.status = "pending"
            row.next_attempt_at = datetime.now(UTC) + timedelta(
                seconds=min(3600, 30 * (2 ** (row.attempt_count - 1)))
            )
        db.commit()
        logger.warning("notification_delivery_failed id=%s attempt=%s", row_id, row.attempt_count)
        return False


def _category_enabled(preference: NotificationPreference, category: str) -> bool:
    return {
        "booking": preference.booking_updates,
        "assignment": preference.assignment_updates,
        "billing": preference.billing_updates,
        "reminder": preference.reminders,
        "safety": True,
    }.get(category, True)


def get_preferences(db: Session, user_id: UUID) -> NotificationPreference:
    preference = db.scalar(
        select(NotificationPreference).where(NotificationPreference.user_id == user_id)
    )
    if preference is None:
        db.execute(
            insert(NotificationPreference)
            .values(user_id=user_id)
            .on_conflict_do_nothing(index_elements=[NotificationPreference.user_id])
        )
        db.commit()
        preference = db.scalar(
            select(NotificationPreference).where(NotificationPreference.user_id == user_id)
        )
    if preference is None:
        raise RuntimeError("Notification preferences could not be initialized.")
    return preference
