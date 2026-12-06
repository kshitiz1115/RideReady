from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from geoalchemy2 import WKTElement
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import require_roles
from app.core.config import get_settings
from app.db.dependencies import get_db
from app.db.models import (
    Booking,
    DriverProfile,
    RideAssignment,
    RideOccurrence,
    User,
)
from app.db.models.enums import (
    AssignmentStatus,
    BookingStatus,
    RideOccurrenceStatus,
    UserRole,
    VerificationStatus,
)
from app.schemas.assignments import (
    AssignmentRead,
    CandidateRead,
    OfferWrite,
    PassengerAssignmentRead,
    RejectWrite,
)
from app.schemas.bookings import Coordinates
from app.services.matching import (
    create_offer,
    discover_candidates,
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


@router.post("/admin/bookings/{booking_id}/offers", response_model=AssignmentRead, status_code=status.HTTP_201_CREATED)
def offer_booking(booking_id: UUID, data: OfferWrite, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    _, target = _booking_target(db, booking_id)
    return create_offer(db, target, data.driver_profile_id, data.vehicle_id, admin)


@router.post("/admin/ride-occurrences/{occurrence_id}/offers", response_model=AssignmentRead, status_code=status.HTTP_201_CREATED)
def offer_occurrence(occurrence_id: UUID, data: OfferWrite, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    _, target = _occurrence_target(db, occurrence_id)
    return create_offer(db, target, data.driver_profile_id, data.vehicle_id, admin)


@router.post("/admin/bookings/{booking_id}/assign", response_model=AssignmentRead, status_code=status.HTTP_201_CREATED)
def admin_assign_booking(booking_id: UUID, data: OfferWrite, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    _, target = _booking_target(db, booking_id)
    return create_offer(db, target, data.driver_profile_id, data.vehicle_id, admin, admin_confirm=True)


@router.post("/admin/ride-occurrences/{occurrence_id}/assign", response_model=AssignmentRead, status_code=status.HTTP_201_CREATED)
def admin_assign_occurrence(occurrence_id: UUID, data: OfferWrite, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    _, target = _occurrence_target(db, occurrence_id)
    return create_offer(db, target, data.driver_profile_id, data.vehicle_id, admin, admin_confirm=True)


@router.get("/drivers/me/assignment-offers", response_model=list[AssignmentRead])
def my_offers(user: User = Depends(driver_user), db: Session = Depends(get_db)):
    profile = _my_driver(db, user)
    return list(db.scalars(select(RideAssignment).where(
        RideAssignment.driver_profile_id == profile.id,
        RideAssignment.status == AssignmentStatus.OFFERED,
        RideAssignment.offer_expires_at > datetime.now(UTC),
    ).order_by(RideAssignment.offer_expires_at)))


@router.get("/drivers/me/assignments", response_model=list[AssignmentRead])
def my_assignments(user: User = Depends(driver_user), db: Session = Depends(get_db)):
    profile = _my_driver(db, user)
    return list(db.scalars(select(RideAssignment).where(
        RideAssignment.driver_profile_id == profile.id,
        RideAssignment.status == AssignmentStatus.ACCEPTED,
        RideAssignment.ends_at >= datetime.now(UTC),
    ).order_by(RideAssignment.starts_at)))


@router.post("/drivers/me/assignments/{assignment_id}/accept", response_model=AssignmentRead)
def accept_offer(assignment_id: UUID, user: User = Depends(driver_user), db: Session = Depends(get_db)):
    profile = _my_driver(db, user)
    if profile.verification_status is not VerificationStatus.VERIFIED:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only approved drivers can accept assignments.")
    return respond_to_offer(db, assignment_id, profile, True)


@router.post("/drivers/me/assignments/{assignment_id}/reject", response_model=AssignmentRead)
def reject_offer(assignment_id: UUID, data: RejectWrite, user: User = Depends(driver_user), db: Session = Depends(get_db)):
    return respond_to_offer(db, assignment_id, _my_driver(db, user), False, data.reason)


@router.get("/bookings/{booking_id}/assignment", response_model=PassengerAssignmentRead)
def passenger_booking_assignment(booking_id: UUID, user: User = Depends(passenger_user), db: Session = Depends(get_db)):
    item = db.scalar(select(Booking).where(Booking.id == booking_id))
    if item is None or item.passenger_profile.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Booking was not found.")
    assignment = db.scalar(select(RideAssignment).where(RideAssignment.booking_id == item.id,
                                                        RideAssignment.status.in_([AssignmentStatus.OFFERED, AssignmentStatus.ACCEPTED]))
                           .order_by(RideAssignment.created_at.desc()))
    return PassengerAssignmentRead(status=assignment.status if assignment else None, scheduled_at=item.scheduled_at)


@router.get("/ride-occurrences/{occurrence_id}/assignment", response_model=PassengerAssignmentRead)
def passenger_occurrence_assignment(occurrence_id: UUID, user: User = Depends(passenger_user), db: Session = Depends(get_db)):
    item = db.scalar(select(RideOccurrence).where(RideOccurrence.id == occurrence_id)
                     .options(selectinload(RideOccurrence.recurring_booking)))
    if item is None or user.passenger_profile is None or item.recurring_booking.passenger_profile_id != user.passenger_profile.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ride occurrence was not found.")
    assignment = db.scalar(select(RideAssignment).where(RideAssignment.ride_occurrence_id == item.id,
                                                        RideAssignment.status.in_([AssignmentStatus.OFFERED, AssignmentStatus.ACCEPTED]))
                           .order_by(RideAssignment.created_at.desc()))
    return PassengerAssignmentRead(status=assignment.status if assignment else None, scheduled_at=item.scheduled_at)


@router.get("/admin/assignments", response_model=list[AssignmentRead])
def assignment_history(_admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    return list(db.scalars(select(RideAssignment).order_by(RideAssignment.created_at.desc()).limit(500)))


@router.post("/admin/assignments/{assignment_id}/reassign", response_model=AssignmentRead, status_code=status.HTTP_201_CREATED)
def reassign_assignment(assignment_id: UUID, data: OfferWrite, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    return reassign_ride(db, assignment_id, data.driver_profile_id, data.vehicle_id, admin)


@router.patch("/drivers/me/location", status_code=status.HTTP_204_NO_CONTENT)
def update_driver_location(data: Coordinates, user: User = Depends(driver_user), db: Session = Depends(get_db)):
    profile = _my_driver(db, user)
    profile.location = WKTElement(f"POINT({data.longitude} {data.latitude})", srid=4326)
    profile.location_updated_at = datetime.now(UTC)
    db.commit()
