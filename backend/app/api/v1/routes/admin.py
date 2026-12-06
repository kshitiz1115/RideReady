from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import require_roles
from app.db.dependencies import get_db
from app.db.models import DriverProfile, User, UserRoleAssignment
from app.db.models.enums import AccountStatus, BackgroundCheckStatus, UserRole, VerificationStatus
from app.schemas.users import DriverOnboardingCreate, DriverOnboardingDecision, DriverOnboardingRead

router = APIRouter(prefix="/admin", tags=["administration"])
admin_user = require_roles(UserRole.ADMIN)


@router.post("/drivers/onboarding", response_model=DriverOnboardingRead, status_code=status.HTTP_201_CREATED)
def start_driver_onboarding(
    data: DriverOnboardingCreate,
    _: User = Depends(admin_user),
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
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Driver onboarding could not be created.") from exc
    return DriverOnboardingRead.model_validate(profile)


@router.post("/drivers/{driver_profile_id}/decision", response_model=DriverOnboardingRead)
def decide_driver_onboarding(
    driver_profile_id: UUID,
    data: DriverOnboardingDecision,
    _: User = Depends(admin_user),
    db: Session = Depends(get_db),
) -> DriverOnboardingRead:
    profile = db.scalar(
        select(DriverProfile).where(DriverProfile.id == driver_profile_id).with_for_update()
    )
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Driver onboarding record was not found.")
    profile.verification_status = data.verification_status
    profile.background_status = data.background_status
    profile.verified_at = datetime.now(UTC) if data.verification_status is VerificationStatus.VERIFIED else None
    role_assignment = db.scalar(
        select(UserRoleAssignment).where(
            UserRoleAssignment.user_id == profile.user_id,
            UserRoleAssignment.role == UserRole.DRIVER,
        )
    )
    if data.verification_status is VerificationStatus.VERIFIED:
        if role_assignment is None:
            db.add(UserRoleAssignment(user_id=profile.user_id, role=UserRole.DRIVER))
    elif role_assignment is not None:
        db.delete(role_assignment)
    db.commit()
    return DriverOnboardingRead.model_validate(profile)
