"""Emergency incident activation, authorization, and auditable state changes."""
from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException, status
from geoalchemy2 import Geometry, WKTElement
from sqlalchemy import and_, cast, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import (
    Booking,
    DriverProfile,
    EmergencyIncident,
    EmergencyIncidentStatusEvent,
    PassengerProfile,
    RideAssignment,
    RideOccurrence,
    TrustedContact,
    User,
)
from app.db.models.enums import (
    AccountStatus,
    AssignmentStatus,
    BookingStatus,
    EmergencyStatus,
    RideOccurrenceStatus,
    UserRole,
)
from app.schemas.emergency import EmergencyActivation, EmergencyIncidentRead, EmergencyRideType
from app.services.bookings import passenger_for_user
from app.services.notifications import enqueue_for_roles, enqueue_notification


def _ride_assignment(db: Session, ride_type: EmergencyRideType, ride_id: UUID, now: datetime) -> RideAssignment | None:
    ride_fk = RideAssignment.booking_id if ride_type is EmergencyRideType.BOOKING else RideAssignment.ride_occurrence_id
    return db.scalar(
        select(RideAssignment)
        .where(
            ride_fk == ride_id,
            RideAssignment.status == AssignmentStatus.ACCEPTED,
            RideAssignment.starts_at <= now,
            RideAssignment.ends_at >= now,
        )
        .order_by(RideAssignment.created_at.desc())
        .limit(1)
        .with_for_update()
    )


def _get_owned_ride(db: Session, passenger_id: UUID, request: EmergencyActivation):
    if request.ride_type is EmergencyRideType.BOOKING:
        ride = db.scalar(
            select(Booking).where(
                Booking.id == request.ride_id,
                Booking.passenger_profile_id == passenger_id,
            ).with_for_update()
        )
        if ride is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Ride was not found.")
        if ride.status is not BookingStatus.CONFIRMED:
            raise HTTPException(status.HTTP_409_CONFLICT, "SOS is only available for an active assigned ride.")
    else:
        ride = db.scalar(
            select(RideOccurrence)
            .join(RideOccurrence.recurring_booking)
            .where(
                RideOccurrence.id == request.ride_id,
                RideOccurrence.recurring_booking.has(passenger_profile_id=passenger_id),
            ).with_for_update()
        )
        if ride is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Ride was not found.")
        if ride.status not in {RideOccurrenceStatus.DRIVER_EN_ROUTE, RideOccurrenceStatus.PICKED_UP}:
            raise HTTPException(status.HTTP_409_CONFLICT, "SOS is only available for an active assigned ride.")
    return ride


def _coordinate_point(latitude: float | None, longitude: float | None):
    if latitude is None or longitude is None:
        return None
    return WKTElement(f"POINT({longitude} {latitude})", srid=4326)


def _notify_trusted_contacts(db: Session, incident: EmergencyIncident, passenger: PassengerProfile) -> None:
    """Notify only explicitly opted-in contacts whose account has a verified matching channel."""
    verified_phone = and_(
        TrustedContact.phone_number == User.phone_number,
        User.phone_verified_at.is_not(None),
    )
    verified_email = or_(
        TrustedContact.email.is_(None),
        and_(func.lower(func.trim(TrustedContact.email)) == User.email, User.email_verified_at.is_not(None)),
    )
    recipients = db.execute(
        select(User.id)
        .join(
            TrustedContact,
            and_(TrustedContact.passenger_profile_id == passenger.id, verified_phone, verified_email),
        )
        .where(TrustedContact.notify_on_emergency.is_(True), User.status == AccountStatus.ACTIVE,
               User.id != passenger.user_id)
    ).scalars().all()
    for recipient_id in set(recipients):
        enqueue_notification(
            db,
            user_id=recipient_id,
            category="safety",
            event_type="emergency.activated",
            event_key=f"emergency:{incident.id}:trusted-contact:{recipient_id}",
            title="Emergency incident activated",
            message=f"An emergency incident was activated. Reference: {incident.incident_reference}.",
            related_entity_type="emergency_incident",
            related_entity_id=incident.id,
        )


