from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import active_user, require_roles
from app.core.config import get_settings
from app.db.dependencies import get_db
from app.db.models import (
    DriverAvailabilitySchedule,
    DriverQualification,
    DriverVerificationDocument,
    User,
    Vehicle,
)
from app.db.models.enums import UserRole, VerificationDocumentType, VerificationStatus
from app.schemas.drivers import (
    AvailabilityScheduleRead,
    AvailabilityScheduleWrite,
    DriverApplicationWrite,
    DriverAvailabilityWrite,
    DriverDocumentRead,
    DriverProfileRead,
    DriverQualificationRead,
    DriverQualificationWrite,
    VehicleRead,
    VehicleWrite,
)
from app.services.drivers import (
    create_application,
    document_path,
    get_driver_profile,
    is_driver,
    save_document,
    save_vehicle,
)
from app.services.matching import invalidate_driver_assignments

router = APIRouter(prefix="/drivers", tags=["drivers"])
driver_user = require_roles(UserRole.DRIVER)


@router.get("/me/qualifications", response_model=list[DriverQualificationRead])
def list_my_qualifications(user: User = Depends(driver_user), db: Session = Depends(get_db)):
    profile = get_driver_profile(db, user.id)
    return list(db.scalars(
        select(DriverQualification)
        .where(DriverQualification.driver_profile_id == profile.id)
        .order_by(DriverQualification.updated_at.desc())
    ))


@router.post("/me/qualifications", response_model=DriverQualificationRead, status_code=status.HTTP_201_CREATED)
def submit_qualification(data: DriverQualificationWrite, user: User = Depends(driver_user), db: Session = Depends(get_db)):
    profile = get_driver_profile(db, user.id)
    if data.supporting_document_id is not None:
        document = db.scalar(select(DriverVerificationDocument).where(
            DriverVerificationDocument.id == data.supporting_document_id,
            DriverVerificationDocument.driver_profile_id == profile.id,
        ))
        if document is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Supporting document was not found.")
    existing = db.scalar(select(DriverQualification).where(
        DriverQualification.driver_profile_id == profile.id,
        DriverQualification.qualification_type == data.qualification_type,
    ).with_for_update())
    if existing is not None:
        if existing.status is VerificationStatus.VERIFIED:
            raise HTTPException(status.HTTP_409_CONFLICT, "This qualification is already verified.")
        existing.description = data.description
        existing.expires_at = data.expires_at
        existing.supporting_document_id = data.supporting_document_id
        existing.status = VerificationStatus.PENDING
        existing.review_reason = None
        existing.verified_at = None
        existing.reviewed_by_user_id = None
        db.commit()
        db.refresh(existing)
        return existing
    qualification = DriverQualification(
        driver_profile_id=profile.id,
        qualification_type=data.qualification_type,
        description=data.description.strip(),
        expires_at=data.expires_at,
        supporting_document_id=data.supporting_document_id,
        status=VerificationStatus.PENDING,
    )
    db.add(qualification)
    db.commit()
    db.refresh(qualification)
    return qualification


@router.post("/me/application", response_model=DriverProfileRead, status_code=status.HTTP_201_CREATED)
def submit_application(data: DriverApplicationWrite, user: User = Depends(active_user), db: Session = Depends(get_db)):
    return create_application(db, user.id, data)


@router.get("/me", response_model=DriverProfileRead)
def my_driver_profile(user: User = Depends(active_user), db: Session = Depends(get_db)):
    return get_driver_profile(db, user.id)


@router.patch("/me/application", response_model=DriverProfileRead)
def update_application(data: DriverApplicationWrite, user: User = Depends(active_user), db: Session = Depends(get_db)):
    profile = get_driver_profile(db, user.id)
    incomplete_legacy_profile = (
        profile.verification_status is VerificationStatus.PENDING
        and profile.legal_name is None
        and not is_driver(db, user.id)
    )
    if profile.verification_status not in {VerificationStatus.NOT_SUBMITTED, VerificationStatus.REJECTED} and not incomplete_legacy_profile:
        raise HTTPException(status.HTTP_409_CONFLICT, "Applications can only be edited before review or after rejection.")
    for field, value in data.model_dump().items():
        setattr(profile, field, value)
    profile.verification_status = VerificationStatus.PENDING
    profile.review_feedback = None
    db.commit()
    db.refresh(profile)
    return profile


