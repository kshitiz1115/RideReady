from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException, status
from geoalchemy2 import Geography, Geometry
from sqlalchemy import cast, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.db.models import (
    AccessibilityRequirement,
    Booking,
    DriverCapability,
    DriverProfile,
    RecurringBooking,
    RideAssignment,
    RideOccurrence,
    User,
    UserRoleAssignment,
    Vehicle,
)
from app.db.models.enums import (
    AccountStatus,
    AssignmentStatus,
    BackgroundCheckStatus,
    BookingStatus,
    RecurringBookingStatus,
    RideOccurrenceStatus,
    UserRole,
    VehicleCapabilityCode,
    VerificationStatus,
)


@dataclass(frozen=True)
class RideTarget:
    kind: str
    id: UUID
    passenger_profile_id: UUID
    starts_at: datetime
    ends_at: datetime
    passenger_count: int
    requirements: list[dict[str, object]]


@dataclass(frozen=True)
class Candidate:
    driver_profile_id: UUID
    vehicle_id: UUID
    distance_meters: float
    score: float
    breakdown: dict


def _ride_fk_name(kind: str) -> str:
    return "booking_id" if kind == "booking" else "ride_occurrence_id"


def target_for_booking(booking: Booking, duration_minutes: int) -> RideTarget:
    requirements = list(booking.accessibility_requirements or [])
    requirements.extend(_profile_accessibility(booking.passenger_profile.accessibility_requirements))
    return RideTarget("booking", booking.id, booking.passenger_profile_id, booking.scheduled_at,
                      booking.scheduled_at + timedelta(minutes=duration_minutes), booking.passenger_count,
                      requirements)


def target_for_occurrence(occurrence: RideOccurrence, duration_minutes: int) -> RideTarget:
    rule = occurrence.recurring_booking
    requirements = list(rule.accessibility_requirements or [])
    requirements.extend(_profile_accessibility(rule.passenger_profile.accessibility_requirements))
    return RideTarget("occurrence", occurrence.id, rule.passenger_profile_id, occurrence.scheduled_at,
                      occurrence.scheduled_at + timedelta(minutes=duration_minutes), rule.passenger_count,
                      requirements)


def _profile_accessibility(requirements: list[AccessibilityRequirement]) -> list[dict[str, object]]:
    return [{
        "need": item.need.value,
        "requires_wheelchair_access": item.requires_wheelchair_access,
        "requires_ramp": item.requires_ramp,
        "requires_lift": item.requires_lift,
        "requires_transfer_assistance": item.requires_transfer_assistance,
    } for item in requirements]


def _pickup_wkt(db: Session, target: RideTarget) -> str:
    if target.kind == "booking":
        statement = select(func.ST_AsText(cast(Booking.pickup_location, Geometry(srid=4326)))).where(Booking.id == target.id)
    else:
        statement = select(func.ST_AsText(cast(RecurringBooking.pickup_location, Geometry(srid=4326)))).join(
            RideOccurrence, RideOccurrence.recurring_booking_id == RecurringBooking.id
        ).where(RideOccurrence.id == target.id)
    return db.scalar(statement)


