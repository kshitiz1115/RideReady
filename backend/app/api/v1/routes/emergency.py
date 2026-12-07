from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import active_user, require_roles
from app.db.dependencies import get_db
from app.db.models import DriverProfile, EmergencyIncident, PassengerProfile, User
from app.db.models.enums import EmergencyStatus, UserRole
from app.schemas.emergency import (
    EmergencyActivation,
    EmergencyIncidentListRead,
    EmergencyIncidentRead,
    EmergencyStatusChange,
)
from app.services.emergency import (
    activate_incident,
    get_incident,
    incident_read,
    transition_incident,
)

router = APIRouter(tags=["emergency"])
passenger_user = require_roles(UserRole.PASSENGER)
driver_user = require_roles(UserRole.DRIVER)
admin_user = require_roles(UserRole.ADMIN)


def _roles(user: User) -> set[UserRole]:
    return {assignment.role for assignment in user.role_assignments}


def _authorized_incident(db: Session, incident_id: UUID, user: User) -> EmergencyIncident:
    incident = get_incident(db, incident_id)
    roles = _roles(user)
    if UserRole.ADMIN in roles:
        return incident
    if UserRole.PASSENGER in roles:
        passenger = db.scalar(select(PassengerProfile).where(PassengerProfile.user_id == user.id))
        if passenger and incident.passenger_profile_id == passenger.id:
            return incident
    if UserRole.DRIVER in roles:
        driver = db.scalar(select(DriverProfile).where(DriverProfile.user_id == user.id))
        if driver and incident.driver_profile_id == driver.id:
            return incident
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Emergency incident was not found.")


@router.post(
    "/emergency/incidents",
    response_model=EmergencyIncidentRead,
    status_code=status.HTTP_201_CREATED,
    summary="Activate an in-app SOS incident for an active assigned ride",
)
def activate_sos(
    data: EmergencyActivation,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=128),
    user: User = Depends(passenger_user),
    db: Session = Depends(get_db),
):
    return incident_read(db, activate_incident(db, user, data, idempotency_key))


@router.get("/emergency/incidents/{incident_id}", response_model=EmergencyIncidentRead)
def read_incident(incident_id: UUID, user: User = Depends(active_user), db: Session = Depends(get_db)):
    incident = _authorized_incident(db, incident_id, user)
    return incident_read(db, incident, include_actor=UserRole.ADMIN in _roles(user))


@router.get("/drivers/me/emergency-incidents", response_model=EmergencyIncidentListRead)
def driver_incidents(
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=10000),
    user: User = Depends(driver_user),
    db: Session = Depends(get_db),
):
    driver = db.scalar(select(DriverProfile).where(DriverProfile.user_id == user.id))
    if driver is None:
        return EmergencyIncidentListRead(items=[], total=0, limit=limit, offset=offset)
    base = select(EmergencyIncident).where(EmergencyIncident.driver_profile_id == driver.id)
    items = list(db.scalars(
        base.options(selectinload(EmergencyIncident.status_history))
        .order_by(EmergencyIncident.occurred_at.desc(), EmergencyIncident.id)
        .limit(limit).offset(offset)
    ))
    total = db.scalar(select(func.count()).select_from(EmergencyIncident).where(
        EmergencyIncident.driver_profile_id == driver.id
    )) or 0
    return EmergencyIncidentListRead(
        items=[incident_read(db, item) for item in items], total=total, limit=limit, offset=offset
    )


@router.post("/drivers/me/emergency-incidents/{incident_id}/acknowledge", response_model=EmergencyIncidentRead)
def driver_acknowledge(
    incident_id: UUID, user: User = Depends(driver_user), db: Session = Depends(get_db)
):
    incident = _authorized_incident(db, incident_id, user)
    return incident_read(db, transition_incident(
        db, incident, EmergencyStatus.ACKNOWLEDGED, user, reason="Acknowledged by assigned driver.", is_admin=False
    ))


@router.get("/admin/emergency/incidents", response_model=EmergencyIncidentListRead)
def admin_list_incidents(
    incident_status: EmergencyStatus | None = Query(default=None, alias="status"),
    occurred_after: datetime | None = None,
    occurred_before: datetime | None = None,
    reference: str | None = Query(default=None, min_length=4, max_length=20),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=10000),
    user: User = Depends(admin_user),
    db: Session = Depends(get_db),
):
    del user
    if occurred_after and occurred_after.tzinfo is None or occurred_before and occurred_before.tzinfo is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Date filters must include a timezone.")
    filters = []
    if incident_status is not None:
        filters.append(EmergencyIncident.status == incident_status)
    if occurred_after is not None:
        filters.append(EmergencyIncident.occurred_at >= occurred_after)
    if occurred_before is not None:
        filters.append(EmergencyIncident.occurred_at <= occurred_before)
    if reference:
        filters.append(EmergencyIncident.incident_reference.ilike(reference))
    base = select(EmergencyIncident).where(*filters)
    items = list(db.scalars(
        base.options(selectinload(EmergencyIncident.status_history))
        .order_by(EmergencyIncident.occurred_at.desc(), EmergencyIncident.id)
        .limit(limit).offset(offset)
    ))
    total = db.scalar(select(func.count()).select_from(EmergencyIncident).where(*filters)) or 0
    return EmergencyIncidentListRead(
        items=[incident_read(db, item, include_actor=True) for item in items],
        total=total, limit=limit, offset=offset,
    )


@router.get("/admin/emergency/incidents/{incident_id}", response_model=EmergencyIncidentRead)
def admin_get_incident(
    incident_id: UUID, user: User = Depends(admin_user), db: Session = Depends(get_db)
):
    del user
    return incident_read(db, get_incident(db, incident_id), include_actor=True)


@router.patch("/admin/emergency/incidents/{incident_id}/status", response_model=EmergencyIncidentRead)
def admin_change_status(
    incident_id: UUID,
    data: EmergencyStatusChange,
    user: User = Depends(admin_user),
    db: Session = Depends(get_db),
):
    incident = db.scalar(
        select(EmergencyIncident).where(EmergencyIncident.id == incident_id)
        .options(selectinload(EmergencyIncident.status_history)).with_for_update()
    )
    if incident is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Emergency incident was not found.")
    return incident_read(
        db,
        transition_incident(db, incident, data.status, user, reason=data.reason, is_admin=True),
        include_actor=True,
    )
