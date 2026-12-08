from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import active_user, authorize_passenger_profile
from app.api.v1.routes.auth import user_response
from app.db.dependencies import get_db
from app.db.models import (
    AccessibilityRequirement,
    CaregiverRelationship,
    PassengerProfile,
    User,
    UserRoleAssignment,
)
from app.db.models.enums import AccountStatus, InterfaceMode, RelationshipStatus, UserRole
from app.schemas.auth import normalize_phone
from app.schemas.users import (
    CaregiverDecision,
    CaregiverRequestCreate,
    PassengerProfilePatch,
    PassengerProfileRead,
    UserProfilePatch,
    UserRead,
)
from app.services.auth import load_user

router = APIRouter(tags=["users"])


def passenger_for_user(db: Session, user: User) -> PassengerProfile:
    profile = db.scalar(
        select(PassengerProfile)
        .where(PassengerProfile.user_id == user.id)
        .options(selectinload(PassengerProfile.accessibility_requirements))
    )
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Passenger profile was not found.")
    return profile


def apply_passenger_changes(profile: PassengerProfile, changes: dict, db: Session) -> None:
    requirements = changes.pop("accessibility_requirements", None)
    for field, value in changes.items():
        setattr(profile, field, value)
    if requirements is not None:
        profile.accessibility_requirements = [
            AccessibilityRequirement(**item) for item in requirements
        ]
    db.commit()


@router.get("/users/me", response_model=UserRead)
def get_my_profile(user: User = Depends(active_user)) -> UserRead:
    return user_response(user)


@router.patch("/users/me", response_model=UserRead)
def update_my_profile(data: UserProfilePatch, user: User = Depends(active_user), db: Session = Depends(get_db)) -> UserRead:
    changes = data.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "At least one profile field is required.")
    if "email" in changes and changes["email"] is not None:
        changes["email"] = str(changes["email"]).strip().lower()
    if "phone_number" in changes and changes["phone_number"] is not None:
        try:
            changes["phone_number"] = normalize_phone(changes["phone_number"])
        except ValueError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    for field, value in changes.items():
        setattr(user, field, value)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with that email or phone already exists.") from exc
    return user_response(load_user(db, user.id))


@router.get("/users/me/passenger-profile", response_model=PassengerProfileRead)
def get_my_passenger_profile(user: User = Depends(active_user), db: Session = Depends(get_db)) -> PassengerProfileRead:
    return PassengerProfileRead.model_validate(passenger_for_user(db, user))


@router.patch("/users/me/passenger-profile", response_model=PassengerProfileRead)
def update_my_passenger_profile(
    data: PassengerProfilePatch, user: User = Depends(active_user), db: Session = Depends(get_db)
) -> PassengerProfileRead:
    profile = passenger_for_user(db, user)
    if profile.interface_mode is not None and profile.interface_mode.value == "child":
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Child profiles must be managed by an authorized guardian.",
        )
    changes = data.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "At least one profile field is required.")
    apply_passenger_changes(profile, changes, db)
    db.refresh(profile)
    return PassengerProfileRead.model_validate(profile)


@router.get("/users/me/caregiver-children")
def list_caregiver_children(
    user: User = Depends(active_user), db: Session = Depends(get_db)
) -> list[dict]:
    relationships = db.scalars(
        select(CaregiverRelationship)
        .join(CaregiverRelationship.passenger_profile)
        .where(
            CaregiverRelationship.caregiver_user_id == user.id,
            CaregiverRelationship.status == RelationshipStatus.ACTIVE,
            PassengerProfile.interface_mode == InterfaceMode.CHILD,
        )
        .options(
            selectinload(CaregiverRelationship.passenger_profile).selectinload(PassengerProfile.user)
        )
    ).all()
    return [
        {
            "relationship_id": relationship.id,
            "permission_level": relationship.permission_level,
            "child_user_id": relationship.passenger_profile.user_id,
            "child_name": relationship.passenger_profile.user.full_name,
            "interface_mode": relationship.passenger_profile.interface_mode,
        }
        for relationship in relationships
    ]


@router.get("/users/{user_id}/passenger-profile", response_model=PassengerProfileRead)
def get_authorized_passenger_profile(
    user_id: UUID, user: User = Depends(active_user), db: Session = Depends(get_db)
) -> PassengerProfileRead:
    profile = db.scalar(
        select(PassengerProfile)
        .where(PassengerProfile.user_id == user_id)
        .options(selectinload(PassengerProfile.accessibility_requirements))
    )
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Passenger profile was not found.")
    authorize_passenger_profile(profile, user, db)
    return PassengerProfileRead.model_validate(profile)


@router.patch("/users/{user_id}/passenger-profile", response_model=PassengerProfileRead)
def update_authorized_passenger_profile(
    user_id: UUID,
    data: PassengerProfilePatch,
    user: User = Depends(active_user),
    db: Session = Depends(get_db),
) -> PassengerProfileRead:
    profile = db.scalar(
        select(PassengerProfile)
        .where(PassengerProfile.user_id == user_id)
        .options(selectinload(PassengerProfile.accessibility_requirements))
    )
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Passenger profile was not found.")
    authorize_passenger_profile(profile, user, db, write=True)
    changes = data.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "At least one profile field is required.")
    apply_passenger_changes(profile, changes, db)
    db.refresh(profile)
    return PassengerProfileRead.model_validate(profile)


@router.post("/caregiver-relationships", status_code=status.HTTP_201_CREATED)
def request_caregiver_relationship(
    data: CaregiverRequestCreate, user: User = Depends(active_user), db: Session = Depends(get_db)
) -> dict:
    passenger = passenger_for_user(db, user)
    caregiver = db.scalar(select(User).where(User.email == str(data.caregiver_email).lower()))
    if caregiver is None or caregiver.id == user.id or caregiver.status is not AccountStatus.ACTIVE:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Eligible caregiver account was not found.")
    relationship = CaregiverRelationship(
        passenger_profile_id=passenger.id,
        caregiver_user_id=caregiver.id,
        permission_level=data.permission_level,
        status=RelationshipStatus.PENDING,
    )
    db.add(relationship)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "A relationship request already exists.") from exc
    return {
        "id": relationship.id,
        "status": relationship.status,
        "permission_level": relationship.permission_level,
    }


@router.post("/caregiver-relationships/{relationship_id}/decision")
def decide_caregiver_relationship(
    relationship_id: UUID,
    data: CaregiverDecision,
    user: User = Depends(active_user),
    db: Session = Depends(get_db),
) -> dict:
    relationship = db.scalar(
        select(CaregiverRelationship)
        .where(CaregiverRelationship.id == relationship_id)
        .with_for_update()
    )
    if relationship is None or relationship.caregiver_user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Caregiver request was not found.")
    if relationship.status is not RelationshipStatus.PENDING:
        raise HTTPException(status.HTTP_409_CONFLICT, "This caregiver request has already been decided.")
    relationship.status = RelationshipStatus.ACTIVE if data.approve else RelationshipStatus.REVOKED
    if data.approve and not any(role.role is UserRole.CAREGIVER for role in user.role_assignments):
        user.role_assignments.append(UserRoleAssignment(role=UserRole.CAREGIVER))
    db.commit()
    return {"id": relationship.id, "status": relationship.status}
