from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from geoalchemy2 import WKTElement
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import require_roles
from app.core.config import get_settings
from app.db.dependencies import get_db
from app.db.models import (
    Booking,
    DriverProfile,
    PassengerProfile,
    RecurringBooking,
    RideAssignment,
    RideOccurrence,
    User,
    Vehicle,
)
from app.db.models.enums import (
    AssignmentStatus,
    BookingStatus,
    RecurringBookingStatus,
    RideOccurrenceStatus,
    UserRole,
    VerificationStatus,
)
from app.schemas.assignments import (
    AssignmentRead,
    CandidateEvaluationRead,
    CandidateRead,
    DriverAssignmentRead,
    ManualAssignmentWrite,
    MatchingQueueItemRead,
    OfferWrite,
    PassengerAssignmentDetailRead,
    PassengerAssignmentRead,
    ReassignmentWrite,
    RejectWrite,
)
from app.schemas.bookings import Coordinates
from app.services.assignment_views import driver_assignment_read, passenger_assignment_read
from app.services.matching import (
    create_offer,
    discover_candidates,
    evaluate_candidate_eligibility,
    reassign_ride,
    respond_to_offer,
    target_for_booking,
    target_for_occurrence,
)

router = APIRouter(tags=["assignments"])
admin_user = require_roles(UserRole.ADMIN)
driver_user = require_roles(UserRole.DRIVER)
passenger_user = require_roles(UserRole.PASSENGER)


def _booking_target(db: Session, booking_id: UUID):
    item = db.get(Booking, booking_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Booking was not found.")
    return item, target_for_booking(item, get_settings().matching_default_ride_duration_minutes)


def _occurrence_target(db: Session, occurrence_id: UUID):
    item = db.scalar(select(RideOccurrence).where(RideOccurrence.id == occurrence_id)
                     .options(selectinload(RideOccurrence.recurring_booking)))
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ride occurrence was not found.")
    return item, target_for_occurrence(item, get_settings().matching_default_ride_duration_minutes)


def _my_driver(db: Session, user: User) -> DriverProfile:
    profile = db.scalar(select(DriverProfile).where(DriverProfile.user_id == user.id))
    if profile is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "A driver profile is required.")
    return profile


def _assignment_loads():
    return (
        selectinload(RideAssignment.booking)
        .selectinload(Booking.passenger_profile)
        .selectinload(PassengerProfile.accessibility_requirements),
        selectinload(RideAssignment.ride_occurrence)
        .selectinload(RideOccurrence.recurring_booking)
        .selectinload(RecurringBooking.passenger_profile)
        .selectinload(PassengerProfile.accessibility_requirements),
        selectinload(RideAssignment.driver_profile).selectinload(DriverProfile.user),
        selectinload(RideAssignment.vehicle).selectinload(Vehicle.capabilities),
        selectinload(RideAssignment.status_history),
    )


def _driver_assignment_result(db: Session, assignment: RideAssignment) -> DriverAssignmentRead:
    loaded = db.scalar(select(RideAssignment).where(RideAssignment.id == assignment.id)
                       .options(*_assignment_loads()))
    if loaded is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Assignment was not found.")
    return driver_assignment_read(db, loaded)


