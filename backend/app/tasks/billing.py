from app.db.session import SessionLocal
from app.services.billing import process_due_renewals
from app.tasks.celery_app import celery_app


@celery_app.task(name="app.tasks.billing.process_due_renewals")
def process_due_renewals_task() -> dict[str, int]:
    db = SessionLocal()
    try:
        return process_due_renewals(db)
    finally:
        db.close()