def _required_capabilities(requirements: list[dict]) -> tuple[set[VehicleCapabilityCode], bool, bool]:
    required: set[VehicleCapabilityCode] = set()
    wheelchair = False
    supported = True
    mappings = {
        "transfer_assistance": VehicleCapabilityCode.TRANSFER_ASSISTANCE,
        "visual_assistance": VehicleCapabilityCode.VISUAL_ASSISTANCE,
        "hearing_assistance": VehicleCapabilityCode.HEARING_ASSISTANCE,
        "service_animal": VehicleCapabilityCode.SERVICE_ANIMAL,
        "other": VehicleCapabilityCode.OTHER,
    }
    for requirement in requirements:
        need = str(requirement.get("need", "")).lower()
        wheelchair = wheelchair or need in {"wheelchair", "powered_wheelchair"} or bool(requirement.get("requires_wheelchair_access"))
        if need and need not in {"wheelchair", "powered_wheelchair", *mappings}:
            supported = False
        if requirement.get("requires_ramp"):
            required.add(VehicleCapabilityCode.WHEELCHAIR_RAMP)
        if requirement.get("requires_lift"):
            required.add(VehicleCapabilityCode.WHEELCHAIR_LIFT)
        if requirement.get("requires_wheelchair_securement"):
            required.add(VehicleCapabilityCode.WHEELCHAIR_SECUREMENT)
        if requirement.get("requires_step_free_entry"):
            required.add(VehicleCapabilityCode.STEP_FREE_ENTRY)
        if requirement.get("requires_assisted_entry"):
            required.add(VehicleCapabilityCode.ASSISTED_ENTRY)
        if requirement.get("requires_transfer_assistance"):
            required.add(VehicleCapabilityCode.TRANSFER_ASSISTANCE)
        if requirement.get("requires_extra_luggage_space"):
            required.add(VehicleCapabilityCode.EXTRA_LUGGAGE_SPACE)
        if requirement.get("requires_oxygen_storage"):
            required.add(VehicleCapabilityCode.OXYGEN_STORAGE)
        if requirement.get("required_capabilities"):
            try:
                required.update(VehicleCapabilityCode(code) for code in requirement["required_capabilities"])
            except (TypeError, ValueError):
                supported = False
        if need in mappings:
            required.add(mappings[need])
    return required, wheelchair, supported


def _driver_available(driver: DriverProfile, at: datetime, end: datetime) -> bool:
    if not driver.is_available or (driver.unavailable_until and driver.unavailable_until > at):
        return False
    if driver.licence_expiry < at.date():
        return False
    if not driver.availability_schedules:
        return True
    try:
        zone = ZoneInfo(driver.timezone_name)
    except ZoneInfoNotFoundError:
        return False
    local_start, local_end = at.astimezone(zone), end.astimezone(zone)
    if local_start.date() != local_end.date():
        return False
    return any(s.weekday == local_start.weekday() and s.start_time <= local_start.time().replace(tzinfo=None)
               and s.end_time >= local_end.time().replace(tzinfo=None) for s in driver.availability_schedules)


