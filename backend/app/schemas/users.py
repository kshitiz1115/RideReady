from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.db.models.enums import (
    AccessibilityNeed,
    AccountStatus,
    AssistancePreference,
    BackgroundCheckStatus,
    CaregiverPermission,
    InterfaceMode,
    MobilityDevice,
    QualificationType,
    UserRole,
    VerificationStatus,
)


class AccessibilityRequirementRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    need: AccessibilityNeed
    mobility_device: MobilityDevice | None
    requires_wheelchair_access: bool
    requires_ramp: bool
    requires_lift: bool
    requires_transfer_assistance: bool
    notes: str | None
    required_qualifications: list[str]


class PassengerProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    assistance_preference: AssistancePreference
    assistance_instructions: str | None
    interface_mode: InterfaceMode
    accessibility_requirements: list[AccessibilityRequirementRead]


class AccessibilityRequirementWrite(BaseModel):
    need: AccessibilityNeed
    mobility_device: MobilityDevice | None = None
    requires_wheelchair_access: bool = False
    requires_ramp: bool = False
    requires_lift: bool = False
    requires_transfer_assistance: bool = False
    notes: str | None = Field(default=None, max_length=500)
    required_qualifications: list[str] = Field(default_factory=list, max_length=16)

    @field_validator("required_qualifications")
    @classmethod
    def validate_required_qualifications(cls, values: list[str]):
        allowed = {item.value for item in QualificationType}
        if len(values) != len(set(values)) or not set(values).issubset(allowed):
            raise ValueError("Choose unique supported qualification types.")
        return values

    @model_validator(mode="after")
    def validate_wheelchair_requirement(self):
        if self.requires_wheelchair_access and self.mobility_device is None:
            raise ValueError("A mobility device is required when wheelchair access is selected.")
        return self


class UserRead(BaseModel):
    id: UUID
    full_name: str
    email: EmailStr
    phone_number: str | None
    status: AccountStatus
    roles: list[UserRole]
    passenger_profile: PassengerProfileRead | None = None


class UserProfilePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str | None = Field(default=None, min_length=1, max_length=160)
    email: EmailStr | None = None
    phone_number: str | None = Field(default=None, min_length=8, max_length=16)


class PassengerProfilePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    assistance_preference: AssistancePreference | None = None
    assistance_instructions: str | None = Field(default=None, max_length=2000)
    interface_mode: InterfaceMode | None = None
    accessibility_requirements: list[AccessibilityRequirementWrite] | None = None

    @field_validator("accessibility_requirements")
    @classmethod
    def unique_accessibility_needs(cls, value: list[AccessibilityRequirementWrite] | None):
        if value is not None and len({item.need for item in value}) != len(value):
            raise ValueError("Each accessibility need may only be listed once.")
        return value


class CaregiverRequestCreate(BaseModel):
    caregiver_email: EmailStr
    permission_level: CaregiverPermission = CaregiverPermission.VIEW_ONLY

    @field_validator("caregiver_email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class CaregiverDecision(BaseModel):
    approve: bool


class DriverOnboardingCreate(BaseModel):
    user_id: UUID
    licence_number: str = Field(min_length=1, max_length=80)
    licence_issuing_country: str = Field(min_length=2, max_length=2)
    licence_expiry: date

    @field_validator("licence_issuing_country")
    @classmethod
    def normalize_country(cls, value: str) -> str:
        return value.upper()

    @field_validator("licence_expiry")
    @classmethod
    def require_unexpired_licence(cls, value: date) -> date:
        if value <= date.today():
            raise ValueError("The driving licence must not be expired.")
        return value


class DriverOnboardingDecision(BaseModel):
    verification_status: VerificationStatus
    background_status: BackgroundCheckStatus

    @field_validator("verification_status")
    @classmethod
    def final_decision_only(cls, value: VerificationStatus) -> VerificationStatus:
        if value not in {VerificationStatus.VERIFIED, VerificationStatus.REJECTED}:
            raise ValueError("Choose verified or rejected for the onboarding decision.")
        return value

    @model_validator(mode="after")
    def require_background_clearance_for_approval(self):
        if self.verification_status is VerificationStatus.VERIFIED and self.background_status is not BackgroundCheckStatus.CLEARED:
            raise ValueError("Driver approval requires a cleared background check.")
        return self


class DriverOnboardingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    user_id: UUID
    verification_status: VerificationStatus
    background_status: BackgroundCheckStatus
