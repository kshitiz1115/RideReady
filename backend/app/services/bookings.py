import calendar
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException, status
from geoalchemy2 import Geometry, WKTElement
from sqlalchemy import cast, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Booking, PassengerProfile, RecurringBooking, RideOccurrence, User
from app.db.models.enums import (
    BookingStatus,
    RecurrenceFrequency,
    RecurringBookingStatus,
    RideOccurrenceStatus,
)
from app.schemas.bookings import BookingRead, BookingWrite, Coordinates, RecurringBookingWrite
from app.services.billing import release_usage, subscription_for_ride
from app.services.matching import cancel_ride_assignments
from app.services.notifications import enqueue_notification


def passenger_for_user(db: Session, user: User) -> PassengerProfile:
    profile = db.scalar(select(PassengerProfile).where(PassengerProfile.user_id == user.id))
    if profile is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "A passenger profile is required.")
    return profile


def point(coord: Coordinates) -> WKTElement:
    return WKTElement(f"POINT({coord.longitude} {coord.latitude})", srid=4326)


def booking_read(db: Session, booking: Booking) -> BookingRead:
    pickup_geom = cast(Booking.pickup_location, Geometry(srid=4326))
    dropoff_geom = cast(Booking.dropoff_location, Geometry(srid=4326))
    pickup = db.execute(
        select(func.ST_X(pickup_geom), func.ST_Y(pickup_geom)).where(Booking.id == booking.id)
    ).one()
    dropoff = db.execute(
        select(func.ST_X(dropoff_geom), func.ST_Y(dropoff_geom)).where(Booking.id == booking.id)
    ).one()
    return BookingRead(
        id=booking.id,
        status=booking.status,
        scheduled_at=booking.scheduled_at,
        pickup_label=booking.pickup_label,
        pickup=Coordinates(longitude=pickup[0], latitude=pickup[1]),
        dropoff_label=booking.dropoff_label,
        dropoff=Coordinates(longitude=dropoff[0], latitude=dropoff[1]),
        passenger_count=booking.passenger_count,
        accessibility_requirements=booking.accessibility_requirements,
        special_assistance_instructions=booking.special_assistance_instructions,
        notes=booking.passenger_notes,
        cancellation_reason=booking.cancellation_reason,
        subscription_id=booking.subscription_id,
        created_by_user_id=booking.created_by_user_id,
    )


def create_booking(db: Session, passenger: PassengerProfile, data: BookingWrite, created_by_user_id=None) -> BookingRead:
    now = datetime.now(UTC)
    if data.scheduled_at.astimezone(UTC) < now + timedelta(minutes=5):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "Ride must be scheduled at least 5 minutes ahead."
        )
    if data.subscription_id:
        subscription_for_ride(db, data.subscription_id, passenger.user_id)
    booking = Booking(
        passenger_profile_id=passenger.id,
        created_by_user_id=created_by_user_id,
        subscription_id=data.subscription_id,
        status=BookingStatus.REQUESTED,
        scheduled_at=data.scheduled_at.astimezone(UTC),
        pickup_label=data.pickup_label.strip(),
        pickup_location=point(data.pickup),
        dropoff_label=data.dropoff_label.strip(),
        dropoff_location=point(data.dropoff),
        passenger_count=data.passenger_count,
        accessibility_requirements=data.accessibility_requirements,
        special_assistance_instructions=data.special_assistance_instructions,
        passenger_notes=data.notes,
    )
    db.add(booking)
    db.flush()
    enqueue_notification(
        db,
        user_id=passenger.user_id,
        category="booking",
        event_type="booking.created",
        event_key=f"booking.created:{booking.id}",
        title="Ride request received",
        message=f"Your ride request for {booking.scheduled_at.isoformat()} was received.",
        related_entity_type="booking",
        related_entity_id=booking.id,
    )
    db.commit()
    db.refresh(booking)
    return booking_read(db, booking)