def _passenger_tracking(
    db: Session,
    *,
    booking: Booking | None = None,
    occurrence: RideOccurrence | None = None,
    evaluate_match: bool = True,
):
    if booking is not None:
        booking_id, occurrence_id = booking.id, None
        scheduled_at, timezone_name, ride_status = booking.scheduled_at, "UTC", booking.status.value
        query = select(RideAssignment).where(RideAssignment.booking_id == booking.id)
        target = target_for_booking(booking, get_settings().matching_default_ride_duration_minutes)
        canceled = booking.status is BookingStatus.CANCELLED
    else:
        assert occurrence is not None
        booking_id, occurrence_id = None, occurrence.id
        scheduled_at, timezone_name, ride_status = occurrence.scheduled_at, occurrence.recurring_booking.timezone_name, occurrence.status.value
        query = select(RideAssignment).where(RideAssignment.ride_occurrence_id == occurrence.id)
        target = target_for_occurrence(occurrence, get_settings().matching_default_ride_duration_minutes)
        canceled = occurrence.status is RideOccurrenceStatus.CANCELLED
    assignments = list(db.scalars(query.options(*_assignment_loads()).order_by(RideAssignment.created_at, RideAssignment.id)))
    latest = assignments[-1] if assignments else None
    current = latest if latest and latest.status in {
        AssignmentStatus.OFFERED, AssignmentStatus.ACCEPTED, AssignmentStatus.CANCELLED,
        AssignmentStatus.REASSIGNMENT_REQUIRED,
    } else None
    if canceled or (latest and latest.status is AssignmentStatus.CANCELLED):
        tracking_status, message = "cancelled", "The ride or its current assignment has been cancelled."
    elif latest and latest.status is AssignmentStatus.OFFERED:
        tracking_status, message = "offered", "A driver offer is awaiting a response; no driver is confirmed yet."
    elif latest and latest.status is AssignmentStatus.ACCEPTED:
        tracking_status, message = "assigned", "A driver has accepted this assignment."
    else:
        eligible = discover_candidates(db, target) if evaluate_match else None
        tracking_status = "unassigned" if eligible or eligible is None else "no_match"
        message = ("No driver has been assigned yet." if eligible or eligible is None else
                   "No eligible driver is currently available for this ride.")
    return PassengerAssignmentRead(
        status=current.status if current else None,
        scheduled_at=scheduled_at,
        booking_id=booking_id,
        ride_occurrence_id=occurrence_id,
        timezone_name=timezone_name,
        ride_status=ride_status,
        tracking_status=tracking_status,
        message=message,
        current_assignment=passenger_assignment_read(db, current) if current else None,
        history=[passenger_assignment_read(db, item) for item in assignments],
    )


