from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.db.models import (
    DriverAuditEvent,
    DriverCapability,
    DriverProfile,
    DriverVerificationDocument,
    UserRoleAssignment,
    Vehicle,
    VehicleCapability,
)
from app.db.models.enums import (
    BackgroundCheckStatus,
    UserRole,
    VehicleCapabilityCode,
    VerificationDocumentType,
    VerificationStatus,
)
from app.schemas.drivers import DriverApplicationWrite, DriverCapabilitiesWrite, VehicleWrite
from app.services.matching import invalidate_driver_assignments

MAX_DOCUMENT_BYTES = 10 * 1024 * 1024
ALLOWED_DOCUMENT_TYPES = {
    VerificationDocumentType.DRIVING_LICENCE,
    VerificationDocumentType.IDENTITY,
    VerificationDocumentType.VEHICLE_REGISTRATION,
    VerificationDocumentType.VEHICLE_INSURANCE,
    VerificationDocumentType.POLLUTION_CERTIFICATE,
}
FILE_SIGNATURES = {
    "application/pdf": (b"%PDF-", ".pdf"),
    "image/jpeg": (b"\xff\xd8\xff", ".jpg"),
    "image/png": (b"\x89PNG\r\n\x1a\n", ".png"),
}


def get_driver_profile(db: Session, user_id: UUID) -> DriverProfile:
    profile = db.scalar(
        select(DriverProfile)
        .where(DriverProfile.user_id == user_id)
        .options(selectinload(DriverProfile.availability_schedules))
    )
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Driver application was not found.")
    return profile


def create_application(db: Session, user_id: UUID, data: DriverApplicationWrite) -> DriverProfile:
    if db.scalar(select(DriverProfile.id).where(DriverProfile.user_id == user_id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "A driver application already exists.")
    profile = DriverProfile(
        user_id=user_id,
        legal_name=data.legal_name,
        address=data.address,
        date_of_birth=data.date_of_birth,
        licence_number=data.licence_number,
        licence_issuing_country=data.licence_issuing_country,
        licence_expiry=data.licence_expiry,
        years_experience=data.years_experience,
        emergency_contact_name=data.emergency_contact_name,
        emergency_contact_phone=data.emergency_contact_phone,
        verification_status=VerificationStatus.PENDING,
        background_status=BackgroundCheckStatus.PENDING,
    )
    db.add(profile)
    db.flush()
    db.add(DriverAuditEvent(driver_profile_id=profile.id, actor_user_id=user_id, action="application_submitted"))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "A driver application could not be submitted.") from exc
    db.refresh(profile)
    return profile


async def save_document(
    db: Session,
    profile: DriverProfile,
    content: bytes,
    mime: str,
    document_type: VerificationDocumentType,
    vehicle_id: UUID | None,
) -> DriverVerificationDocument:
    if document_type not in ALLOWED_DOCUMENT_TYPES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "This document type is not accepted.")
    if document_type in {VerificationDocumentType.VEHICLE_REGISTRATION, VerificationDocumentType.VEHICLE_INSURANCE, VerificationDocumentType.POLLUTION_CERTIFICATE} and vehicle_id is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Select a vehicle for this document.")
    if vehicle_id is not None:
        vehicle = db.scalar(select(Vehicle).where(Vehicle.id == vehicle_id, Vehicle.driver_profile_id == profile.id))
        if vehicle is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Vehicle was not found.")

    if len(content) > min(MAX_DOCUMENT_BYTES, get_settings().driver_document_max_bytes):
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Document exceeds the maximum allowed size.")
    signature = FILE_SIGNATURES.get(mime)
    if signature is None or not content.startswith(signature[0]):
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Upload a valid PDF, JPEG or PNG document.")

    root = get_settings().driver_document_storage_path.resolve()
    root.mkdir(parents=True, exist_ok=True)
    key = f"{profile.id}/{uuid4()}{signature[1]}"
    target = root / key
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    record = DriverVerificationDocument(
        driver_profile_id=profile.id,
        vehicle_id=vehicle_id,
        document_type=document_type,
        status=VerificationStatus.PENDING,
        storage_key=key,
        content_type=mime,
        file_size=len(content),
    )
    db.add(record)
    db.add(DriverAuditEvent(driver_profile_id=profile.id, actor_user_id=profile.user_id, action="document_uploaded", details=document_type.value))
    try:
        db.commit()
    except Exception:
        db.rollback()
        target.unlink(missing_ok=True)
        raise
    db.refresh(record)
    return record