def discover_candidates(db: Session, target: RideTarget, exclude_driver_ids: set[UUID] | None = None,
                        ignore_assignment_id: UUID | None = None) -> list[Candidate]:
    settings = get_settings()
    if target.starts_at <= datetime.now(UTC):
        return []
    required, wheelchair, supported = _required_capabilities(target.requirements)
    if not supported:
        return []
    pickup = cast(func.ST_GeogFromText(_pickup_wkt(db, target)), Geography(geometry_type="POINT", srid=4326))
    distance = func.ST_Distance(DriverProfile.location, pickup)
    query = (select(DriverProfile, Vehicle, distance.label("distance"))
             .join(User, User.id == DriverProfile.user_id)
             .join(Vehicle, Vehicle.driver_profile_id == DriverProfile.id)
             .join(UserRoleAssignment, UserRoleAssignment.user_id == User.id)
             .where(User.status == AccountStatus.ACTIVE,
                    UserRoleAssignment.role == UserRole.DRIVER,
                    DriverProfile.verification_status == VerificationStatus.VERIFIED,
                    DriverProfile.background_status == BackgroundCheckStatus.CLEARED,
                    DriverProfile.location.is_not(None),
                    Vehicle.is_active.is_(True),
                    Vehicle.verification_status == VerificationStatus.VERIFIED,
                    Vehicle.seating_capacity >= target.passenger_count,
                    func.ST_DWithin(DriverProfile.location, pickup, settings.matching_pickup_radius_meters))
             .options(selectinload(DriverProfile.availability_schedules),
                      selectinload(DriverProfile.assistance_capabilities).selectinload(DriverCapability.capability),
                      selectinload(Vehicle.capabilities)))
    rows = db.execute(query).all()
    candidates: list[Candidate] = []
    now = datetime.now(UTC)
    attempted = exclude_driver_ids or set()
    for driver, vehicle, meters in rows:
        if driver.id in attempted:
            continue
        if (driver.location_updated_at is None or
                driver.location_updated_at < now - timedelta(minutes=settings.matching_location_max_age_minutes)):
            continue
        if not _driver_available(driver, target.starts_at, target.ends_at):
            continue
        if vehicle.insurance_expiry is not None and vehicle.insurance_expiry < target.starts_at.date():
            continue
        if wheelchair and (not vehicle.wheelchair_accessible or vehicle.wheelchair_spaces < 1):
            continue
        codes = {cap.code for cap in vehicle.capabilities}
        if not required.issubset(codes):
            continue
        driver_codes = {link.capability.code for link in driver.assistance_capabilities}
        driver_required = required & {
            VehicleCapabilityCode.TRANSFER_ASSISTANCE,
            VehicleCapabilityCode.VISUAL_ASSISTANCE,
            VehicleCapabilityCode.HEARING_ASSISTANCE,
            VehicleCapabilityCode.SERVICE_ANIMAL,
            VehicleCapabilityCode.ASSISTED_ENTRY,
            VehicleCapabilityCode.OTHER,
        }
        if not driver_required.issubset(driver_codes):
            continue
        driver_conflict_query = select(RideAssignment.id).where(
            RideAssignment.status.in_([AssignmentStatus.OFFERED, AssignmentStatus.ACCEPTED]),
            RideAssignment.driver_profile_id == driver.id,
            RideAssignment.starts_at < target.ends_at, RideAssignment.ends_at > target.starts_at)
        vehicle_conflict_query = select(RideAssignment.id).where(
            RideAssignment.status.in_([AssignmentStatus.OFFERED, AssignmentStatus.ACCEPTED]),
            RideAssignment.vehicle_id == vehicle.id,
            RideAssignment.starts_at < target.ends_at, RideAssignment.ends_at > target.starts_at)
        if ignore_assignment_id is not None:
            driver_conflict_query = driver_conflict_query.where(RideAssignment.id != ignore_assignment_id)
            vehicle_conflict_query = vehicle_conflict_query.where(RideAssignment.id != ignore_assignment_id)
        conflict = db.scalar(driver_conflict_query.limit(1))
        vehicle_conflict = db.scalar(vehicle_conflict_query.limit(1))
        if conflict or vehicle_conflict:
            continue
        meters = float(meters)
        distance_score = max(0.0, 1.0 - meters / settings.matching_pickup_radius_meters)
        score = distance_score * settings.matching_distance_weight
        candidates.append(Candidate(driver.id, vehicle.id, meters, score,
                                    {"distance_score": round(distance_score, 4),
                                     "distance_weight": settings.matching_distance_weight,
                                     "weighted_distance_score": round(score, 4),
                                     "distance_meters": round(meters, 1),
                                     "radius_meters": settings.matching_pickup_radius_meters,
                                     "ranking_signal": "straight_line_geography", "eta": None}))
    return sorted(candidates, key=lambda c: (-c.score, str(c.driver_profile_id), str(c.vehicle_id)))


def _lock_target(db: Session, target: RideTarget, *, admin_confirm: bool = False):
    model = Booking if target.kind == "booking" else RideOccurrence
    item = db.scalar(select(model).where(model.id == target.id).with_for_update())
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ride was not found.")
    if target.kind == "booking" and item.status is not BookingStatus.REQUESTED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Booking is not eligible for assignment.")
    if item.driver_profile_id is not None or item.vehicle_id is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ride already has a current assignment.")
    if target.kind == "occurrence":
        if item.status is not RideOccurrenceStatus.SCHEDULED:
            raise HTTPException(status.HTTP_409_CONFLICT, "Ride occurrence is not eligible for assignment.")
        if item.recurring_booking.status is not RecurringBookingStatus.ACTIVE:
            raise HTTPException(status.HTTP_409_CONFLICT, "Recurring schedule is not active.")
    ride_fk = RideAssignment.booking_id if target.kind == "booking" else RideAssignment.ride_occurrence_id
    open_offers = db.scalars(select(RideAssignment).where(
        ride_fk == target.id, RideAssignment.status == AssignmentStatus.OFFERED
    ).with_for_update()).all()
    now = datetime.now(UTC)
    for offer in open_offers:
        if offer.offer_expires_at and offer.offer_expires_at <= now:
            offer.status = AssignmentStatus.EXPIRED
            offer.responded_at = now
        elif admin_confirm:
            offer.status = AssignmentStatus.CANCELLED
            offer.responded_at = now
            offer.cancellation_reason = "Superseded by administrative assignment"
        else:
            raise HTTPException(status.HTTP_409_CONFLICT, "Ride already has an open driver offer.")
    accepted = db.scalar(select(RideAssignment.id).where(
        ride_fk == target.id,
        RideAssignment.status == AssignmentStatus.ACCEPTED).limit(1))
    if accepted:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ride already has an accepted assignment.")
    return item