def create_recurring(
    db: Session, passenger: PassengerProfile, data: RecurringBookingWrite, created_by_user_id=None
) -> RecurringBooking:
    try:
        ZoneInfo(data.timezone_name)
    except ZoneInfoNotFoundError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Unknown IANA timezone.") from exc
    if data.subscription_id:
        subscription_for_ride(db, data.subscription_id, passenger.user_id)
    return RecurringBooking(
        passenger_profile_id=passenger.id,
        created_by_user_id=created_by_user_id,
        subscription_id=data.subscription_id,
        frequency=data.frequency,
        interval_count=data.interval_count,
        weekdays=sorted(data.weekdays) if data.weekdays else None,
        custom_rule=data.custom_rule,
        starts_on=data.starts_on,
        ends_on=data.ends_on,
        local_time=data.local_time,
        timezone_name=data.timezone_name,
        pickup_label=data.pickup_label.strip(),
        pickup_location=point(data.pickup),
        dropoff_label=data.dropoff_label.strip(),
        dropoff_location=point(data.dropoff),
        passenger_count=data.passenger_count,
        accessibility_requirements=data.accessibility_requirements,
        special_assistance_instructions=data.special_assistance_instructions,
        cancellation_cutoff_minutes=data.cancellation_cutoff_minutes,
    )


def update_recurring(
    db: Session, rule: RecurringBooking, data: RecurringBookingWrite
) -> RecurringBooking:
    replacement = create_recurring(db, rule.passenger_profile, data)
    replacement.id = rule.id
    now = datetime.now(UTC)
    future = db.scalars(
        select(RideOccurrence).where(
            RideOccurrence.recurring_booking_id == rule.id,
            RideOccurrence.scheduled_at > now,
            RideOccurrence.driver_profile_id.is_(None),
        )
    ).all()
    for field in (
        "frequency",
        "interval_count",
        "weekdays",
        "custom_rule",
        "starts_on",
        "ends_on",
        "local_time",
        "timezone_name",
        "pickup_label",
        "pickup_location",
        "dropoff_label",
        "dropoff_location",
        "passenger_count",
        "accessibility_requirements",
        "special_assistance_instructions",
        "cancellation_cutoff_minutes",
        "subscription_id",
    ):
        setattr(rule, field, getattr(replacement, field))

    horizon = (now + timedelta(days=get_settings().booking_occurrence_horizon_days)).date()
    wanted = set()
    zone = ZoneInfo(rule.timezone_name)
    for day in recurrence_dates(rule, now.date(), horizon):
        scheduled = occurrence_datetime(day, rule.local_time, zone)
        if scheduled and scheduled > now:
            wanted.add(scheduled)
    for occurrence in future:
        cancel_ride_assignments(db, "occurrence", occurrence.id, "Recurring schedule changed")
        if (
            occurrence.scheduled_at in wanted
            and occurrence.status is RideOccurrenceStatus.CANCELLED
            and occurrence.cancellation_reason == "Future schedule changed"
        ):
            occurrence.status = RideOccurrenceStatus.SCHEDULED
            occurrence.cancelled_at = None
            occurrence.cancellation_reason = None
        elif (
            occurrence.scheduled_at not in wanted
            and occurrence.status is RideOccurrenceStatus.SCHEDULED
        ):
            occurrence.status = RideOccurrenceStatus.CANCELLED
            occurrence.cancelled_at = now
            occurrence.cancellation_reason = "Future schedule changed"
    db.commit()
    db.refresh(rule)
    return rule


def _month_add(day: date, months: int, target_day: int | None = None) -> date:
    index = day.year * 12 + day.month - 1 + months
    year, month = divmod(index, 12)
    month += 1
    return date(year, month, min(target_day or day.day, calendar.monthrange(year, month)[1]))


