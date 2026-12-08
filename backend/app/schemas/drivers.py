from datetime import date, datetime, time
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.db.models.enums import (
    BackgroundCheckStatus,
    QualificationType,
    VehicleCapabilityCode,
    VerificationDocumentType,
    VerificationStatus,
)


class DriverApplicationWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    legal_name: str = Field(min_length=2, max_length=160)
    address: str = Field(min_length=5, max_length=500)
    date_of_birth: date
    licence_number: str = Field(min_length=3, max_length=80)
    licence_issuing_country: str = Field(min_length=2, max_length=2)
    licence_expiry: date
    years_experience: int = Field(ge=0, le=70)
    emergency_contact_name: str = Field(min_length=2, max_length=160)
    emergency_contact_phone: str = Field(min_length=8, max_length=16)

    @field_validator("licence_issuing_country")
    @classmethod
    def normalize_country(cls, value: str) -> str:
        return value.upper()

    @field_validator("licence_number", "legal_name", "address", "emergency_contact_name")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("emergency_contact_phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        import phonenumbers

        try:
            parsed = phonenumbers.parse(value, None)
        except phonenumbers.NumberParseException as exc:
            raise ValueError("Enter a valid international phone number.") from exc
        if not phonenumbers.is_valid_number(parsed):
            raise ValueError("Enter a valid international phone number.")
        return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)

    @model_validator(mode="after")
    def validate_dates(self):
        today = date.today()
        if self.date_of_birth > today.replace(year=today.year - 18):
            raise ValueError("Drivers must be at least 18 years old.")
        if self.licence_expiry <= today:
            raise ValueError("The driving licence must not be expired.")
        return self


class DriverCapabilitiesWrite(BaseModel):
    capabilities: list[VehicleCapabilityCode] = Field(max_length=16)

    @field_validator("capabilities")
    @classmethod
    def assistance_only(cls, values: list[VehicleCapabilityCode]) -> list[VehicleCapabilityCode]:
        allowed = {
            VehicleCapabilityCode.TRANSFER_ASSISTANCE,
            VehicleCapabilityCode.SERVICE_ANIMAL,
            VehicleCapabilityCode.VISUAL_ASSISTANCE,
            VehicleCapabilityCode.HEARING_ASSISTANCE,
            VehicleCapabilityCode.ASSISTED_ENTRY,
            VehicleCapabilityCode.OTHER,
        }
        if len(values) != len(set(values)) or not set(values).issubset(allowed):
            raise ValueError("Choose unique driver assistance capabilities.")
        return values


class DriverAvailabilityWrite(BaseModel):
    is_available: bool
    unavailable_until: datetime | None = None

    @field_validator("unavailable_until")
    @classmethod
    def future_timezone_aware(cls, value: datetime | None):
        if value is not None and (value.tzinfo is None or value <= datetime.now(value.tzinfo)):
            raise ValueError("Temporary unavailability must end at a future timezone-aware time.")
        return value


class AvailabilityScheduleWrite(BaseModel):
    weekday: int = Field(ge=0, le=6)
    start_time: time
    end_time: time

    @model_validator(mode="after")
    def validate_time_range(self):
        if self.start_time >= self.end_time:
            raise ValueError("Availability end time must be after start time.")
        return self


class AvailabilityScheduleRead(AvailabilityScheduleWrite):
    model_config = ConfigDict(from_attributes=True)
    id: UUID


class DriverProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    user_id: UUID
    legal_name: str | None
    address: str | None
    date_of_birth: date | None
    licence_number: str
    licence_issuing_country: str
    licence_expiry: date
    years_experience: int | None
    emergency_contact_name: str | None
    emergency_contact_phone: str | None
    verification_status: VerificationStatus
    background_status: BackgroundCheckStatus
    review_feedback: str | None
    is_available: bool
    unavailable_until: datetime | None
    availability_schedules: list[AvailabilityScheduleRead] = []


class DriverQualificationWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    qualification_type: QualificationType
    description: str = Field(min_length=3, max_length=500)
    expires_at: date | None = None
    supporting_document_id: UUID | None = None

    @model_validator(mode="after")
    def validate_expiry(self):
        if self.expires_at is not None and self.expires_at <= date.today():
            raise ValueError("Qualification expiry must be in the future.")
        return self


class DriverQualificationRead(DriverQualificationWrite):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    status: VerificationStatus
    verified_at: datetime | None
    review_reason: str | None
    reviewed_by_user_id: UUID | None
    review_history: list[dict] = Field(default_factory=list)


class DriverQualificationReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: VerificationStatus
    reason: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def validate_review(self):
        if self.status not in {VerificationStatus.VERIFIED, VerificationStatus.REJECTED}:
            raise ValueError("Qualification decisions must be verified or rejected.")
        if self.status is VerificationStatus.REJECTED and not (self.reason or "").strip():
            raise ValueError("Provide a reason when rejecting a qualification.")
        return self


class DriverDocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    driver_profile_id: UUID
    vehicle_id: UUID | None
    document_type: VerificationDocumentType
    status: VerificationStatus
    content_type: str
    file_size: int
    uploaded_at: datetime
    reviewed_at: datetime | None
    review_reason: str | None


class DocumentReviewWrite(BaseModel):
    status: VerificationStatus
    reason: str | None = Field(default=None, max_length=1000)

    @field_validator("status")
    @classmethod
    def review_outcome(cls, value: VerificationStatus):
        if value not in {VerificationStatus.VERIFIED, VerificationStatus.REJECTED}:
            raise ValueError("Document decisions must be verified or rejected.")
        return value

    @model_validator(mode="after")
    def rejection_requires_reason(self):
        if self.status is VerificationStatus.REJECTED and not (self.reason or "").strip():
            raise ValueError("Provide a reason when rejecting a document.")
        return self


class VehicleWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    registration_number: str = Field(min_length=2, max_length=32)
    registration_region: str = Field(min_length=2, max_length=8)
    make: str = Field(min_length=1, max_length=80)
    model: str = Field(min_length=1, max_length=80)
    model_year: int | None = Field(default=None, ge=1950, le=date.today().year + 1)
    colour: str | None = Field(default=None, max_length=40)
    category: str | None = Field(default=None, max_length=40)
    seating_capacity: int = Field(ge=1, le=50)
    wheelchair_accessible: bool = False
    wheelchair_spaces: int = Field(default=0, ge=0, le=20)
    insurance_expiry: date | None = None
    registration_details: str | None = Field(default=None, max_length=300)
    capabilities: list[VehicleCapabilityCode] = []

    @field_validator("registration_number", "registration_region")
    @classmethod
    def normalize_registration(cls, value: str) -> str:
        return "".join(value.upper().split())

    @model_validator(mode="after")
    def validate_accessibility(self):
        if self.wheelchair_spaces > self.seating_capacity:
            raise ValueError("Wheelchair spaces cannot exceed seating capacity.")
        if self.wheelchair_spaces and not self.wheelchair_accessible:
            raise ValueError("A vehicle with wheelchair spaces must be wheelchair accessible.")
        if len(set(self.capabilities)) != len(self.capabilities):
            raise ValueError("Vehicle capabilities must be unique.")
        if self.insurance_expiry is not None and self.insurance_expiry <= date.today():
            raise ValueError("Vehicle insurance must not be expired.")
        return self


class VehicleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    driver_profile_id: UUID | None
    registration_number: str
    registration_region: str
    make: str
    model: str
    model_year: int | None
    colour: str | None
    category: str | None
    seating_capacity: int
    wheelchair_accessible: bool
    wheelchair_spaces: int
    insurance_expiry: date | None
    registration_details: str | None
    verification_status: VerificationStatus
    review_feedback: str | None
    capabilities: list[VehicleCapabilityCode]

    @field_validator("capabilities", mode="before")
    @classmethod
    def capability_codes(cls, value):
        return [item.code if hasattr(item, "code") else item for item in value]


class DriverDecisionWrite(BaseModel):
    verification_status: VerificationStatus
    background_status: BackgroundCheckStatus = BackgroundCheckStatus.PENDING
    reason: str | None = Field(default=None, max_length=1000)

    @field_validator("verification_status")
    @classmethod
    def allowed_status(cls, value: VerificationStatus):
        if value not in {VerificationStatus.UNDER_REVIEW, VerificationStatus.VERIFIED, VerificationStatus.REJECTED, VerificationStatus.SUSPENDED}:
            raise ValueError("Choose under_review, verified, rejected or suspended.")
        return value

    @model_validator(mode="after")
    def adverse_decisions_require_reason(self):
        if self.verification_status in {VerificationStatus.REJECTED, VerificationStatus.SUSPENDED} and not (self.reason or "").strip():
            raise ValueError("Provide a reason when rejecting or suspending a driver.")
        return self


class VehicleDecisionWrite(BaseModel):
    verification_status: VerificationStatus
    reason: str | None = Field(default=None, max_length=1000)

    @field_validator("verification_status")
    @classmethod
    def allowed_status(cls, value: VerificationStatus):
        if value not in {VerificationStatus.VERIFIED, VerificationStatus.REJECTED, VerificationStatus.SUSPENDED}:
            raise ValueError("Choose verified, rejected or suspended.")
        return value

    @model_validator(mode="after")
    def adverse_decisions_require_reason(self):
        if self.verification_status in {VerificationStatus.REJECTED, VerificationStatus.SUSPENDED} and not (self.reason or "").strip():
            raise ValueError("Provide a reason when rejecting or suspending a vehicle.")
        return self


class DriverAuditRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    driver_profile_id: UUID
    actor_user_id: UUID | None
    action: str
    details: str | None
    created_at: datetime


class AdminDriverRead(BaseModel):
    profile: DriverProfileRead
    email: str
    phone_number: str | None
    documents: list[DriverDocumentRead]
    vehicles: list[VehicleRead]
    audit_history: list[DriverAuditRead]
