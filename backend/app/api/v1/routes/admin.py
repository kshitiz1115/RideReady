from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import require_roles
from app.db.dependencies import get_db
from app.db.models import (
    DriverAuditEvent,
    DriverProfile,
    DriverQualification,
    DriverVerificationDocument,
    User,
    UserRoleAssignment,
    Vehicle,
)
from app.db.models.enums import AccountStatus, BackgroundCheckStatus, UserRole, VerificationStatus
from app.schemas.drivers import (
    AdminDriverRead,
    DocumentReviewWrite,
    DriverAvailabilityWrite,
    DriverCapabilitiesWrite,
    DriverDecisionWrite,
    DriverDocumentRead,
    DriverProfileRead,
    DriverQualificationRead,
    DriverQualificationReview,
    VehicleDecisionWrite,
    VehicleRead,
)
from app.schemas.users import DriverOnboardingCreate, DriverOnboardingDecision, DriverOnboardingRead
from app.services.drivers import admin_decide_driver, document_path
from app.services.drivers import (
    set_driver_assistance_capabilities as save_driver_assistance_capabilities,
)
from app.services.matching import invalidate_vehicle_assignments

router = APIRouter(prefix="/admin", tags=["administration"])
admin_user = require_roles(UserRole.ADMIN)


@router.get("/qualifications", response_model=list[DriverQualificationRead])
def list_qualifications(_: User = Depends(admin_user), db: Session = Depends(get_db)):
    qualifications = db.scalars(
        select(DriverQualification).order_by(DriverQualification.updated_at.desc())
    ).all()
    return qualifications


@router.post("/qualifications/{qualification_id}/review", response_model=DriverQualificationRead)
def review_qualification(
    qualification_id: UUID,
    data: DriverQualificationReview,
    admin: User = Depends(admin_user),
    db: Session = Depends(get_db),
):
    qualification = db.scalar(
        select(DriverQualification).where(DriverQualification.id == qualification_id).with_for_update()
    )
    if qualification is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Qualification was not found.")
    history = list(qualification.review_history or [])
    history.append({
        "status": data.status.value,
        "reason": data.reason.strip() if data.reason else None,
        "reviewed_by_user_id": str(admin.id),
        "reviewed_at": datetime.now(UTC).isoformat(),
    })
    qualification.status = data.status
    qualification.review_reason = data.reason if data.status is VerificationStatus.REJECTED else None
    qualification.reviewed_by_user_id = admin.id
    qualification.verified_at = datetime.now(UTC) if data.status is VerificationStatus.VERIFIED else None
    qualification.review_history = history
    db.add(DriverAuditEvent(
        driver_profile_id=qualification.driver_profile_id,
        actor_user_id=admin.id,
        action=f"qualification_{data.status.value}",
        details=f"{qualification.qualification_type.value}: {data.reason or ''}",
    ))
    db.commit()
    db.refresh(qualification)
    return qualification


@router.put("/drivers/{driver_profile_id}/assistance-capabilities", response_model=list[str])
def set_driver_assistance_capabilities(
    driver_profile_id: UUID,
    data: DriverCapabilitiesWrite,
    admin: User = Depends(admin_user),
    db: Session = Depends(get_db),
):
    return [code.value for code in save_driver_assistance_capabilities(db, driver_profile_id, admin.id, data)]


@router.post("/drivers/onboarding", response_model=DriverOnboardingRead, status_code=status.HTTP_201_CREATED)
def start_driver_onboarding(
    data: DriverOnboardingCreate,
    admin: User = Depends(admin_user),
    db: Session = Depends(get_db),
) -> DriverOnboardingRead:
    candidate = db.scalar(select(User).where(User.id == data.user_id))
    if candidate is None or candidate.status is not AccountStatus.ACTIVE:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Eligible account was not found.")
    if candidate.driver_profile is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Driver onboarding already exists.")
    profile = DriverProfile(
        user=candidate,
        licence_number=data.licence_number.strip(),
        licence_issuing_country=data.licence_issuing_country,
        licence_expiry=data.licence_expiry,
        verification_status=VerificationStatus.PENDING,
        background_status=BackgroundCheckStatus.PENDING,
    )
    db.add(profile)
    try:
        db.flush()
        db.add(DriverAuditEvent(driver_profile_id=profile.id, actor_user_id=admin.id, action="application_created_by_admin"))
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Driver onboarding could not be created.") from exc
    return DriverOnboardingRead.model_validate(profile)


@router.post("/drivers/{driver_profile_id}/decision", response_model=DriverOnboardingRead)
def decide_driver_onboarding(
    driver_profile_id: UUID,
    data: DriverOnboardingDecision,
    admin: User = Depends(admin_user),
    db: Session = Depends(get_db),
) -> DriverOnboardingRead:
    profile = db.scalar(
        select(DriverProfile).where(DriverProfile.id == driver_profile_id).with_for_update()
    )
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Driver onboarding record was not found.")
    admin_decide_driver(db, profile, admin.id, data.verification_status, data.background_status, None)
    return DriverOnboardingRead.model_validate(profile)


