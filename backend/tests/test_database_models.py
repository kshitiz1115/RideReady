from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from geoalchemy2.elements import WKTElement
from sqlalchemy.exc import IntegrityError

from app.db.models import (
    AccessibilityRequirement,
    Booking,
    CaregiverRelationship,
    DriverProfile,
    DriverVerificationDocument,
    EmergencyIncident,
    Invoice,
    PassengerProfile,
    PaymentTransaction,
    RecurringBooking,
    RideOccurrence,
    Subscription,
    SubscriptionPlan,
    TrustedContact,
    User,
    UserRoleAssignment,
    Vehicle,
    VehicleCapability,
)
from app.db.models.enums import (
    AccessibilityNeed,
    AccountStatus,
    AssistancePreference,
    BackgroundCheckStatus,
    BillingCycle,
    BookingStatus,
    CaregiverPermission,
    EmergencyStatus,
    InvoiceStatus,
    MobilityDevice,
    PaymentStatus,
    RecurrenceFrequency,
    RecurringBookingStatus,
    RelationshipStatus,
    RideOccurrenceStatus,
    SubscriptionStatus,
    TransactionType,
    VehicleCapabilityCode,
    VerificationDocumentType,
    VerificationStatus,
)
from app.db.models.enums import (
    UserRole as UserRoleCode,
)


def make_user(email: str, phone_number: str | None = None) -> User:
    return User(
        email=email,
        phone_number=phone_number,
        full_name="Test User",
        password_hash="$argon2id$test-only-hash-value-not-a-password",
        status=AccountStatus.ACTIVE,
    )


def make_point(latitude: float = 40.7484, longitude: float = -73.9857) -> WKTElement:
    return WKTElement(f"POINT({longitude} {latitude})", srid=4326)


def make_passenger(session, email: str = "passenger@example.test") -> PassengerProfile:
    user = make_user(email)
    user.role_assignments.append(UserRoleAssignment(role=UserRoleCode.PASSENGER))
    profile = PassengerProfile(
        user=user,
        assistance_preference=AssistancePreference.SOME_ASSISTANCE,
        assistance_instructions="Please allow extra boarding time.",
    )
    session.add(profile)
    session.flush()
    return profile


def test_user_creation_and_role_relationship(db_session) -> None:
    user = make_user("  Person@Example.test  ", "+14155550101")
    user.role_assignments.append(UserRoleAssignment(role=UserRoleCode.PASSENGER))
    db_session.add(user)
    db_session.flush()

    assert user.id is not None
    assert user.email == "person@example.test"
    assert user.password_hash.startswith("$argon2id$")
    assert user.role_assignments[0].role is UserRoleCode.PASSENGER
    assert user.created_at.tzinfo is not None


def test_email_is_unique_case_insensitively(db_session) -> None:
    db_session.add(make_user("duplicate@example.test"))
    db_session.flush()
    db_session.add(make_user("DUPLICATE@example.test"))

    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_phone_number_is_unique(db_session) -> None:
    db_session.add(make_user("first@example.test", "+14155550102"))
    db_session.flush()
    db_session.add(make_user("second@example.test", "+14155550102"))

    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_passenger_profile_and_accessibility_requirements(db_session) -> None:
    passenger = make_passenger(db_session)
    requirement = AccessibilityRequirement(
        passenger_profile=passenger,
        need=AccessibilityNeed.WHEELCHAIR,
        mobility_device=MobilityDevice.MANUAL_WHEELCHAIR,
        requires_wheelchair_access=True,
        requires_ramp=True,
    )
    db_session.add(requirement)
    db_session.flush()

    assert passenger.user.passenger_profile is passenger
    assert passenger.accessibility_requirements == [requirement]


def test_caregiver_relationship_and_permission(db_session) -> None:
    passenger = make_passenger(db_session)
    caregiver = make_user("caregiver@example.test", "+14155550103")
    caregiver.role_assignments.append(UserRoleAssignment(role=UserRoleCode.CAREGIVER))
    relationship = CaregiverRelationship(
        passenger_profile=passenger,
        caregiver=caregiver,
        permission_level=CaregiverPermission.MANAGE_BOOKINGS,
        status=RelationshipStatus.ACTIVE,
    )
    db_session.add(relationship)
    db_session.flush()

    assert passenger.caregiver_relationships[0] is relationship
    assert caregiver.caregiver_relationships[0] is relationship


def test_driver_documents_and_vehicle_capabilities(db_session) -> None:
    user = make_user("driver@example.test", "+14155550104")
    user.role_assignments.append(UserRoleAssignment(role=UserRoleCode.DRIVER))
    driver = DriverProfile(
        user=user,
        licence_number="TEST-LICENCE-1",
        licence_issuing_country="US",
        licence_expiry=date.today() + timedelta(days=365),
        verification_status=VerificationStatus.PENDING,
        background_status=BackgroundCheckStatus.PENDING,
    )
    document = DriverVerificationDocument(
        driver_profile=driver,
        document_type=VerificationDocumentType.DRIVING_LICENCE,
        status=VerificationStatus.PENDING,
        storage_key="private-test/driver/document-1",
    )
    capability = VehicleCapability(
        code=VehicleCapabilityCode.WHEELCHAIR_LIFT,
        name="Wheelchair lift",
    )
    vehicle = Vehicle(
        registration_number="TEST-100",
        registration_region="US-NY",
        make="Test Maker",
        model="Accessible",
        seating_capacity=5,
        wheelchair_accessible=True,
        wheelchair_spaces=1,
        capabilities=[capability],
    )
    db_session.add_all([driver, vehicle])
    db_session.flush()

    assert user.driver_profile is driver
    assert driver.verification_documents == [document]
    assert vehicle.capabilities == [capability]