def recurrence_dates(rule: RecurringBooking, start: date, end: date) -> list[date]:
    dates: list[date] = []
    current = max(start, rule.starts_on)
    limit = min(end, rule.ends_on) if rule.ends_on else end
    if current > limit:
        return dates
    freq = rule.frequency
    custom = rule.custom_rule or {}
    if freq is RecurrenceFrequency.DAILY:
        while current <= limit:
            if (current - rule.starts_on).days % rule.interval_count == 0:
                dates.append(current)
            current += timedelta(days=1)
    elif freq is RecurrenceFrequency.WEEKLY:
        while current <= limit:
            week = (current - rule.starts_on).days // 7
            if week % rule.interval_count == 0 and current.weekday() in rule.weekdays:
                dates.append(current)
            current += timedelta(days=1)
    elif freq is RecurrenceFrequency.MONTHLY:
        while current <= limit:
            months = (
                (current.year - rule.starts_on.year) * 12 + current.month - rule.starts_on.month
            )
            if months % rule.interval_count == 0 and current.day == rule.starts_on.day:
                dates.append(current)
            current += timedelta(days=1)
    else:
        unit, interval = custom["unit"], custom["interval"]
        if unit == "day":
            while current <= limit:
                if (current - rule.starts_on).days % interval == 0:
                    dates.append(current)
                current += timedelta(days=1)
        elif unit == "week":
            weekdays = set(custom["weekdays"])
            while current <= limit:
                if (
                    (current - rule.starts_on).days // 7
                ) % interval == 0 and current.weekday() in weekdays:
                    dates.append(current)
                current += timedelta(days=1)
        else:
            day_of_month = custom["day_of_month"]
            while current <= limit:
                months = (
                    (current.year - rule.starts_on.year) * 12 + current.month - rule.starts_on.month
                )
                if months % interval == 0 and current.day == min(
                    day_of_month, calendar.monthrange(current.year, current.month)[1]
                ):
                    dates.append(current)
                current += timedelta(days=1)
    return dates


def occurrence_datetime(day: date, local_time: time, zone: ZoneInfo) -> datetime | None:
    candidate = datetime.combine(day, local_time).replace(tzinfo=zone, fold=0)
    # Reject nonexistent wall times (DST spring-forward); for ambiguous times choose earlier offset.
    if candidate.astimezone(UTC).astimezone(zone).replace(tzinfo=None) != datetime.combine(
        day, local_time
    ):
        return None
    return candidate.astimezone(UTC)


def generate_occurrences(
    db: Session, *, horizon_days: int = 60, now: datetime | None = None
) -> int:
    now = now or datetime.now(UTC)
    rules = db.scalars(
        select(RecurringBooking).where(RecurringBooking.status == RecurringBookingStatus.ACTIVE)
    ).all()
    created = 0
    for rule in rules:
        zone = ZoneInfo(rule.timezone_name)
        today = now.astimezone(zone).date()
        horizon = (now + timedelta(days=horizon_days)).astimezone(zone).date()
        dates = recurrence_dates(rule, today, horizon)
        for day in dates:
            scheduled_at = occurrence_datetime(day, rule.local_time, zone)
            if scheduled_at is None or scheduled_at <= now:
                continue
            stmt = (
                insert(RideOccurrence)
                .values(
                    recurring_booking_id=rule.id,
                    scheduled_at=scheduled_at,
                    status=RideOccurrenceStatus.SCHEDULED,
                )
                .on_conflict_do_nothing(constraint="uq_occurrence_schedule_instance")
                .returning(RideOccurrence.id)
            )
            result = db.execute(stmt)
            created += len(result.fetchall())
    db.commit()
    return created


def cancel_booking(db: Session, booking: Booking, reason: str, *, override: bool = False) -> None:
    now = datetime.now(UTC)
    if booking.status in {BookingStatus.CANCELLED, BookingStatus.COMPLETED, BookingStatus.NO_SHOW}:
        raise HTTPException(status.HTTP_409_CONFLICT, "This booking can no longer be cancelled.")
    if not override and booking.scheduled_at - now < timedelta(
        minutes=get_settings().booking_cancellation_cutoff_minutes
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, "Cancellation deadline has passed.")
    booking.status = BookingStatus.CANCELLED
    booking.cancelled_at = now
    booking.cancellation_reason = reason.strip()
    cancel_ride_assignments(db, "booking", booking.id, reason)
    release_usage(db, booking_id=booking.id)
    from app.db.models import PassengerProfile

    passenger = db.get(PassengerProfile, booking.passenger_profile_id)
    if passenger:
        enqueue_notification(
            db,
            user_id=passenger.user_id,
            category="booking",
            event_type="booking.cancelled",
            event_key=f"booking.cancelled:{booking.id}",
            title="Ride cancelled",
            message="Your ride booking was cancelled.",
            related_entity_type="booking",
            related_entity_id=booking.id,
        )
    db.commit()
