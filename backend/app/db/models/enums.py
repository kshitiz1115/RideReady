from enum import StrEnum

from sqlalchemy import Enum


class UserRole(StrEnum):
    PASSENGER = "passenger"
    CAREGIVER = "caregiver"
    DRIVER = "driver"
    ADMIN = "admin"


class AccountStatus(StrEnum):
    PENDING_VERIFICATION = "pending_verification"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    CLOSED = "closed"


class AssistancePreference(StrEnum):
    INDEPENDENT = "independent"
    SOME_ASSISTANCE = "some_assistance"
    FULL_ASSISTANCE = "full_assistance"


class InterfaceMode(StrEnum):
    STANDARD = "standard"
    SENIOR = "senior"
    CHILD = "child"


class AccessibilityNeed(StrEnum):
    WHEELCHAIR = "wheelchair"
    POWERED_WHEELCHAIR = "powered_wheelchair"
    WALKER = "walker"
    CANE_OR_CRUTCHES = "cane_or_crutches"
    TRANSFER_ASSISTANCE = "transfer_assistance"
    VISUAL_ASSISTANCE = "visual_assistance"
    HEARING_ASSISTANCE = "hearing_assistance"
    SERVICE_ANIMAL = "service_animal"
    EXTRA_TIME = "extra_time"
    OTHER = "other"


class MobilityDevice(StrEnum):
    MANUAL_WHEELCHAIR = "manual_wheelchair"
    POWERED_WHEELCHAIR = "powered_wheelchair"
    SCOOTER = "scooter"
    WALKER = "walker"
    CANE = "cane"
    CRUTCHES = "crutches"
    OTHER = "other"


class CaregiverPermission(StrEnum):
    VIEW_ONLY = "view_only"
    MANAGE_BOOKINGS = "manage_bookings"
    MANAGE_PROFILE = "manage_profile"
    FULL = "full"


class RelationshipStatus(StrEnum):
    PENDING = "pending"
    ACTIVE = "active"
    REVOKED = "revoked"


class VerificationStatus(StrEnum):
    NOT_SUBMITTED = "not_submitted"
    PENDING = "pending"
    VERIFIED = "verified"
    REJECTED = "rejected"
    EXPIRED = "expired"
    UNDER_REVIEW = "under_review"
    SUSPENDED = "suspended"


class BackgroundCheckStatus(StrEnum):
    NOT_STARTED = "not_started"
    PENDING = "pending"
    CLEARED = "cleared"
    REVIEW_REQUIRED = "review_required"
    FAILED = "failed"
    EXPIRED = "expired"


class VerificationDocumentType(StrEnum):
    DRIVING_LICENCE = "driving_licence"
    IDENTITY = "identity"
    BACKGROUND_CHECK = "background_check"
    OTHER = "other"
    VEHICLE_REGISTRATION = "vehicle_registration"
    VEHICLE_INSURANCE = "vehicle_insurance"
    POLLUTION_CERTIFICATE = "pollution_certificate"


class VehicleCapabilityCode(StrEnum):
    WHEELCHAIR_RAMP = "wheelchair_ramp"
    WHEELCHAIR_LIFT = "wheelchair_lift"
    WHEELCHAIR_SECUREMENT = "wheelchair_securement"
    TRANSFER_ASSISTANCE = "transfer_assistance"
    SERVICE_ANIMAL = "service_animal"
    VISUAL_ASSISTANCE = "visual_assistance"
    HEARING_ASSISTANCE = "hearing_assistance"
    OXYGEN_STORAGE = "oxygen_storage"
    OTHER = "other"
    STEP_FREE_ENTRY = "step_free_entry"
    ASSISTED_ENTRY = "assisted_entry"
    EXTRA_LUGGAGE_SPACE = "extra_luggage_space"


class QualificationType(StrEnum):
    WHEELCHAIR_ASSISTANCE = "wheelchair_assistance"
    TRANSFER_ASSISTANCE = "transfer_assistance"
    VISUAL_ASSISTANCE = "visual_assistance"
    HEARING_ASSISTANCE = "hearing_assistance"
    ASSISTED_ENTRY = "assisted_entry"
    SERVICE_ANIMAL = "service_animal"
    SENIOR_FRIENDLY_ASSISTANCE = "senior_friendly_assistance"


class BookingStatus(StrEnum):
    REQUESTED = "requested"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    COMPLETED = "completed"
    NO_SHOW = "no_show"


class RecurrenceFrequency(StrEnum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    CUSTOM = "custom"


class RecurringBookingStatus(StrEnum):
    ACTIVE = "active"
    PAUSED = "paused"
    CANCELLED = "cancelled"
    COMPLETED = "completed"


class RideOccurrenceStatus(StrEnum):
    SCHEDULED = "scheduled"
    DRIVER_EN_ROUTE = "driver_en_route"
    PICKED_UP = "picked_up"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    NO_SHOW = "no_show"


class AssignmentStatus(StrEnum):
    OFFERED = "offered"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    EXPIRED = "expired"
    CANCELLED = "cancelled"
    COMPLETED = "completed"
    REASSIGNMENT_REQUIRED = "reassignment_required"


class EmergencyStatus(StrEnum):
    ACTIVE = "active"
    # Compatibility alias for the original schema's OPEN state.
    OPEN = "active"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"
    FALSE_ALARM = "false_alarm"


class SubscriptionStatus(StrEnum):
    PENDING = "pending"
    TRIALING = "trialing"
    ACTIVE = "active"
    PAST_DUE = "past_due"
    GRACE_PERIOD = "grace_period"
    PAUSED = "paused"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class BillingCycle(StrEnum):
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    YEARLY = "yearly"


class InvoiceStatus(StrEnum):
    DRAFT = "draft"
    OPEN = "open"
    PAID = "paid"
    PAST_DUE = "past_due"
    VOID = "void"
    UNCOLLECTIBLE = "uncollectible"
    FAILED = "failed"
    REFUNDED = "refunded"


class PaymentStatus(StrEnum):
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    PARTIALLY_REFUNDED = "partially_refunded"
    REFUNDED = "refunded"


class TransactionType(StrEnum):
    CHARGE = "charge"
    REFUND = "refund"


def enum_type(enum_class: type[StrEnum], name: str) -> Enum:
    return Enum(
        enum_class,
        name=name,
        native_enum=True,
        values_callable=lambda members: [member.value for member in members],
        validate_strings=True,
    )