def create_offer(db: Session, target: RideTarget, driver_id: UUID, vehicle_id: UUID,
                 actor: User | None, *, admin_confirm: bool = False,
                 exclude_driver_ids: set[UUID] | None = None) -> RideAssignment:
    _lock_target(db, target, admin_confirm=admin_confirm)
    found = next((c for c in discover_candidates(db, target, exclude_driver_ids)
                  if c.driver_profile_id == driver_id and c.vehicle_id == vehicle_id), None)
    if found is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Driver and vehicle are not eligible for this ride.")
    now = datetime.now(UTC)
    assignment = RideAssignment(
        **{_ride_fk_name(target.kind): target.id}, driver_profile_id=driver_id, vehicle_id=vehicle_id,
        status=AssignmentStatus.ACCEPTED if admin_confirm else AssignmentStatus.OFFERED,
        starts_at=target.starts_at, ends_at=target.ends_at,
        offer_expires_at=None if admin_confirm else now + timedelta(minutes=get_settings().matching_offer_expiry_minutes),
        responded_at=now if admin_confirm else None, created_by_user_id=actor.id if actor else None,
        accepted_by_user_id=actor.id if admin_confirm else None,
        score=found.score, ranking_breakdown=found.breakdown)
    db.add(assignment)
    try:
        if admin_confirm:
            _set_assigned(db, target, driver_id, vehicle_id)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Driver, vehicle, or ride was assigned concurrently.") from exc
    db.refresh(assignment)
    return assignment


