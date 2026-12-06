from app.core.config import get_settings
from app.db.session import SessionLocal
from app.services.bookings import generate_occurrences
from app.tasks.celery_app import celery_app


@celery_app.task(name="app.tasks.bookings.generate_recurring_occurrences")
def generate_recurring_occurrences() -> int:
    with SessionLocal() as db:
        return generate_occurrences(db, horizon_days=get_settings().booking_occurrence_horizon_days)