def activate_incident(db: Session, user: User, data: EmergencyActivation, idempotency_key: str) -> EmergencyIncident:
    passenger = passenger_for_user(db, user)
    prior = db.scalar(select(EmergencyIncident).where(
        EmergencyIncident.passenger_profile_id == passenger.id,
        EmergencyIncident.idempotency_key == idempotency_key,
    ))
    if prior is not None:
        if (prior.booking_id if data.ride_type is EmergencyRideType.BOOKING else prior.ride_occurrence_id) != data.ride_id:
            raise HTTPException(status.HTTP_409_CONFLICT, "Idempotency key was already used for another ride.")
        return prior

    now = datetime.now(UTC)
    ride = _get_owned_ride(db, passenger.id, data)
    assignment = _ride_assignment(db, data.ride_type, ride.id, now)
    if assignment is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "SOS is only available while an assigned ride is active.")
    incident = EmergencyIncident(
        passenger_profile_id=passenger.id,
        booking_id=ride.id if data.ride_type is EmergencyRideType.BOOKING else None,
        ride_occurrence_id=ride.id if data.ride_type is EmergencyRideType.OCCURRENCE else None,
        driver_profile_id=assignment.driver_profile_id,
        status=EmergencyStatus.ACTIVE,
        summary=data.incident_type,
        details=data.description,
        location=_coordinate_point(data.latitude, data.longitude),
        occurred_at=now,
        idempotency_key=idempotency_key,
    )
    db.add(incident)
    try:
        db.flush()
        db.add(EmergencyIncidentStatusEvent(
            incident_id=incident.id, previous_status=None, status=EmergencyStatus.ACTIVE,
            actor_user_id=user.id, reason="Passenger activated SOS.", created_at=now,
        ))
        _notify_trusted_contacts(db, incident, passenger)
        driver_user_id = db.scalar(select(DriverProfile.user_id).where(
            DriverProfile.id == assignment.driver_profile_id
        ))
        if driver_user_id is not None:
            enqueue_notification(
                db, user_id=driver_user_id, category="safety", event_type="emergency.activated",
                event_key=f"emergency:{incident.id}:driver:{driver_user_id}",
                title="SOS activated for your assigned ride",
                message=f"An emergency incident was activated. Reference: {incident.incident_reference}.",
                related_entity_type="emergency_incident", related_entity_id=incident.id,
            )
        enqueue_for_roles(
            db,
            roles=(UserRole.ADMIN.value,),
            category="safety",
            event_type="emergency.activated",
            event_key=f"emergency:{incident.id}:admin",
            title="Emergency incident requires review",
            message=f"Emergency incident {incident.incident_reference} was activated.",
            related_entity_type="emergency_incident",
            related_entity_id=incident.id,
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        prior = db.scalar(select(EmergencyIncident).where(
            EmergencyIncident.passenger_profile_id == passenger.id,
            EmergencyIncident.idempotency_key == idempotency_key,
        ))
        if prior is not None and (prior.booking_id if data.ride_type is EmergencyRideType.BOOKING else prior.ride_occurrence_id) == data.ride_id:
            return prior
        raise HTTPException(status.HTTP_409_CONFLICT, "An incident with this idempotency key already exists.")
    db.refresh(incident)
    return incident


def get_incident(db: Session, incident_id: UUID) -> EmergencyIncident:
    incident = db.scalar(
        select(EmergencyIncident).where(EmergencyIncident.id == incident_id)
        .with_for_update(read=True)
    )
    if incident is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Emergency incident was not found.")
    return incident


def transition_incident(
    db: Session, incident: EmergencyIncident, target: EmergencyStatus, actor: User,
    *, reason: str | None, is_admin: bool,
) -> EmergencyIncident:
    allowed = {
        EmergencyStatus.ACTIVE: {EmergencyStatus.ACKNOWLEDGED, EmergencyStatus.RESOLVED, EmergencyStatus.FALSE_ALARM},
        EmergencyStatus.ACKNOWLEDGED: {EmergencyStatus.RESOLVED, EmergencyStatus.FALSE_ALARM},
        EmergencyStatus.RESOLVED: set(),
        EmergencyStatus.FALSE_ALARM: set(),
    }
    if target not in allowed[incident.status]:
        raise HTTPException(status.HTTP_409_CONFLICT, "Invalid emergency incident status transition.")
    if target is EmergencyStatus.FALSE_ALARM and not is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only administrators may mark an incident as a false alarm.")
    previous = incident.status
    now = datetime.now(UTC)
    incident.status = target
    if target in {EmergencyStatus.RESOLVED, EmergencyStatus.FALSE_ALARM}:
        incident.resolved_at = now
    db.add(EmergencyIncidentStatusEvent(
        incident_id=incident.id, previous_status=previous, status=target,
        actor_user_id=actor.id, reason=reason, created_at=now,
    ))
    passenger = db.get(PassengerProfile, incident.passenger_profile_id)
    if passenger:
        enqueue_notification(
            db, user_id=passenger.user_id, category="safety",
            event_type=f"emergency.{target.value}",
            event_key=f"emergency:{incident.id}:status:{target.value}",
            title="Emergency incident updated",
            message=f"Emergency incident {incident.incident_reference} is now {target.value}.",
            related_entity_type="emergency_incident", related_entity_id=incident.id,
        )
    db.commit()
    db.refresh(incident)
    return incident


def incident_read(db: Session, incident: EmergencyIncident, *, include_actor: bool = False) -> EmergencyIncidentRead:
    if incident.booking_id is not None:
        ride_type, ride_id = EmergencyRideType.BOOKING, incident.booking_id
    elif incident.ride_occurrence_id is not None:
        ride_type, ride_id = EmergencyRideType.OCCURRENCE, incident.ride_occurrence_id
    else:
        ride_type, ride_id = None, None
    latitude = longitude = None
    if incident.location is not None:
        location = cast(EmergencyIncident.location, Geometry(srid=4326))
        longitude, latitude = db.execute(
            select(func.ST_X(location), func.ST_Y(location)).where(EmergencyIncident.id == incident.id)
        ).one()
    history = [
        {
            "previous_status": event.previous_status,
            "status": event.status,
            "actor_user_id": event.actor_user_id if include_actor else None,
            "reason": event.reason,
            "created_at": event.created_at,
        }
        for event in incident.status_history
    ]
    return EmergencyIncidentRead(
        id=incident.id,
        incident_reference=incident.incident_reference,
        status=incident.status,
        incident_type=incident.summary,
        description=incident.details,
        ride_type=ride_type,
        ride_id=ride_id,
        driver_profile_id=incident.driver_profile_id,
        latitude=latitude,
        longitude=longitude,
        occurred_at=incident.occurred_at,
        created_at=incident.created_at,
        updated_at=incident.updated_at,
        status_history=history,
    )