@router.post(
    "/me/documents",
    response_model=DriverDocumentRead,
    status_code=status.HTTP_201_CREATED,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/pdf": {"schema": {"type": "string", "format": "binary"}},
                "image/jpeg": {"schema": {"type": "string", "format": "binary"}},
                "image/png": {"schema": {"type": "string", "format": "binary"}},
            },
        }
    },
)
async def upload_document(
    request: Request,
    document_type: VerificationDocumentType = Query(...),
    vehicle_id: UUID | None = Query(default=None),
    user: User = Depends(active_user),
    db: Session = Depends(get_db),
):
    profile = get_driver_profile(db, user.id)
    content_length = request.headers.get("content-length")
    max_bytes = get_settings().driver_document_max_bytes
    if content_length and content_length.isdigit() and int(content_length) > max_bytes:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Document exceeds the maximum allowed size.")
    content_buffer = bytearray()
    async for chunk in request.stream():
        content_buffer.extend(chunk)
        if len(content_buffer) > max_bytes:
            raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Document exceeds the maximum allowed size.")
    content = bytes(content_buffer)
    return await save_document(db, profile, content, request.headers.get("content-type", ""), document_type, vehicle_id)


@router.get("/me/documents", response_model=list[DriverDocumentRead])
def list_my_documents(user: User = Depends(active_user), db: Session = Depends(get_db)):
    profile = get_driver_profile(db, user.id)
    return list(db.scalars(select(DriverVerificationDocument).where(DriverVerificationDocument.driver_profile_id == profile.id).order_by(DriverVerificationDocument.uploaded_at.desc())))


@router.get("/me/documents/{document_id}")
def download_my_document(document_id: UUID, user: User = Depends(active_user), db: Session = Depends(get_db)):
    profile = get_driver_profile(db, user.id)
    document = db.scalar(select(DriverVerificationDocument).where(DriverVerificationDocument.id == document_id, DriverVerificationDocument.driver_profile_id == profile.id))
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document was not found.")
    path = document_path(document.storage_key)
    return FileResponse(path, media_type=document.content_type, filename=f"{document.id}{path.suffix}", content_disposition_type="attachment")


@router.get("/me/vehicles", response_model=list[VehicleRead])
def list_my_vehicles(user: User = Depends(active_user), db: Session = Depends(get_db)):
    profile = get_driver_profile(db, user.id)
    return list(db.scalars(select(Vehicle).where(Vehicle.driver_profile_id == profile.id).options(selectinload(Vehicle.capabilities))))


@router.post("/me/vehicles", response_model=VehicleRead, status_code=status.HTTP_201_CREATED)
def register_vehicle(data: VehicleWrite, user: User = Depends(driver_user), db: Session = Depends(get_db)):
    profile = get_driver_profile(db, user.id)
    return save_vehicle(db, profile, data)


@router.patch("/me/availability", response_model=DriverProfileRead)
def update_availability(data: DriverAvailabilityWrite, user: User = Depends(driver_user), db: Session = Depends(get_db)):
    profile = get_driver_profile(db, user.id)
    if profile.verification_status is not VerificationStatus.VERIFIED:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only approved drivers can update availability.")
    profile.is_available = data.is_available
    profile.unavailable_until = data.unavailable_until
    if not data.is_available:
        invalidate_driver_assignments(db, profile.id, "Driver marked unavailable")
    db.commit()
    db.refresh(profile)
    return profile


@router.put("/me/availability/schedule", response_model=list[AvailabilityScheduleRead])
def set_availability_schedule(data: list[AvailabilityScheduleWrite], timezone_name: str = Query(default="UTC", max_length=64), user: User = Depends(driver_user), db: Session = Depends(get_db)):
    profile = get_driver_profile(db, user.id)
    if profile.verification_status is not VerificationStatus.VERIFIED:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only approved drivers can update availability.")
    try:
        ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Unknown IANA timezone.") from exc
    profile.timezone_name = timezone_name
    db.query(DriverAvailabilitySchedule).filter_by(driver_profile_id=profile.id).delete()
    schedules = [DriverAvailabilitySchedule(driver_profile_id=profile.id, **item.model_dump()) for item in data]
    db.add_all(schedules)
    db.commit()
    return schedules
