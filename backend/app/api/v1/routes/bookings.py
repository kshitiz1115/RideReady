from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import active_user, require_roles
from app.db.dependencies import get_db
from app.db.models import (
    Booking,
    CaregiverRelationship,
    PassengerProfile,
    RecurringBooking,
    RideOccurrence,
    User,
)
from app.db.models.enums import (
    BookingStatus,
    CaregiverPermission,
    InterfaceMode,
    RecurringBookingStatus,
    RelationshipStatus,
    RideOccurrenceStatus,
    UserRole,
)
from app.schemas.bookings import (
    BookingRead,
    BookingWrite,
    CancelWrite,
    OccurrenceRead,
    RecurringBookingRead,
    RecurringBookingWrite,
)
from app.services.billing import release_usage
from app.services.bookings import (
    booking_read,
    cancel_booking,
    create_booking,
    create_recurring,
    generate_occurrences,
    passenger_for_user,
    update_recurring,
)
from app.services.matching import cancel_ride_assignments
from app.services.notifications import enqueue_notification

router = APIRouter(tags=["bookings"])
passenger_user = require_roles(UserRole.PASSENGER)
admin_user = require_roles(UserRole.ADMIN)


def guardian_child_passenger(db: Session, guardian: User, child_user_id: UUID) -> PassengerProfile:
    child = db.scalar(select(User).where(User.id == child_user_id).options(selectinload(User.passenger_profile)))
    if child is None or child.passenger_profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Linked child account was not found.")
    passenger = child.passenger_profile
    if passenger.interface_mode is not InterfaceMode.CHILD:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "This child account is not in child mode.")
    relationship = db.scalar(select(CaregiverRelationship).where(
        CaregiverRelationship.passenger_profile_id == passenger.id,
        CaregiverRelationship.caregiver_user_id == guardian.id,
        CaregiverRelationship.status == RelationshipStatus.ACTIVE,
        CaregiverRelationship.permission_level.in_([
            CaregiverPermission.MANAGE_BOOKINGS,
            CaregiverPermission.FULL,
        ]),
    ))
    if relationship is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "An authorized guardian relationship was not found.")
    return passenger


def require_child_booking_authorization(db: Session, passenger: PassengerProfile, user: User) -> None:
    if passenger.interface_mode is not InterfaceMode.CHILD:
        return
    if passenger.user_id == user.id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Independent booking actions are restricted while child mode is active.",
        )


def owned_booking(db: Session, booking_id: UUID, user: User) -> Booking:
    passenger = passenger_for_user(db, user)
    item = db.scalar(
        select(Booking).where(
            Booking.id == booking_id, Booking.passenger_profile_id == passenger.id
        )
    )
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Booking was not found.")
    return item


def owned_recurring(db: Session, recurring_id: UUID, user: User) -> RecurringBooking:
    passenger = passenger_for_user(db, user)
    item = db.scalar(
        select(RecurringBooking).where(
            RecurringBooking.id == recurring_id,
            RecurringBooking.passenger_profile_id == passenger.id,
        )
    )
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Recurring booking was not found.")
    return item


@router.post("/bookings", response_model=BookingRead, status_code=status.HTTP_201_CREATED)
def create_one(
    data: BookingWrite, user: User = Depends(passenger_user), db: Session = Depends(get_db)
):
    passenger = passenger_for_user(db, user)
    require_child_booking_authorization(db, passenger, user)
    return create_booking(db, passenger, data)


@router.post("/guardian/child-profiles/{child_user_id}/bookings", response_model=BookingRead, status_code=status.HTTP_201_CREATED)
def guardian_create_booking(
    child_user_id: UUID,
    data: BookingWrite,
    guardian: User = Depends(active_user),
    db: Session = Depends(get_db),
):
    passenger = guardian_child_passenger(db, guardian, child_user_id)
    result = create_booking(db, passenger, data, created_by_user_id=guardian.id)
    enqueue_notification(
        db,
        user_id=guardian.id,
        category="booking",
        event_type="booking.created_for_child",
        event_key=f"booking.created_for_child:{result.id}:{guardian.id}",
        title="Child ride request created",
        message="A ride request was created for your linked child.",
        related_entity_type="booking",
        related_entity_id=result.id,
    )
    db.commit()
    return result


