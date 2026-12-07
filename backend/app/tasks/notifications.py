from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select

from app.core.config import get_settings
from app.db.models import (
    Booking,
    NotificationOutbox,
    PassengerProfile,
    RecurringBooking,
    RideOccurrence,
    Subscription,
)
from app.db.models.enums import BookingStatus, RideOccurrenceStatus, SubscriptionStatus
from app.db.session import SessionLocal
from app.services.notifications import enqueue_notification, process_outbox_row
from app.tasks.celery_app import celery_app


@celery_app.task(name="app.tasks.notifications.process_outbox")
def process_outbox() -> dict[str, int]:
    processed = failed = 0
    with SessionLocal() as db:
        ids = list(
            db.scalars(
                select(NotificationOutbox.id)
                .where(
                    NotificationOutbox.status.in_(["pending", "processing"]),
                    NotificationOutbox.next_attempt_at <= datetime.now(UTC),
                    or_(
                        NotificationOutbox.locked_until.is_(None),
                        NotificationOutbox.locked_until < datetime.now(UTC),
                    ),
                )
                .order_by(NotificationOutbox.created_at)
                .limit(100)
            )
        )
        for row_id in ids:
            if process_outbox_row(db, row_id):
                processed += 1
            else:
                failed += 1
    return {"processed": processed, "failed_or_skipped": failed}


@celery_app.task(name="app.tasks.notifications.enqueue_ride_reminders")
def enqueue_ride_reminders() -> int:
    now = datetime.now(UTC)
    end = now + timedelta(minutes=get_settings().notification_reminder_window_minutes)
    count = 0
    with SessionLocal() as db:
        bookings = db.scalars(
            select(Booking).where(
                Booking.scheduled_at > now,
                Booking.scheduled_at <= end,
                Booking.status.not_in(
                    [BookingStatus.CANCELLED, BookingStatus.COMPLETED, BookingStatus.NO_SHOW]
                ),
            )
        ).all()
        for booking in bookings:
            passenger = db.get(PassengerProfile, booking.passenger_profile_id)
            if passenger:
                enqueue_notification(
                    db,
                    user_id=passenger.user_id,
                    category="reminder",
                    event_type="ride.upcoming_reminder",
                    event_key=f"reminder:booking:{booking.id}",
                    title="Upcoming ride",
                    message=f"Your ride is scheduled for {booking.scheduled_at.isoformat()}.",
                    related_entity_type="booking",
                    related_entity_id=booking.id,
                )
                count += 1
        occurrences = db.scalars(
            select(RideOccurrence).where(
                RideOccurrence.scheduled_at > now,
                RideOccurrence.scheduled_at <= end,
                RideOccurrence.status == RideOccurrenceStatus.SCHEDULED,
            )
        ).all()
        for occurrence in occurrences:
            rule = db.get(RecurringBooking, occurrence.recurring_booking_id)
            if rule and rule.status.value == "active":
                passenger = db.get(PassengerProfile, rule.passenger_profile_id)
                if passenger:
                    enqueue_notification(
                        db,
                        user_id=passenger.user_id,
                        category="reminder",
                        event_type="ride.upcoming_reminder",
                        event_key=f"reminder:occurrence:{occurrence.id}",
                        title="Upcoming scheduled ride",
                        message=f"Your recurring ride is scheduled for {occurrence.scheduled_at.isoformat()}.",
                        related_entity_type="ride_occurrence",
                        related_entity_id=occurrence.id,
                    )
                    count += 1
        renewals = db.scalars(
            select(Subscription).where(
                Subscription.next_renewal_at > now,
                Subscription.next_renewal_at <= end,
                Subscription.status.in_([
                    SubscriptionStatus.ACTIVE,
                    SubscriptionStatus.PAST_DUE,
                    SubscriptionStatus.GRACE_PERIOD,
                ]),
                Subscription.cancel_at_period_end.is_(False),
            )
        ).all()
        for subscription in renewals:
            enqueue_notification(
                db,
                user_id=subscription.user_id,
                category="reminder",
                event_type="subscription.renewal_approaching",
                event_key=f"reminder:renewal:{subscription.id}:{subscription.next_renewal_at.isoformat()}",
                title="Subscription renewal approaching",
                message=f"Your subscription renewal is scheduled for {subscription.next_renewal_at.isoformat()}.",
                related_entity_type="subscription",
                related_entity_id=subscription.id,
            )
            count += 1
        db.commit()
    return count