def test_booking_assigns_passenger_driver_and_vehicle(db_session) -> None:
    passenger = make_passenger(db_session)
    driver_user = make_user("assigned-driver@example.test")
    driver = DriverProfile(
        user=driver_user,
        licence_number="TEST-LICENCE-2",
        licence_issuing_country="US",
        licence_expiry=date.today() + timedelta(days=365),
    )
    vehicle = Vehicle(
        registration_number="TEST-200",
        registration_region="US-NY",
        make="Test Maker",
        model="Accessible",
        seating_capacity=4,
        wheelchair_accessible=False,
    )
    booking = Booking(
        passenger_profile=passenger,
        driver_profile=driver,
        vehicle=vehicle,
        scheduled_at=datetime.now(UTC) + timedelta(days=1),
        pickup_label="North entrance",
        pickup_location=make_point(),
        dropoff_label="Central station",
        dropoff_location=make_point(40.7527, -73.9772),
        fare_amount=Decimal("18.50"),
        fare_currency="USD",
        status=BookingStatus.CONFIRMED,
    )
    db_session.add(booking)
    db_session.flush()

    assert passenger.bookings == [booking]
    assert driver.bookings == [booking]
    assert vehicle.bookings == [booking]
    assert booking.fare_amount == Decimal("18.50")


def test_recurring_booking_generates_occurrence(db_session) -> None:
    passenger = make_passenger(db_session)
    recurring = RecurringBooking(
        passenger_profile=passenger,
        frequency=RecurrenceFrequency.WEEKLY,
        interval_count=1,
        weekdays=[0, 2, 4],
        starts_on=date(2027, 1, 4),
        ends_on=date(2027, 2, 28),
        local_time=time(9, 30),
        timezone_name="America/New_York",
        status=RecurringBookingStatus.ACTIVE,
        pickup_label="Home",
        pickup_location=make_point(),
        dropoff_label="Clinic",
        dropoff_location=make_point(40.7500, -73.9800),
        fare_amount=Decimal("21.00"),
    )
    occurrence = RideOccurrence(
        recurring_booking=recurring,
        scheduled_at=datetime(2027, 1, 4, 14, 30, tzinfo=UTC),
        status=RideOccurrenceStatus.SCHEDULED,
    )
    db_session.add(occurrence)
    db_session.flush()

    assert recurring.occurrences == [occurrence]
    assert occurrence.recurring_booking is recurring


def test_trusted_contact_and_emergency_incident(db_session) -> None:
    passenger = make_passenger(db_session)
    contact = TrustedContact(
        passenger_profile=passenger,
        full_name="Trusted Contact",
        phone_number="+14155550105",
        relationship_label="Family",
        priority=1,
    )
    booking = Booking(
        passenger_profile=passenger,
        scheduled_at=datetime.now(UTC) + timedelta(days=1),
        pickup_label="Pickup",
        pickup_location=make_point(),
        dropoff_label="Dropoff",
        dropoff_location=make_point(40.75, -73.98),
    )
    incident = EmergencyIncident(
        passenger_profile=passenger,
        booking=booking,
        status=EmergencyStatus.OPEN,
        summary="Test incident",
        location=make_point(),
    )
    db_session.add_all([contact, incident])
    db_session.flush()

    assert passenger.trusted_contacts == [contact]
    assert passenger.emergency_incidents == [incident]
    assert booking.emergency_incidents == [incident]
    assert incident.occurred_at.tzinfo is not None


def test_subscription_invoice_payment_and_refund_relationships(db_session) -> None:
    user = make_user("subscriber@example.test")
    plan = SubscriptionPlan(
        name="Monthly test plan",
        price=Decimal("29.99"),
        currency="USD",
        billing_cycle=BillingCycle.MONTHLY,
    )
    start = datetime.now(UTC)
    subscription = Subscription(
        user=user,
        plan=plan,
        status=SubscriptionStatus.ACTIVE,
        current_period_start=start,
        current_period_end=start + timedelta(days=30),
    )
    invoice = Invoice(
        subscription=subscription,
        invoice_number="TEST-INVOICE-1",
        status=InvoiceStatus.OPEN,
        subtotal=Decimal("29.99"),
        tax_amount=Decimal("0.00"),
        total_amount=Decimal("29.99"),
        currency="USD",
    )
    charge = PaymentTransaction(
        invoice=invoice,
        transaction_type=TransactionType.CHARGE,
        status=PaymentStatus.SUCCEEDED,
        amount=Decimal("29.99"),
        currency="USD",
        provider="test-provider",
        provider_reference="test-charge-1",
    )
    refund = PaymentTransaction(
        invoice=invoice,
        original_transaction=charge,
        transaction_type=TransactionType.REFUND,
        status=PaymentStatus.SUCCEEDED,
        amount=Decimal("5.00"),
        currency="USD",
        provider="test-provider",
        provider_reference="test-refund-1",
    )
    db_session.add(refund)
    db_session.flush()

    assert user.subscriptions == [subscription]
    assert plan.subscriptions == [subscription]
    assert subscription.invoices == [invoice]
    assert invoice.payment_transactions == [charge, refund]
    assert charge.refund_transactions == [refund]


def test_invalid_passenger_foreign_key_is_rejected(db_session) -> None:
    booking = Booking(
        passenger_profile_id=uuid4(),
        scheduled_at=datetime.now(UTC) + timedelta(days=1),
        pickup_label="Pickup",
        pickup_location=make_point(),
        dropoff_label="Dropoff",
        dropoff_location=make_point(40.75, -73.98),
    )
    db_session.add(booking)

    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()