@router.get("/guardian/child-profiles/{child_user_id}/bookings", response_model=list[BookingRead])
def guardian_list_child_bookings(
    child_user_id: UUID,
    guardian: User = Depends(active_user),
    db: Session = Depends(get_db),
):
    passenger = guardian_child_passenger(db, guardian, child_user_id)
    items = db.scalars(
        select(Booking)
        .where(Booking.passenger_profile_id == passenger.id)
        .order_by(Booking.scheduled_at.desc())
    ).all()
    return [booking_read(db, item) for item in items]


@router.post("/guardian/child-profiles/{child_user_id}/bookings/{booking_id}/cancel", response_model=BookingRead)
def guardian_cancel_child_booking(
    child_user_id: UUID,
    booking_id: UUID,
    data: CancelWrite,
    guardian: User = Depends(active_user),
    db: Session = Depends(get_db),
):
    passenger = guardian_child_passenger(db, guardian, child_user_id)
    booking = db.scalar(
        select(Booking).where(
            Booking.id == booking_id,
            Booking.passenger_profile_id == passenger.id,
        )
    )
    if booking is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Child booking was not found.")
    cancel_booking(db, booking, data.reason)
    db.refresh(booking)
    return booking_read(db, booking)


@router.get("/bookings", response_model=list[BookingRead])
def list_bookings(user: User = Depends(passenger_user), db: Session = Depends(get_db)):
    passenger = passenger_for_user(db, user)
    items = db.scalars(
        select(Booking)
        .where(Booking.passenger_profile_id == passenger.id)
        .order_by(Booking.scheduled_at.desc())
    ).all()
    return [booking_read(db, item) for item in items]


@router.get("/bookings/upcoming", response_model=list[BookingRead])
def upcoming_bookings(user: User = Depends(passenger_user), db: Session = Depends(get_db)):
    passenger = passenger_for_user(db, user)
    items = db.scalars(
        select(Booking)
        .where(
            Booking.passenger_profile_id == passenger.id,
            Booking.scheduled_at >= datetime.now(UTC),
            Booking.status.not_in(
                [BookingStatus.CANCELLED, BookingStatus.COMPLETED, BookingStatus.NO_SHOW]
            ),
        )
        .order_by(Booking.scheduled_at)
    ).all()
    return [booking_read(db, item) for item in items]


@router.get("/bookings/history", response_model=list[BookingRead])
def booking_history(user: User = Depends(passenger_user), db: Session = Depends(get_db)):
    passenger = passenger_for_user(db, user)
    items = db.scalars(
        select(Booking)
        .where(
            Booking.passenger_profile_id == passenger.id,
            (Booking.scheduled_at < datetime.now(UTC))
            | Booking.status.in_(
                [BookingStatus.CANCELLED, BookingStatus.COMPLETED, BookingStatus.NO_SHOW]
            ),
        )
        .order_by(Booking.scheduled_at.desc())
    ).all()
    return [booking_read(db, item) for item in items]


@router.get("/bookings/{booking_id}", response_model=BookingRead)
def get_booking(
    booking_id: UUID, user: User = Depends(passenger_user), db: Session = Depends(get_db)
):
    return booking_read(db, owned_booking(db, booking_id, user))


@router.post("/bookings/{booking_id}/cancel", response_model=BookingRead)
def cancel_one(
    booking_id: UUID,
    data: CancelWrite,
    user: User = Depends(passenger_user),
    db: Session = Depends(get_db),
):
    booking = owned_booking(db, booking_id, user)
    passenger = passenger_for_user(db, user)
    require_child_booking_authorization(db, passenger, user)
    cancel_booking(db, booking, data.reason)
    db.refresh(booking)
    return booking_read(db, booking)