def document_path(storage_key: str) -> Path:
    root = get_settings().driver_document_storage_path.resolve()
    target = (root / storage_key).resolve()
    if not target.is_relative_to(root):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document was not found.")
    if not target.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document was not found.")
    return target


def save_vehicle(db: Session, profile: DriverProfile, data: VehicleWrite) -> Vehicle:
    already_registered = db.scalar(
        select(Vehicle.id).where(
            Vehicle.registration_region == data.registration_region,
            Vehicle.registration_number == data.registration_number,
        )
    )
    if already_registered is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "A vehicle with this registration already exists.")
    try:
        with db.begin_nested():
            vehicle = Vehicle(
                driver_profile_id=profile.id,
                registration_number=data.registration_number,
                registration_region=data.registration_region,
                make=data.make,
                model=data.model,
                model_year=data.model_year,
                colour=data.colour,
                category=data.category,
                seating_capacity=data.seating_capacity,
                wheelchair_accessible=data.wheelchair_accessible,
                wheelchair_spaces=data.wheelchair_spaces,
                insurance_expiry=data.insurance_expiry,
                registration_details=data.registration_details,
                verification_status=VerificationStatus.PENDING,
                is_active=False,
            )
            db.add(vehicle)
            capabilities: list[VehicleCapability] = []
            for code in data.capabilities:
                capability = db.scalar(select(VehicleCapability).where(VehicleCapability.code == code))
                if capability is None:
                    capability = VehicleCapability(code=code, name=code.value.replace("_", " ").title())
                    db.add(capability)
                capabilities.append(capability)
            vehicle.capabilities = capabilities
            db.flush()
            db.add(DriverAuditEvent(driver_profile_id=profile.id, actor_user_id=profile.user_id, action="vehicle_submitted", details=str(vehicle.id)))
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "A vehicle with this registration already exists.") from exc
    db.refresh(vehicle)
    return vehicle


def admin_decide_driver(db: Session, profile: DriverProfile, actor_id: UUID, status_value: VerificationStatus, background: BackgroundCheckStatus, reason: str | None) -> None:
    if status_value is not VerificationStatus.VERIFIED or background is not BackgroundCheckStatus.CLEARED:
        invalidate_driver_assignments(db, profile.id, reason or "Driver approval was withdrawn")
    profile.verification_status = status_value
    profile.background_status = background
    profile.review_feedback = reason
    profile.verified_at = datetime.now(UTC) if status_value is VerificationStatus.VERIFIED else None
    role = db.scalar(select(UserRoleAssignment).where(UserRoleAssignment.user_id == profile.user_id, UserRoleAssignment.role == UserRole.DRIVER))
    if status_value is VerificationStatus.VERIFIED and background is BackgroundCheckStatus.CLEARED:
        if role is None:
            db.add(UserRoleAssignment(user_id=profile.user_id, role=UserRole.DRIVER))
    elif role is not None:
        db.delete(role)
    if status_value is not VerificationStatus.VERIFIED or background is not BackgroundCheckStatus.CLEARED:
        profile.is_available = False
        for vehicle in profile.vehicles:
            vehicle.is_active = False
    db.add(DriverAuditEvent(driver_profile_id=profile.id, actor_user_id=actor_id, action=f"driver_{status_value.value}", details=reason))
    db.commit()


def set_driver_assistance_capabilities(
    db: Session, profile_id: UUID, actor_id: UUID, data: DriverCapabilitiesWrite
) -> list[VehicleCapabilityCode]:
    profile = db.scalar(select(DriverProfile).where(DriverProfile.id == profile_id).with_for_update())
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Driver profile was not found.")
    db.query(DriverCapability).filter_by(driver_profile_id=profile.id).delete()
    result: list[DriverCapability] = []
    for code in data.capabilities:
        capability = db.scalar(select(VehicleCapability).where(VehicleCapability.code == code))
        if capability is None:
            capability = VehicleCapability(code=code, name=code.value.replace("_", " ").title())
            db.add(capability)
            db.flush()
        result.append(DriverCapability(
            driver_profile_id=profile.id, capability_id=capability.id,
            approved_by_user_id=actor_id, verified_at=datetime.now(UTC),
        ))
    db.add_all(result)
    db.add(DriverAuditEvent(driver_profile_id=profile.id, actor_user_id=actor_id,
                            action="assistance_capabilities_reviewed",
                            details=",".join(code.value for code in data.capabilities)))
    db.commit()
    return data.capabilities


def is_driver(db: Session, user_id: UUID) -> bool:
    return db.scalar(select(UserRoleAssignment.user_id).where(UserRoleAssignment.user_id == user_id, UserRoleAssignment.role == UserRole.DRIVER)) is not None
