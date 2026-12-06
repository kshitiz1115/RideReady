from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.db.models import Booking, RecurringBooking, RideAssignment, RideOccurrence
from app.db.models.enums import (
    AssignmentStatus,
    BookingStatus,
    RecurringBookingStatus,
    RideOccurrenceStatus,
)
from app.db.session import SessionLocal
from app.services.matching import (
    create_offer,
    discover_candidates,
    expire_offers,
    target_for_booking,
    target_for_occurrence,
)
from app.tasks.celery_app import celery_app


def _already_attempted(db: Session, *, booking_id=None, occurrence_id=None) -> set:
    query = select(RideAssignment.driver_profile_id)
    query = query.where(RideAssignment.booking_id == booking_id) if booking_id else query.where(
        RideAssignment.ride_occurrence_id == occurrence_id)
    return set(db.scalars(query))


def _has_open_assignment(db: Session, *, booking_id=None, occurrence_id=None) -> bool:
    query = select(RideAssignment.id).where(
        RideAssignment.status.in_([AssignmentStatus.OFFERED, AssignmentStatus.ACCEPTED]))
    query = query.where(RideAssignment.booking_id == booking_id) if booking_id else query.where(
        RideAssignment.ride_occurrence_id == occurrence_id)
    return db.scalar(query.limit(1)) is not None


def _offer_next(db: Session, item, target) -> bool:
    key = {"booking_id": item.id} if isinstance(item, Booking) else {"occurrence_id": item.id}
    if _has_open_assignment(db, **key):
        return False
    excluded = _already_attempted(db, **key)
    candidate = next(iter(discover_candidates(db, target, excluded)), None)
    if candidate is None:
        return False
    try:
        create_offer(db, target, candidate.driver_profile_id, candidate.vehicle_id, actor=None,
                     exclude_driver_ids=excluded)
    except HTTPException:
        db.rollback()
        return False
    return True


@celery_app.task(name="app.tasks.matching.process_pending_rides")
def process_pending_rides() -> int:
    settings = get_settings()
    now = datetime.now(UTC)
    horizon = now + timedelta(days=settings.booking_occurrence_horizon_days)
    with SessionLocal() as db:
        expired = expire_offers(db)
        matched = 0
        bookings = db.scalars(select(Booking).where(
            Booking.status == BookingStatus.REQUESTED,
            Booking.driver_profile_id.is_(None),
            Booking.scheduled_at > now,
            Booking.scheduled_at <= horizon,
        ).order_by(Booking.scheduled_at).limit(100)).all()
        for item in bookings:
            target = target_for_booking(item, settings.matching_default_ride_duration_minutes)
            matched += _offer_next(db, item, target)
        occurrences = db.scalars(select(RideOccurrence).join(
            RecurringBooking, RecurringBooking.id == RideOccurrence.recurring_booking_id
        ).where(
            RideOccurrence.status == RideOccurrenceStatus.SCHEDULED,
            RideOccurrence.driver_profile_id.is_(None),
            RideOccurrence.scheduled_at > now,
            RideOccurrence.scheduled_at <= horizon,
            RecurringBooking.status == RecurringBookingStatus.ACTIVE,
        ).options(selectinload(RideOccurrence.recurring_booking)).order_by(RideOccurrence.scheduled_at).limit(100)).all()
        for item in occurrences:
            target = target_for_occurrence(item, settings.matching_default_ride_duration_minutes)
            matched += _offer_next(db, item, target)
        return matched + expired