@router.get("/drivers", response_model=list[AdminDriverRead])
def list_driver_applications(
    _: User = Depends(admin_user), db: Session = Depends(get_db),
) -> list[AdminDriverRead]:
    profiles = db.scalars(
        select(DriverProfile)
        .options(
            selectinload(DriverProfile.user),
            selectinload(DriverProfile.availability_schedules),
            selectinload(DriverProfile.verification_documents),
            selectinload(DriverProfile.vehicles).selectinload(Vehicle.capabilities),
            selectinload(DriverProfile.audit_events),
        )
        .order_by(DriverProfile.created_at.desc())
    ).all()
    return [
        AdminDriverRead(
            profile=DriverProfileRead.model_validate(profile),
            email=profile.user.email,
            phone_number=profile.user.phone_number,
            documents=[DriverDocumentRead.model_validate(item) for item in profile.verification_documents],
            vehicles=[VehicleRead.model_validate(item) for item in profile.vehicles],
            audit_history=profile.audit_events,
        )
        for profile in profiles
    ]


@router.post("/drivers/{driver_profile_id}/review", response_model=DriverProfileRead)
def review_driver_application(
    driver_profile_id: UUID,
    data: DriverDecisionWrite,
    admin: User = Depends(admin_user),
    db: Session = Depends(get_db),
) -> DriverProfileRead:
    profile = db.scalar(select(DriverProfile).where(DriverProfile.id == driver_profile_id).with_for_update())
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Driver application was not found.")
    if data.verification_status is VerificationStatus.VERIFIED and data.background_status is not BackgroundCheckStatus.CLEARED:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Driver approval requires a cleared background check.")
    admin_decide_driver(db, profile, admin.id, data.verification_status, data.background_status, data.reason)
    db.refresh(profile)
    return DriverProfileRead.model_validate(profile)


@router.post("/documents/{document_id}/review", response_model=DriverDocumentRead)
def review_driver_document(
    document_id: UUID, data: DocumentReviewWrite, admin: User = Depends(admin_user), db: Session = Depends(get_db),
) -> DriverDocumentRead:
    document = db.scalar(select(DriverVerificationDocument).where(DriverVerificationDocument.id == document_id).with_for_update())
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document was not found.")
    document.status = data.status
    document.review_reason = data.reason
    document.reviewed_at = datetime.now(UTC)
    document.reviewed_by_user_id = admin.id
    db.add(DriverAuditEvent(driver_profile_id=document.driver_profile_id, actor_user_id=admin.id,
                            action=f"document_{data.status.value}", details=f"{document.document_type.value}: {data.reason or ''}"))
    db.commit()
    db.refresh(document)
    return DriverDocumentRead.model_validate(document)


@router.get("/documents/{document_id}/content")
def admin_download_document(document_id: UUID, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    document = db.get(DriverVerificationDocument, document_id)
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document was not found.")
    path = document_path(document.storage_key)
    return FileResponse(path, media_type=document.content_type, filename=f"{document.id}{path.suffix}", content_disposition_type="attachment")


@router.post("/vehicles/{vehicle_id}/review", response_model=VehicleRead)
def review_vehicle(
    vehicle_id: UUID, data: VehicleDecisionWrite, admin: User = Depends(admin_user), db: Session = Depends(get_db),
) -> VehicleRead:
    vehicle = db.scalar(select(Vehicle).where(Vehicle.id == vehicle_id).options(selectinload(Vehicle.capabilities)).with_for_update())
    if vehicle is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Vehicle was not found.")
    if data.verification_status is VerificationStatus.VERIFIED:
        profile = db.get(DriverProfile, vehicle.driver_profile_id) if vehicle.driver_profile_id else None
        driver_role = db.scalar(select(UserRoleAssignment.user_id).where(
            UserRoleAssignment.user_id == profile.user_id,
            UserRoleAssignment.role == UserRole.DRIVER,
        )) if profile else None
        if profile is None or profile.verification_status is not VerificationStatus.VERIFIED or driver_role is None:
            raise HTTPException(status.HTTP_409_CONFLICT, "The driver must be approved before enabling a vehicle.")
    vehicle.verification_status = data.verification_status
    vehicle.review_feedback = data.reason
    vehicle.is_active = data.verification_status is VerificationStatus.VERIFIED
    if data.verification_status is not VerificationStatus.VERIFIED:
        invalidate_vehicle_assignments(db, vehicle.id, data.reason or "Vehicle approval was withdrawn")
    if vehicle.driver_profile_id is not None:
        db.add(DriverAuditEvent(driver_profile_id=vehicle.driver_profile_id, actor_user_id=admin.id,
                                action=f"vehicle_{data.verification_status.value}", details=f"{vehicle.id}: {data.reason or ''}"))
    db.commit()
    db.refresh(vehicle)
    return VehicleRead.model_validate(vehicle)


@router.patch("/drivers/{driver_profile_id}/availability", response_model=DriverProfileRead)
def set_driver_availability(
    driver_profile_id: UUID, data: DriverAvailabilityWrite, admin: User = Depends(admin_user), db: Session = Depends(get_db),
) -> DriverProfileRead:
    profile = db.scalar(select(DriverProfile).where(DriverProfile.id == driver_profile_id).with_for_update())
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Driver application was not found.")
    profile.is_available = data.is_available
    profile.unavailable_until = data.unavailable_until
    db.add(DriverAuditEvent(driver_profile_id=profile.id, actor_user_id=admin.id, action="availability_changed_by_admin"))
    db.commit()
    db.refresh(profile)
    return DriverProfileRead.model_validate(profile)