@router.post("/admin/bookings/{booking_id}/cancel", response_model=BookingRead)
def admin_cancel(
    booking_id: UUID,
    data: CancelWrite,
    _user: User = Depends(admin_user),
    db: Session = Depends(get_db),
):
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Booking was not found.")
    cancel_booking(db, booking, data.reason, override=True)
    db.refresh(booking)
    return booking_read(db, booking)


@router.post(
    "/recurring-bookings", response_model=RecurringBookingRead, status_code=status.HTTP_201_CREATED
)
def create_recurring_booking(
    data: RecurringBookingWrite, user: User = Depends(passenger_user), db: Session = Depends(get_db)
):
    passenger = passenger_for_user(db, user)
    require_child_booking_authorization(db, passenger, user)
    item = create_recurring(db, passenger, data)
    db.add(item)
    db.flush()
    enqueue_notification(db, user_id=user.id, category="booking", event_type="recurring_booking.created",
        event_key=f"recurring_booking.created:{item.id}", title="Recurring rides created",
        message="Your recurring ride schedule was created.", related_entity_type="recurring_booking", related_entity_id=item.id)
    db.commit()
    db.refresh(item)
    return item


@router.post("/guardian/child-profiles/{child_user_id}/recurring-bookings", response_model=RecurringBookingRead, status_code=status.HTTP_201_CREATED)
def guardian_create_recurring(
    child_user_id: UUID,
    data: RecurringBookingWrite,
    guardian: User = Depends(active_user),
    db: Session = Depends(get_db),
):
    passenger = guardian_child_passenger(db, guardian, child_user_id)
    item = create_recurring(db, passenger, data, created_by_user_id=guardian.id)
    db.add(item)
    db.flush()
    enqueue_notification(
        db,
        user_id=child_user_id,
        category="booking",
        event_type="recurring_booking.created_by_guardian",
        event_key=f"recurring_booking.created_by_guardian:{item.id}",
        title="Recurring rides created by guardian",
        message="Your guardian created a recurring ride schedule.",
        related_entity_type="recurring_booking",
        related_entity_id=item.id,
    )
    enqueue_notification(
        db,
        user_id=guardian.id,
        category="booking",
        event_type="recurring_booking.created_for_child",
        event_key=f"recurring_booking.created_for_child:{item.id}:{guardian.id}",
        title="Child recurring rides created",
        message="A recurring ride schedule was created for your linked child.",
        related_entity_type="recurring_booking",
        related_entity_id=item.id,
    )
    db.commit()
    db.refresh(item)
    return item


@router.get("/recurring-bookings", response_model=list[RecurringBookingRead])
def list_recurring(user: User = Depends(passenger_user), db: Session = Depends(get_db)):
    passenger = passenger_for_user(db, user)
    return list(
        db.scalars(
            select(RecurringBooking)
            .where(RecurringBooking.passenger_profile_id == passenger.id)
            .order_by(RecurringBooking.created_at.desc())
        )
    )


@router.patch("/recurring-bookings/{recurring_id}", response_model=RecurringBookingRead)
def edit_recurring(
    recurring_id: UUID,
    data: RecurringBookingWrite,
    user: User = Depends(passenger_user),
    db: Session = Depends(get_db),
):
    item = owned_recurring(db, recurring_id, user)
    require_child_booking_authorization(db, passenger_for_user(db, user), user)
    if item.status in {RecurringBookingStatus.CANCELLED, RecurringBookingStatus.COMPLETED}:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Completed or cancelled schedules cannot be edited."
        )
    return update_recurring(db, item, data)


