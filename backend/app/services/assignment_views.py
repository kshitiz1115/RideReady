from typing import Any

from geoalchemy2 import Geometry
from sqlalchemy import cast, func, select
from sqlalchemy.orm import Session

from app.db.models import (
    Booking,
    RecurringBooking,
    RideAssignment,
    RideOccurrence,
    Vehicle,
)
from app.schemas.assignments import (
    DriverAssignmentRead,
    OperationalAccessibilityRequirement,
    PassengerAssignmentDetailRead,
    PublicAssignmentStatusEventRead,
    PublicDriverRead,
    PublicVehicleRead,
)
from app.schemas.bookings import Coordinates
from app.services.matching import target_for_booking, target_for_occurrence


def _ride_data(db: Session, assignment: RideAssignment):
    if assignment.booking_id is not None:
        booking = assignment.booking or db.get(Booking, assignment.booking_id)
        if booking is None:
            return None
        xy = db.execute(select(
            func.ST_X(cast(Booking.pickup_location, Geometry(srid=4326))),
            func.ST_Y(cast(Booking.pickup_location, Geometry(srid=4326))),
            func.ST_X(cast(Booking.dropoff_location, Geometry(srid=4326))),
            func.ST_Y(cast(Booking.dropoff_location, Geometry(srid=4326))),
        ).where(Booking.id == booking.id)).one()
        target = target_for_booking(booking, max(1, int((assignment.ends_at - assignment.starts_at).total_seconds() / 60)))
        return {
            "booking_id": booking.id,
            "ride_occurrence_id": None,
            "scheduled_at": booking.scheduled_at,
            "timezone_name": "UTC",
            "pickup_label": booking.pickup_label,
            "pickup": Coordinates(longitude=xy[0], latitude=xy[1]),
            "dropoff_label": booking.dropoff_label,
            "dropoff": Coordinates(longitude=xy[2], latitude=xy[3]),
            "passenger_count": booking.passenger_count,
            "accessibility_requirements": target.requirements,
        }
    occurrence = assignment.ride_occurrence or db.scalar(
        select(RideOccurrence).where(RideOccurrence.id == assignment.ride_occurrence_id)
    )
    if occurrence is None:
        return None
    rule = occurrence.recurring_booking or db.get(RecurringBooking, occurrence.recurring_booking_id)
    if rule is None:
        return None
    xy = db.execute(select(
        func.ST_X(cast(RecurringBooking.pickup_location, Geometry(srid=4326))),
        func.ST_Y(cast(RecurringBooking.pickup_location, Geometry(srid=4326))),
        func.ST_X(cast(RecurringBooking.dropoff_location, Geometry(srid=4326))),
        func.ST_Y(cast(RecurringBooking.dropoff_location, Geometry(srid=4326))),
    ).where(RecurringBooking.id == rule.id)).one()
    target = target_for_occurrence(occurrence, max(1, int((assignment.ends_at - assignment.starts_at).total_seconds() / 60)))
    return {
        "booking_id": None,
        "ride_occurrence_id": occurrence.id,
        "scheduled_at": occurrence.scheduled_at,
        "timezone_name": rule.timezone_name,
        "pickup_label": rule.pickup_label,
        "pickup": Coordinates(longitude=xy[0], latitude=xy[1]),
        "dropoff_label": rule.dropoff_label,
        "dropoff": Coordinates(longitude=xy[2], latitude=xy[3]),
        "passenger_count": rule.passenger_count,
        "accessibility_requirements": target.requirements,
    }


def _operational_requirements(requirements: list[dict[str, Any]]) -> list[OperationalAccessibilityRequirement]:
    allowed = set(OperationalAccessibilityRequirement.model_fields)
    clean = []
    for requirement in requirements:
        if isinstance(requirement, dict):
            clean.append(OperationalAccessibilityRequirement.model_validate({
                key: value for key, value in requirement.items() if key in allowed
            }))
    return clean


def public_vehicle(vehicle: Vehicle | None) -> PublicVehicleRead | None:
    if vehicle is None:
        return None
    return PublicVehicleRead(
        vehicle_id=vehicle.id,
        make=vehicle.make,
        model=vehicle.model,
        model_year=vehicle.model_year,
        colour=vehicle.colour,
        registration_number=vehicle.registration_number,
        registration_region=vehicle.registration_region,
        seating_capacity=vehicle.seating_capacity,
        wheelchair_accessible=vehicle.wheelchair_accessible,
        wheelchair_spaces=vehicle.wheelchair_spaces,
        capabilities=sorted(capability.code.value for capability in vehicle.capabilities),
    )


def public_status_history(assignment: RideAssignment) -> list[PublicAssignmentStatusEventRead]:
    events = sorted(assignment.status_history, key=lambda event: (event.created_at, str(event.id)))
    return [PublicAssignmentStatusEventRead.model_validate(event) for event in events]


def driver_assignment_read(db: Session, assignment: RideAssignment) -> DriverAssignmentRead:
    ride = _ride_data(db, assignment)
    if ride is None:
        raise ValueError("Assignment ride target is unavailable")
    vehicle = public_vehicle(assignment.vehicle)
    if vehicle is None:
        raise ValueError("Assignment vehicle is unavailable")
    return DriverAssignmentRead(
        id=assignment.id,
        driver_profile_id=assignment.driver_profile_id,
        vehicle_id=assignment.vehicle_id,
        status=assignment.status,
        ends_at=assignment.ends_at,
        offer_expires_at=assignment.offer_expires_at,
        responded_at=assignment.responded_at,
        rejection_reason=assignment.rejection_reason,
        cancellation_reason=assignment.cancellation_reason,
        created_at=assignment.created_at,
        updated_at=assignment.updated_at,
        vehicle=vehicle,
        accessibility_requirements=_operational_requirements(ride.pop("accessibility_requirements")),
        status_history=public_status_history(assignment),
        **ride,
    )


def passenger_assignment_read(db: Session, assignment: RideAssignment) -> PassengerAssignmentDetailRead:
    ride = _ride_data(db, assignment)
    if ride is None:
        raise ValueError("Assignment ride target is unavailable")
    driver = assignment.driver_profile
    user = driver.user if driver is not None else None
    status_history = public_status_history(assignment)
    was_accepted = assignment.status.value == "accepted" or any(
        event.status.value == "accepted" for event in status_history
    )
    return PassengerAssignmentDetailRead(
        id=assignment.id,
        status=assignment.status,
        ends_at=assignment.ends_at,
        offer_expires_at=assignment.offer_expires_at,
        created_at=assignment.created_at,
        updated_at=assignment.updated_at,
        driver=(PublicDriverRead(
            driver_profile_id=driver.id,
            display_name=user.full_name,
            years_experience=driver.years_experience,
        ) if was_accepted and driver is not None and user is not None else None),
        vehicle=public_vehicle(assignment.vehicle) if was_accepted else None,
        status_history=status_history,
        **ride,
    )