@router.get("/admin/bookings/{booking_id}/candidates", response_model=list[CandidateRead])
def booking_candidates(booking_id: UUID, _admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    item, target = _booking_target(db, booking_id)
    if item.status is not BookingStatus.REQUESTED or item.driver_profile_id is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Booking is not available for matching.")
    return discover_candidates(db, target)


@router.get("/admin/ride-occurrences/{occurrence_id}/candidates", response_model=list[CandidateRead])
def occurrence_candidates(occurrence_id: UUID, _admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    item, target = _occurrence_target(db, occurrence_id)
    if (item.status is not RideOccurrenceStatus.SCHEDULED or item.driver_profile_id is not None
            or item.recurring_booking.status.value != "active"):
        raise HTTPException(status.HTTP_409_CONFLICT, "Ride occurrence is not available for matching.")
    return discover_candidates(db, target)


@router.get("/admin/bookings/{booking_id}/candidate-results", response_model=list[CandidateEvaluationRead])
def booking_candidate_results(booking_id: UUID, _admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    item, target = _booking_target(db, booking_id)
    if item.status is not BookingStatus.REQUESTED or item.driver_profile_id is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Booking is not available for matching.")
    return evaluate_candidate_eligibility(db, target)


@router.get("/admin/ride-occurrences/{occurrence_id}/candidate-results", response_model=list[CandidateEvaluationRead])
def occurrence_candidate_results(occurrence_id: UUID, _admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    item, target = _occurrence_target(db, occurrence_id)
    if (item.status is not RideOccurrenceStatus.SCHEDULED or item.driver_profile_id is not None
            or item.recurring_booking.status.value != "active"):
        raise HTTPException(status.HTTP_409_CONFLICT, "Ride occurrence is not available for matching.")
    return evaluate_candidate_eligibility(db, target)


@router.get("/admin/matching-queue", response_model=list[MatchingQueueItemRead])
def matching_queue(
    limit: int = Query(default=50, ge=1, le=100),
    _admin: User = Depends(admin_user),
    db: Session = Depends(get_db),
):
    bookings = list(db.scalars(select(Booking).where(
        Booking.status == BookingStatus.REQUESTED,
        Booking.driver_profile_id.is_(None),
        Booking.vehicle_id.is_(None),
        Booking.scheduled_at > datetime.now(UTC),
    ).options(selectinload(Booking.passenger_profile).selectinload(PassengerProfile.accessibility_requirements))
        .order_by(Booking.scheduled_at).limit(limit)))
    occurrences = list(db.scalars(select(RideOccurrence).join(
        RecurringBooking, RecurringBooking.id == RideOccurrence.recurring_booking_id
    ).where(
        RideOccurrence.status == RideOccurrenceStatus.SCHEDULED,
        RideOccurrence.driver_profile_id.is_(None),
        RideOccurrence.vehicle_id.is_(None),
        RideOccurrence.scheduled_at > datetime.now(UTC),
        RecurringBooking.status == RecurringBookingStatus.ACTIVE,
    ).options(
        selectinload(RideOccurrence.recurring_booking)
        .selectinload(RecurringBooking.passenger_profile)
        .selectinload(PassengerProfile.accessibility_requirements)
    ).order_by(RideOccurrence.scheduled_at).limit(limit)))
    items: list[MatchingQueueItemRead] = []
    for booking in bookings:
        target = target_for_booking(booking, get_settings().matching_default_ride_duration_minutes)
        candidate_count = len(discover_candidates(db, target))
        latest = db.scalar(select(RideAssignment.status).where(RideAssignment.booking_id == booking.id)
                           .order_by(RideAssignment.created_at.desc()).limit(1))
        items.append(MatchingQueueItemRead(
            target_type="booking", target_id=booking.id, booking_id=booking.id,
            ride_status=booking.status.value, scheduled_at=booking.scheduled_at, timezone_name="UTC",
            pickup_label=booking.pickup_label, dropoff_label=booking.dropoff_label,
            passenger_count=booking.passenger_count, assignment_status=latest,
            eligible_candidate_count=candidate_count,
            matching_outcome="eligible_candidates_available" if candidate_count else "no_eligible_candidates",
        ))
    for occurrence in occurrences:
        target = target_for_occurrence(occurrence, get_settings().matching_default_ride_duration_minutes)
        candidate_count = len(discover_candidates(db, target))
        latest = db.scalar(select(RideAssignment.status).where(RideAssignment.ride_occurrence_id == occurrence.id)
                           .order_by(RideAssignment.created_at.desc()).limit(1))
        rule = occurrence.recurring_booking
        items.append(MatchingQueueItemRead(
            target_type="occurrence", target_id=occurrence.id, ride_occurrence_id=occurrence.id,
            ride_status=occurrence.status.value, scheduled_at=occurrence.scheduled_at,
            timezone_name=rule.timezone_name, pickup_label=rule.pickup_label, dropoff_label=rule.dropoff_label,
            passenger_count=rule.passenger_count, assignment_status=latest,
            eligible_candidate_count=candidate_count,
            matching_outcome="eligible_candidates_available" if candidate_count else "no_eligible_candidates",
        ))
    return sorted(items, key=lambda item: item.scheduled_at)[:limit]


@router.post("/admin/bookings/{booking_id}/offers", response_model=AssignmentRead, status_code=status.HTTP_201_CREATED)
def offer_booking(booking_id: UUID, data: OfferWrite, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    _, target = _booking_target(db, booking_id)
    return create_offer(db, target, data.driver_profile_id, data.vehicle_id, admin)


@router.post("/admin/ride-occurrences/{occurrence_id}/offers", response_model=AssignmentRead, status_code=status.HTTP_201_CREATED)
def offer_occurrence(occurrence_id: UUID, data: OfferWrite, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    _, target = _occurrence_target(db, occurrence_id)
    return create_offer(db, target, data.driver_profile_id, data.vehicle_id, admin)


@router.post("/admin/bookings/{booking_id}/assign", response_model=AssignmentRead, status_code=status.HTTP_201_CREATED)
def admin_assign_booking(booking_id: UUID, data: ManualAssignmentWrite, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    _, target = _booking_target(db, booking_id)
    return create_offer(db, target, data.driver_profile_id, data.vehicle_id, admin, admin_confirm=True, reason=data.reason)


@router.post("/admin/ride-occurrences/{occurrence_id}/assign", response_model=AssignmentRead, status_code=status.HTTP_201_CREATED)
def admin_assign_occurrence(occurrence_id: UUID, data: ManualAssignmentWrite, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    _, target = _occurrence_target(db, occurrence_id)
    return create_offer(db, target, data.driver_profile_id, data.vehicle_id, admin, admin_confirm=True, reason=data.reason)


@router.get("/drivers/me/assignment-offers", response_model=list[DriverAssignmentRead])
def my_offers(user: User = Depends(driver_user), db: Session = Depends(get_db)):
    profile = _my_driver(db, user)
    rows = list(db.scalars(select(RideAssignment).where(
        RideAssignment.driver_profile_id == profile.id,
        RideAssignment.status == AssignmentStatus.OFFERED,
        RideAssignment.offer_expires_at > datetime.now(UTC),
    ).options(*_assignment_loads()).order_by(RideAssignment.offer_expires_at)))
    return [driver_assignment_read(db, item) for item in rows]


@router.get("/drivers/me/assignments", response_model=list[DriverAssignmentRead])
def my_assignments(user: User = Depends(driver_user), db: Session = Depends(get_db)):
    profile = _my_driver(db, user)
    rows = list(db.scalars(select(RideAssignment).where(
        RideAssignment.driver_profile_id == profile.id,
        RideAssignment.status == AssignmentStatus.ACCEPTED,
        RideAssignment.ends_at >= datetime.now(UTC),
    ).options(*_assignment_loads()).order_by(RideAssignment.starts_at)))
    return [driver_assignment_read(db, item) for item in rows]


@router.get("/drivers/me/assignments/{assignment_id}", response_model=DriverAssignmentRead)
def my_assignment_detail(assignment_id: UUID, user: User = Depends(driver_user), db: Session = Depends(get_db)):
    profile = _my_driver(db, user)
    assignment = db.scalar(select(RideAssignment).where(
        RideAssignment.id == assignment_id,
        RideAssignment.driver_profile_id == profile.id,
    ).options(*_assignment_loads()))
    if assignment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Assignment was not found.")
    return driver_assignment_read(db, assignment)


@router.post("/drivers/me/assignments/{assignment_id}/accept", response_model=DriverAssignmentRead)
def accept_offer(assignment_id: UUID, user: User = Depends(driver_user), db: Session = Depends(get_db)):
    profile = _my_driver(db, user)
    if profile.verification_status is not VerificationStatus.VERIFIED:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only approved drivers can accept assignments.")
    assignment = respond_to_offer(db, assignment_id, profile, True)
    return _driver_assignment_result(db, assignment)


@router.post("/drivers/me/assignments/{assignment_id}/reject", response_model=DriverAssignmentRead)
def reject_offer(assignment_id: UUID, data: RejectWrite, user: User = Depends(driver_user), db: Session = Depends(get_db)):
    assignment = respond_to_offer(db, assignment_id, _my_driver(db, user), False, data.reason)
    return _driver_assignment_result(db, assignment)


@router.get("/passengers/me/assignments", response_model=list[PassengerAssignmentRead])
def passenger_assignments(
    limit: int = Query(default=50, ge=1, le=100),
    user: User = Depends(passenger_user),
    db: Session = Depends(get_db),
):
    passenger = db.scalar(select(PassengerProfile).where(PassengerProfile.user_id == user.id))
    if passenger is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "A passenger profile is required.")
    bookings = list(db.scalars(select(Booking).where(Booking.passenger_profile_id == passenger.id)
                               .options(selectinload(Booking.passenger_profile).selectinload(PassengerProfile.accessibility_requirements))
                               .order_by(Booking.scheduled_at.desc()).limit(limit)))
    occurrences = list(db.scalars(select(RideOccurrence).join(
        RecurringBooking, RecurringBooking.id == RideOccurrence.recurring_booking_id
    ).where(RecurringBooking.passenger_profile_id == passenger.id)
        .options(selectinload(RideOccurrence.recurring_booking)
                 .selectinload(RecurringBooking.passenger_profile)
                 .selectinload(PassengerProfile.accessibility_requirements))
        .order_by(RideOccurrence.scheduled_at.desc()).limit(limit)))
    responses = [_passenger_tracking(db, booking=booking, evaluate_match=False) for booking in bookings]
    responses.extend(_passenger_tracking(db, occurrence=occurrence, evaluate_match=False) for occurrence in occurrences)
    return sorted(responses, key=lambda item: item.scheduled_at, reverse=True)[:limit]


@router.get("/bookings/{booking_id}/assignments", response_model=PassengerAssignmentRead)
@router.get("/bookings/{booking_id}/assignment", response_model=PassengerAssignmentRead)
def passenger_booking_assignment(booking_id: UUID, user: User = Depends(passenger_user), db: Session = Depends(get_db)):
    passenger = db.scalar(select(PassengerProfile).where(PassengerProfile.user_id == user.id))
    item = db.scalar(select(Booking).where(Booking.id == booking_id, Booking.passenger_profile_id == (passenger.id if passenger else None))
                     .options(selectinload(Booking.passenger_profile).selectinload(PassengerProfile.accessibility_requirements)))
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Booking was not found.")
    return _passenger_tracking(db, booking=item)


@router.get("/bookings/{booking_id}/assignments/{assignment_id}", response_model=PassengerAssignmentDetailRead)
def passenger_booking_assignment_detail(
    booking_id: UUID,
    assignment_id: UUID,
    user: User = Depends(passenger_user),
    db: Session = Depends(get_db),
):
    passenger = db.scalar(select(PassengerProfile).where(PassengerProfile.user_id == user.id))
    assignment = db.scalar(select(RideAssignment).join(Booking, Booking.id == RideAssignment.booking_id).where(
        Booking.id == booking_id,
        Booking.passenger_profile_id == (passenger.id if passenger else None),
        RideAssignment.id == assignment_id,
    ).options(*_assignment_loads()))
    if assignment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Assignment was not found.")
    return passenger_assignment_read(db, assignment)


@router.get("/ride-occurrences/{occurrence_id}/assignments", response_model=PassengerAssignmentRead)
@router.get("/ride-occurrences/{occurrence_id}/assignment", response_model=PassengerAssignmentRead)
def passenger_occurrence_assignment(occurrence_id: UUID, user: User = Depends(passenger_user), db: Session = Depends(get_db)):
    passenger = db.scalar(select(PassengerProfile).where(PassengerProfile.user_id == user.id))
    item = db.scalar(select(RideOccurrence).where(RideOccurrence.id == occurrence_id)
                     .options(selectinload(RideOccurrence.recurring_booking)
                              .selectinload(RecurringBooking.passenger_profile)
                              .selectinload(PassengerProfile.accessibility_requirements)))
    if item is None or passenger is None or item.recurring_booking.passenger_profile_id != passenger.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ride occurrence was not found.")
    return _passenger_tracking(db, occurrence=item)


@router.get("/ride-occurrences/{occurrence_id}/assignments/{assignment_id}", response_model=PassengerAssignmentDetailRead)
def passenger_occurrence_assignment_detail(
    occurrence_id: UUID,
    assignment_id: UUID,
    user: User = Depends(passenger_user),
    db: Session = Depends(get_db),
):
    passenger = db.scalar(select(PassengerProfile).where(PassengerProfile.user_id == user.id))
    assignment = db.scalar(select(RideAssignment).join(
        RideOccurrence, RideOccurrence.id == RideAssignment.ride_occurrence_id
    ).join(RecurringBooking, RecurringBooking.id == RideOccurrence.recurring_booking_id).where(
        RideOccurrence.id == occurrence_id,
        RecurringBooking.passenger_profile_id == (passenger.id if passenger else None),
        RideAssignment.id == assignment_id,
    ).options(*_assignment_loads()))
    if assignment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Assignment was not found.")
    return passenger_assignment_read(db, assignment)


@router.get("/admin/assignments", response_model=list[AssignmentRead])
def assignment_history(_admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    return list(db.scalars(select(RideAssignment).options(*_assignment_loads()).order_by(RideAssignment.created_at.desc()).limit(500)))


@router.post("/admin/assignments/{assignment_id}/reassign", response_model=AssignmentRead, status_code=status.HTTP_201_CREATED)
def reassign_assignment(assignment_id: UUID, data: ReassignmentWrite, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    return reassign_ride(db, assignment_id, data.driver_profile_id, data.vehicle_id, admin, data.reason)


@router.patch("/drivers/me/location", status_code=status.HTTP_204_NO_CONTENT)
def update_driver_location(data: Coordinates, user: User = Depends(driver_user), db: Session = Depends(get_db)):
    profile = _my_driver(db, user)
    profile.location = WKTElement(f"POINT({data.longitude} {data.latitude})", srid=4326)
    profile.location_updated_at = datetime.now(UTC)
    db.commit()