def reassign_ride(db: Session, assignment_id: UUID, driver_id: UUID, vehicle_id: UUID,
                  actor: User) -> RideAssignment:
    old = db.scalar(select(RideAssignment).where(RideAssignment.id == assignment_id).with_for_update())
    if old is None or old.status is not AssignmentStatus.ACCEPTED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only an accepted assignment can be reassigned.")
    kind = "booking" if old.booking_id else "occurrence"
    ride_id = old.booking_id or old.ride_occurrence_id
    model = Booking if kind == "booking" else RideOccurrence
    item = db.scalar(select(model).where(model.id == ride_id).with_for_update())
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ride was not found.")
    if kind == "booking" and (item.status is not BookingStatus.CONFIRMED or item.scheduled_at <= datetime.now(UTC)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Only a future confirmed booking can be reassigned.")
    if kind == "occurrence" and (item.status is not RideOccurrenceStatus.SCHEDULED or
                                  item.recurring_booking.status is not RecurringBookingStatus.ACTIVE or
                                  item.scheduled_at <= datetime.now(UTC)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Only a future scheduled occurrence can be reassigned.")
    target = (target_for_booking(item, get_settings().matching_default_ride_duration_minutes) if kind == "booking"
              else target_for_occurrence(item, get_settings().matching_default_ride_duration_minutes))
    old.status = AssignmentStatus.REASSIGNMENT_REQUIRED
    old.responded_at = datetime.now(UTC)
    item.driver_profile_id = None
    item.vehicle_id = None
    if kind == "booking":
        item.status = BookingStatus.REQUESTED
    try:
        found = next((c for c in discover_candidates(db, target)
                      if c.driver_profile_id == driver_id and c.vehicle_id == vehicle_id), None)
        if found is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Replacement driver and vehicle are not eligible.")
        now = datetime.now(UTC)
        replacement = RideAssignment(
            **{_ride_fk_name(kind): ride_id}, driver_profile_id=driver_id, vehicle_id=vehicle_id,
            status=AssignmentStatus.OFFERED, starts_at=target.starts_at, ends_at=target.ends_at,
            offer_expires_at=now + timedelta(minutes=get_settings().matching_offer_expiry_minutes),
            created_by_user_id=actor.id, score=found.score, ranking_breakdown=found.breakdown)
        db.add(replacement)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Replacement driver or vehicle is no longer available.") from exc
    except Exception:
        db.rollback()
        raise
    db.refresh(replacement)
    return replacement


def _set_assigned(db: Session, target: RideTarget, driver_id: UUID, vehicle_id: UUID) -> None:
    item = db.get(Booking if target.kind == "booking" else RideOccurrence, target.id)
    item.driver_profile_id, item.vehicle_id = driver_id, vehicle_id
    if target.kind == "booking":
        item.status = BookingStatus.CONFIRMED


def respond_to_offer(db: Session, assignment_id: UUID, driver: DriverProfile, accept: bool,
                     reason: str | None = None) -> RideAssignment:
    assignment = db.scalar(select(RideAssignment).where(RideAssignment.id == assignment_id).with_for_update())
    if assignment is None or assignment.driver_profile_id != driver.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Assignment offer was not found.")
    if assignment.status is not AssignmentStatus.OFFERED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Assignment offer is no longer open.")
    now = datetime.now(UTC)
    if assignment.offer_expires_at and assignment.offer_expires_at <= now:
        assignment.status = AssignmentStatus.EXPIRED
        db.commit()
        raise HTTPException(status.HTTP_410_GONE, "Assignment offer has expired.")
    kind = "booking" if assignment.booking_id else "occurrence"
    target_id = assignment.booking_id or assignment.ride_occurrence_id
    model = Booking if kind == "booking" else RideOccurrence
    item = db.scalar(select(model).where(model.id == target_id).with_for_update())
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ride was not found.")
    ride_is_open = (
        item.status is BookingStatus.REQUESTED and item.driver_profile_id is None and item.vehicle_id is None
        if kind == "booking"
        else item.status is RideOccurrenceStatus.SCHEDULED and
        item.recurring_booking.status is RecurringBookingStatus.ACTIVE and
        item.driver_profile_id is None and item.vehicle_id is None
    )
    if not ride_is_open:
        if accept:
            assignment.status = AssignmentStatus.REJECTED
            assignment.responded_at = now
            assignment.rejection_reason = "Ride is no longer available."
            db.commit()
            raise HTTPException(status.HTTP_409_CONFLICT, "Ride is no longer available.")
        assignment.status = AssignmentStatus.REJECTED
        assignment.responded_at = now
        assignment.rejection_reason = (reason or "Driver declined.")[:500]
        db.commit()
        db.refresh(assignment)
        return assignment
    target = (target_for_booking(item, get_settings().matching_default_ride_duration_minutes)
              if kind == "booking" else
              target_for_occurrence(item, get_settings().matching_default_ride_duration_minutes))
    still_eligible = accept and any(
        c.driver_profile_id == assignment.driver_profile_id and c.vehicle_id == assignment.vehicle_id
        for c in discover_candidates(db, target, ignore_assignment_id=assignment.id)
    )
    if accept and not still_eligible:
        assignment.status = AssignmentStatus.CANCELLED
        assignment.responded_at = now
        db.commit()
        raise HTTPException(status.HTTP_409_CONFLICT, "Driver or vehicle no longer meets assignment requirements.")
    ride_fk = RideAssignment.booking_id if kind == "booking" else RideAssignment.ride_occurrence_id
    accepted = db.scalar(select(RideAssignment.id).where(
        ride_fk == target_id,
        RideAssignment.status == AssignmentStatus.ACCEPTED,
        RideAssignment.id != assignment.id).limit(1))
    assignment.responded_at = now
    if accept and accepted:
        assignment.status = AssignmentStatus.REJECTED
        assignment.rejection_reason = "Another offer was accepted first."
        db.commit()
        raise HTTPException(status.HTTP_409_CONFLICT, "Another driver has already accepted this ride.")
    assignment.status = AssignmentStatus.ACCEPTED if accept else AssignmentStatus.REJECTED
    assignment.rejection_reason = None if accept else (reason or "Driver declined.")[:500]
    if accept:
        _set_assigned(db, RideTarget(kind, target_id, item.passenger_profile_id if kind == "booking" else item.recurring_booking.passenger_profile_id,
                                     assignment.starts_at, assignment.ends_at,
                                     item.passenger_count if kind == "booking" else item.recurring_booking.passenger_count,
                                     item.accessibility_requirements if kind == "booking" else item.recurring_booking.accessibility_requirements),
                     assignment.driver_profile_id, assignment.vehicle_id)
        assignment.accepted_by_user_id = driver.user_id
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Driver or vehicle is no longer available.") from exc
    db.refresh(assignment)
    return assignment


def expire_offers(db: Session) -> int:
    now = datetime.now(UTC)
    rows = db.scalars(select(RideAssignment).where(RideAssignment.status == AssignmentStatus.OFFERED,
                                                   RideAssignment.offer_expires_at <= now).with_for_update(skip_locked=True)).all()
    for assignment in rows:
        assignment.status = AssignmentStatus.EXPIRED
        assignment.responded_at = now
    db.commit()
    return len(rows)


def cancel_ride_assignments(db: Session, kind: str, ride_id: UUID, reason: str) -> None:
    ride_fk = RideAssignment.booking_id if kind == "booking" else RideAssignment.ride_occurrence_id
    assignments = db.scalars(select(RideAssignment).where(
        ride_fk == ride_id,
        RideAssignment.status.in_([AssignmentStatus.OFFERED, AssignmentStatus.ACCEPTED]),
    ).with_for_update()).all()
    now = datetime.now(UTC)
    for assignment in assignments:
        assignment.status = AssignmentStatus.CANCELLED
        assignment.responded_at = now
        assignment.cancellation_reason = reason[:500]


def invalidate_driver_assignments(db: Session, driver_id: UUID, reason: str) -> None:
    _invalidate_assignments(db, RideAssignment.driver_profile_id == driver_id, reason)


def invalidate_vehicle_assignments(db: Session, vehicle_id: UUID, reason: str) -> None:
    _invalidate_assignments(db, RideAssignment.vehicle_id == vehicle_id, reason)


def _invalidate_assignments(db: Session, criterion, reason: str) -> None:
    now = datetime.now(UTC)
    assignments = db.scalars(select(RideAssignment).where(
        criterion, RideAssignment.status.in_([AssignmentStatus.OFFERED, AssignmentStatus.ACCEPTED]),
    ).with_for_update()).all()
    for assignment in assignments:
        if assignment.status is AssignmentStatus.OFFERED:
            assignment.status = AssignmentStatus.CANCELLED
            assignment.responded_at = now
            assignment.cancellation_reason = reason[:500]
            continue
        if assignment.starts_at <= now:
            continue
        assignment.status = AssignmentStatus.REASSIGNMENT_REQUIRED
        assignment.responded_at = now
        assignment.cancellation_reason = reason[:500]
        if assignment.booking_id:
            ride = db.scalar(select(Booking).where(Booking.id == assignment.booking_id).with_for_update())
            if ride and ride.status is BookingStatus.CONFIRMED:
                ride.driver_profile_id = None
                ride.vehicle_id = None
                ride.status = BookingStatus.REQUESTED
        elif assignment.ride_occurrence_id:
            ride = db.scalar(select(RideOccurrence).where(
                RideOccurrence.id == assignment.ride_occurrence_id).with_for_update())
            if ride and ride.status is RideOccurrenceStatus.SCHEDULED:
                ride.driver_profile_id = None
                ride.vehicle_id = None
