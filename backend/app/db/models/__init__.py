"""ORM model registry, imported by Alembic to populate Base.metadata."""

from app.db.models.accessibility import (
    AccessibilityRequirement,
    CaregiverRelationship,
    PassengerProfile,
)
from app.db.models.assignment import AssignmentStatusEvent, RideAssignment
from app.db.models.auth import RefreshTokenSession
from app.db.models.billing import (
    BillingAuditEvent,
    Invoice,
    PaymentTransaction,
    Subscription,
    SubscriptionMember,
    SubscriptionPlan,
    SubscriptionUsage,
)
from app.db.models.booking import Booking, RecurringBooking, RideOccurrence
from app.db.models.driver import (
    DriverAuditEvent,
    DriverAvailabilitySchedule,
    DriverCapability,
    DriverProfile,
    DriverQualification,
    DriverVerificationDocument,
)
from app.db.models.notification import Notification, NotificationOutbox, NotificationPreference
from app.db.models.safety import EmergencyIncident, EmergencyIncidentStatusEvent, TrustedContact
from app.db.models.user import User, UserRoleAssignment
from app.db.models.vehicle import Vehicle, VehicleCapability, vehicle_capability_links

__all__ = [
    "AccessibilityRequirement",
    "AssignmentStatusEvent",
    "BillingAuditEvent",
    "Booking",
    "CaregiverRelationship",
    "DriverAuditEvent",
    "DriverAvailabilitySchedule",
    "DriverCapability",
    "DriverProfile",
    "DriverQualification",
    "DriverVerificationDocument",
    "EmergencyIncident",
    "EmergencyIncidentStatusEvent",
    "Invoice",
    "Notification",
    "NotificationOutbox",
    "NotificationPreference",
    "PassengerProfile",
    "PaymentTransaction",
    "RecurringBooking",
    "RefreshTokenSession",
    "RideAssignment",
    "RideOccurrence",
    "Subscription",
    "SubscriptionMember",
    "SubscriptionPlan",
    "SubscriptionUsage",
    "TrustedContact",
    "User",
    "UserRoleAssignment",
    "Vehicle",
    "VehicleCapability",
    "vehicle_capability_links",
]