@router.post("/recurring-bookings/{recurring_id}/pause", response_model=RecurringBookingRead)
def pause(recurring_id: UUID, user: User = Depends(passenger_user), db: Session = Depends(get_db)):
    item = owned_recurring(db, recurring_id, user)
    require_child_booking_authorization(db, passenger_for_user(db, user), user)
    if item.status is not RecurringBookingStatus.ACTIVE:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Only active recurring bookings can be paused."
        )
    item.status = RecurringBookingStatus.PAUSED
    transition_key = datetime.now(UTC).isoformat()
    enqueue_notification(
        db,
        user_id=user.id,
        category="booking",
        event_type="recurring_booking.paused",
        event_key=f"recurring_booking.paused:{item.id}:{transition_key}",
        title="Recurring rides paused",
        message="Your recurring ride schedule is paused.",
        related_entity_type="recurring_booking",
        related_entity_id=item.id,
    )
    db.commit()
    db.refresh(item)
    return item


@router.post("/recurring-bookings/{recurring_id}/resume", response_model=RecurringBookingRead)
def resume(recurring_id: UUID, user: User = Depends(passenger_user), db: Session = Depends(get_db)):
    item = owned_recurring(db, recurring_id, user)
    require_child_booking_authorization(db, passenger_for_user(db, user), user)
    if item.status is not RecurringBookingStatus.PAUSED:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Only paused recurring bookings can be resumed."
        )
    item.status = RecurringBookingStatus.ACTIVE
    transition_key = datetime.now(UTC).isoformat()
    enqueue_notification(
        db,
        user_id=user.id,
        category="booking",
        event_type="recurring_booking.resumed",
        event_key=f"recurring_booking.resumed:{item.id}:{transition_key}",
        title="Recurring rides resumed",
        message="Your recurring ride schedule is active again.",
        related_entity_type="recurring_booking",
        related_entity_id=item.id,
    )
    db.commit()
    db.refresh(item)
    return item


@router.post("/recurring-bookings/{recurring_id}/cancel", response_model=RecurringBookingRead)
def cancel_recurring(
    recurring_id: UUID,
    data: CancelWrite,
    user: User = Depends(passenger_user),
    db: Session = Depends(get_db),
):
    item = owned_recurring(db, recurring_id, user)
    require_child_booking_authorization(db, passenger_for_user(db, user), user)
    if item.status is RecurringBookingStatus.CANCELLED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Recurring booking is already cancelled.")
    item.status = RecurringBookingStatus.CANCELLED
    item.cancelled_at = datetime.now(UTC)
    if item.cancel_future_occurrences:
        future = db.scalars(
            select(RideOccurrence).where(
                RideOccurrence.recurring_booking_id == item.id,
                RideOccurrence.scheduled_at > datetime.now(UTC),
                RideOccurrence.status == RideOccurrenceStatus.SCHEDULED,
            )
        ).all()
        for occurrence in future:
            occurrence.status = RideOccurrenceStatus.CANCELLED
            occurrence.cancelled_at = datetime.now(UTC)
            occurrence.cancellation_reason = data.reason
            cancel_ride_assignments(db, "occurrence", occurrence.id, data.reason)
            release_usage(db, occurrence_id=occurrence.id)
    enqueue_notification(
        db,
        user_id=user.id,
        category="booking",
        event_type="recurring_booking.cancelled",
        event_key=f"recurring_booking.cancelled:{item.id}",
        title="Recurring rides cancelled",
        message="Your recurring ride schedule was cancelled.",
        related_entity_type="recurring_booking",
        related_entity_id=item.id,
    )
    db.commit()
    db.refresh(item)
    return item


@router.get("/recurring-bookings/{recurring_id}/occurrences", response_model=list[OccurrenceRead])
def list_occurrences(
    recurring_id: UUID, user: User = Depends(passenger_user), db: Session = Depends(get_db)
):
    item = owned_recurring(db, recurring_id, user)
    return list(
        db.scalars(
            select(RideOccurrence)
            .where(RideOccurrence.recurring_booking_id == item.id)
            .order_by(RideOccurrence.scheduled_at)
        )
    )


