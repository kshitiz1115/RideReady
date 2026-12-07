from celery import Celery

from app.core.config import get_settings

settings = get_settings()
celery_app = Celery(
    "mobilitymate",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=[
        "app.tasks.bookings",
        "app.tasks.matching",
        "app.tasks.billing",
        "app.tasks.notifications",
    ],
)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    beat_schedule={
        "generate-booking-occurrences": {
            "task": "app.tasks.bookings.generate_recurring_occurrences",
            "schedule": settings.booking_occurrence_generation_interval_seconds,
        },
        "process-pending-ride-matching": {
            "task": "app.tasks.matching.process_pending_rides",
            "schedule": settings.matching_generation_interval_seconds,
        },
        "process-subscription-renewals": {
            "task": "app.tasks.billing.process_due_renewals",
            "schedule": settings.billing_renewal_interval_seconds,
        },
        "process-notification-outbox": {
            "task": "app.tasks.notifications.process_outbox",
            "schedule": settings.notification_outbox_interval_seconds,
        },
        "enqueue-upcoming-ride-reminders": {
            "task": "app.tasks.notifications.enqueue_ride_reminders",
            "schedule": settings.notification_reminder_interval_seconds,
        },
    },
)