def mutate_occurrence(
    db: Session, occurrence_id: UUID, user: User, reason: str, *, skip: bool
) -> RideOccurrence:
    passenger = passenger_for_user(db, user)
    require_child_booking_authorization(db, passenger, user)
    occurrence = db.scalar(
        select(RideOccurrence)
        .join(RecurringBooking)
        .where(
            RideOccurrence.id == occurrence_id,
            RecurringBooking.passenger_profile_id == passenger.id,
        )
    )
    if occurrence is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ride occurrence was not found.")
    if (
        occurrence.status is not RideOccurrenceStatus.SCHEDULED
        or occurrence.driver_profile_id is not None
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Only unassigned scheduled occurrences can be changed."
        )
    recurring = occurrence.recurring_booking
    now = datetime.now(UTC)
    if occurrence.scheduled_at - now < timedelta(minutes=recurring.cancellation_cutoff_minutes):
        raise HTTPException(status.HTTP_409_CONFLICT, "Cancellation deadline has passed.")
    occurrence.status = RideOccurrenceStatus.CANCELLED
    occurrence.cancelled_at = now
    occurrence.cancellation_reason = f"Skipped: {reason}" if skip else reason
    cancel_ride_assignments(db, "occurrence", occurrence.id, occurrence.cancellation_reason)
    release_usage(db, occurrence_id=occurrence.id)
    if skip:
        enqueue_notification(
            db, user_id=user.id, category="booking", event_type="occurrence.skipped",
            event_key=f"occurrence.skipped:{occurrence.id}", title="Ride occurrence skipped",
            message="A ride in your recurring schedule was skipped.",
            related_entity_type="ride_occurrence", related_entity_id=occurrence.id,
        )
    db.commit()
    db.refresh(occurrence)
    return occurrence


@router.post("/ride-occurrences/{occurrence_id}/skip", response_model=OccurrenceRead)
def skip_occurrence(
    occurrence_id: UUID,
    data: CancelWrite,
    user: User = Depends(passenger_user),
    db: Session = Depends(get_db),
):
    return mutate_occurrence(db, occurrence_id, user, data.reason, skip=True)


@router.post("/ride-occurrences/{occurrence_id}/cancel", response_model=OccurrenceRead)
def cancel_occurrence(
    occurrence_id: UUID,
    data: CancelWrite,
    user: User = Depends(passenger_user),
    db: Session = Depends(get_db),
):
    return mutate_occurrence(db, occurrence_id, user, data.reason, skip=False)


@router.post("/admin/ride-occurrences/{occurrence_id}/cancel", response_model=OccurrenceRead)
def admin_cancel_occurrence(
    occurrence_id: UUID,
    data: CancelWrite,
    _user: User = Depends(admin_user),
    db: Session = Depends(get_db),
):
    occurrence = db.get(RideOccurrence, occurrence_id)
    if occurrence is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ride occurrence was not found.")
    if occurrence.status is not RideOccurrenceStatus.SCHEDULED:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Only scheduled occurrences can be cancelled."
        )
    occurrence.status = RideOccurrenceStatus.CANCELLED
    occurrence.cancelled_at = datetime.now(UTC)
    occurrence.cancellation_reason = data.reason
    cancel_ride_assignments(db, "occurrence", occurrence.id, data.reason)
    release_usage(db, occurrence_id=occurrence.id)
    db.commit()
    db.refresh(occurrence)
    return occurrence


@router.post("/admin/recurring-bookings/generate-occurrences")
def generate(_user: User = Depends(admin_user), db: Session = Depends(get_db)):
    from app.core.config import get_settings

    return {
        "created": generate_occurrences(
            db, horizon_days=get_settings().booking_occurrence_horizon_days
        )
    }
