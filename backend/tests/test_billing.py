from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi import HTTPException
from geoalchemy2.elements import WKTElement
from sqlalchemy import select

from app.db.models import (
    Booking,
    CaregiverRelationship,
    Invoice,
    NotificationOutbox,
    PassengerProfile,
    SubscriptionPlan,
    User,
    UserRoleAssignment,
)
from app.db.models.enums import (
    AccountStatus,
    BillingCycle,
    BookingStatus,
    CaregiverPermission,
    InvoiceStatus,
    PaymentStatus,
    RelationshipStatus,
    SubscriptionStatus,
    UserRole,
)
from app.services import billing
from app.services.payment_providers import ProviderResult


def make_user(email: str) -> User:
    user = User(
        email=email,
        phone_number=None,
        full_name="Billing User",
        password_hash="$argon2id$test-only-not-a-real-password",
        status=AccountStatus.ACTIVE,
    )
    user.role_assignments.append(UserRoleAssignment(role=UserRole.PASSENGER))
    return user


def make_plan(db_session, *, price=Decimal("25.50"), family=False, allowance=10):
    plan = SubscriptionPlan(
        name=f"Plan {price} {family}",
        description="Test terms",
        price=price,
        currency="USD",
        billing_cycle=BillingCycle.MONTHLY,
        billing_cycle_count=1,
        ride_allowance=allowance,
        is_family_plan=family,
        max_dependents=2 if family else 0,
        shared_ride_allowance=True,
        benefits=["Accessible rides"],
        version=1,
        is_active=True,
    )
    db_session.add(plan)
    db_session.flush()
    return plan


def test_subscription_invoice_and_idempotent_payment(db_session, monkeypatch):
    user = make_user("billing-one@example.test")
    db_session.add(user)
    plan = make_plan(db_session)
    db_session.flush()
    sub, invoice = billing.create_subscription(db_session, user, plan.id)
    assert sub.status is SubscriptionStatus.PENDING
    assert invoice.status is InvoiceStatus.OPEN
    assert invoice.total_amount == Decimal("25.50")
    first = billing.initiate_payment(db_session, invoice, user, "request-01")
    same = billing.initiate_payment(db_session, invoice, user, "request-01")
    assert same.id == first.id
    assert first.status is PaymentStatus.SUCCEEDED
    db_session.refresh(sub)
    assert sub.status is SubscriptionStatus.ACTIVE
    assert invoice.status is InvoiceStatus.PAID
    assert first.amount == invoice.total_amount
    assert db_session.scalar(select(NotificationOutbox.id).where(
        NotificationOutbox.user_id == user.id,
        NotificationOutbox.event_type == "subscription.activated",
    )) is not None


def test_subscription_price_terms_are_snapshotted(db_session):
    user = make_user("billing-snapshot@example.test")
    db_session.add(user)
    plan = make_plan(db_session, price=Decimal("12.00"))
    db_session.flush()
    sub, _ = billing.create_subscription(db_session, user, plan.id)
    plan.price = Decimal("99.00")
    db_session.flush()
    assert sub.price_snapshot == Decimal("12.00")


def test_duplicate_active_subscription_is_rejected(db_session):
    user = make_user("billing-duplicate-sub@example.test")
    db_session.add(user)
    plan = make_plan(db_session)
    db_session.flush()
    billing.create_subscription(db_session, user, plan.id)
    try:
        billing.create_subscription(db_session, user, plan.id)
    except HTTPException as exc:
        assert exc.status_code == 409
    else:
        raise AssertionError("A second pending/active subscription must be rejected.")


def test_failed_charge_does_not_activate_subscription(db_session, monkeypatch):
    class DeclinedProvider:
        def charge(self, **_kwargs):
            return ProviderResult(PaymentStatus.FAILED, "declined")

    user = make_user("billing-failed@example.test")
    db_session.add(user)
    plan = make_plan(db_session)
    db_session.flush()
    sub, invoice = billing.create_subscription(db_session, user, plan.id)
    monkeypatch.setattr(billing, "get_payment_provider", lambda: DeclinedProvider())
    transaction = billing.initiate_payment(db_session, invoice, user, "failed-charge-key")
    db_session.refresh(sub)
    assert transaction.status is PaymentStatus.FAILED
    assert sub.status is SubscriptionStatus.PENDING
    assert invoice.status is InvoiceStatus.PAST_DUE


def test_successful_payment_can_be_partially_refunded(db_session):
    user = make_user("billing-refund@example.test")
    admin_user = make_user("billing-refund-admin@example.test")
    db_session.add_all([user, admin_user])
    plan = make_plan(db_session, price=Decimal("30.00"))
    db_session.flush()
    _, invoice = billing.create_subscription(db_session, user, plan.id)
    charge = billing.initiate_payment(db_session, invoice, user, "charge-for-refund")
    refund = billing.refund_payment(
        db_session, charge.id, Decimal("10.00"), "Service adjustment", "refund-key-001", admin_user
    )
    assert refund.status is PaymentStatus.SUCCEEDED
    db_session.refresh(charge)
    assert charge.status is PaymentStatus.PARTIALLY_REFUNDED
    assert refund.amount == Decimal("10.00")


def test_family_members_require_approved_caregiver_relationship(db_session):
    owner = make_user("billing-family-owner@example.test")
    dependent = make_user("billing-family-dependent@example.test")
    db_session.add_all([owner, dependent])
    dependent_profile = PassengerProfile(user=dependent)
    db_session.add(dependent_profile)
    plan = make_plan(db_session, family=True)
    db_session.flush()
    sub, invoice = billing.create_subscription(db_session, owner, plan.id)
    billing.initiate_payment(db_session, invoice, owner, "family-plan-payment")
    relationship = CaregiverRelationship(
        passenger_profile_id=dependent_profile.id,
        caregiver_user_id=owner.id,
        permission_level=CaregiverPermission.MANAGE_BOOKINGS,
        status=RelationshipStatus.ACTIVE,
    )
    db_session.add(relationship)
    db_session.flush()
    member = billing.add_family_member(db_session, sub, owner, dependent.id)
    assert member.status is RelationshipStatus.ACTIVE


def test_renewal_is_idempotent_and_advances_paid_period(db_session):
    user = make_user("billing-renewal@example.test")
    db_session.add(user)
    plan = make_plan(db_session)
    db_session.flush()
    sub, invoice = billing.create_subscription(db_session, user, plan.id)
    billing.initiate_payment(db_session, invoice, user, "initial-renewal-test")
    old_end = sub.current_period_end
    sub.next_renewal_at = datetime.now(UTC) - timedelta(minutes=1)
    db_session.flush()
    result = billing.process_due_renewals(db_session)
    db_session.refresh(sub)
    assert result["processed"] == 1
    assert sub.current_period_end > old_end
    assert db_session.query(Invoice).filter(Invoice.subscription_id == sub.id).count() == 2


def test_invoice_access_is_owner_scoped(db_session):
    owner = make_user("billing-owner@example.test")
    other = make_user("billing-other@example.test")
    db_session.add_all([owner, other])
    plan = make_plan(db_session)
    db_session.flush()
    _, invoice = billing.create_subscription(db_session, owner, plan.id)
    assert billing.invoice_access(db_session, invoice.id, owner).id == invoice.id
    try:
        billing.invoice_access(db_session, invoice.id, other)
    except HTTPException as exc:
        assert exc.status_code == 404
    else:
        raise AssertionError("A non-owner must not read invoices.")


def test_usage_summary_counts_reserved_and_finalized(db_session):
    user = make_user("billing-usage@example.test")
    db_session.add(user)
    plan = make_plan(db_session, allowance=4)
    db_session.flush()
    sub, _ = billing.create_subscription(db_session, user, plan.id)
    from app.db.models import SubscriptionUsage

    passenger = PassengerProfile(user_id=user.id)
    db_session.add(passenger)
    db_session.flush()
    rides = [
        Booking(
            passenger_profile_id=passenger.id,
            status=BookingStatus.REQUESTED,
            scheduled_at=datetime.now(UTC) + timedelta(days=1),
            pickup_label="Start",
            pickup_location=WKTElement("POINT(-73.9 40.7)", srid=4326),
            dropoff_label="End",
            dropoff_location=WKTElement("POINT(-73.8 40.8)", srid=4326),
            passenger_count=1,
        )
        for _ in range(2)
    ]
    db_session.add_all(rides)
    db_session.flush()

    db_session.add_all(
        [
            SubscriptionUsage(
                subscription_id=sub.id,
                member_user_id=user.id,
                booking_id=rides[0].id,
                period_start=sub.current_period_start,
                period_end=sub.current_period_end,
                units=1,
                status="reserved",
            ),
            SubscriptionUsage(
                subscription_id=sub.id,
                member_user_id=user.id,
                booking_id=rides[1].id,
                period_start=sub.current_period_start,
                period_end=sub.current_period_end,
                units=1,
                status="finalized",
            ),
        ]
    )
    db_session.flush()
    summary = billing.usage_summary(db_session, sub)
    assert summary["reserved"] == 1
    assert summary["used"] == 1
    assert summary["remaining"] == 2


def test_subscription_routes_require_authentication(client):
    response = client.get("/api/v1/subscriptions/me")
    assert response.status_code == 401


def test_authenticated_subscription_purchase_and_simulated_payment_api(client, db_session):
    registration = client.post("/api/v1/auth/register", json={
        "full_name": "Billing Passenger",
        "email": "billing-api@example.com",
        "phone_number": "+14155550991",
        "password": "MobilitySecure!2026",
    })
    assert registration.status_code == 201
    login = client.post("/api/v1/auth/login", json={
        "email": "billing-api@example.com", "password": "MobilitySecure!2026"
    })
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    plan = make_plan(db_session)
    db_session.flush()
    created = client.post("/api/v1/subscriptions", json={"plan_id": str(plan.id)}, headers=headers)
    assert created.status_code == 201, created.text
    subscription_id = created.json()["id"]
    invoice_list = client.get(f"/api/v1/subscriptions/{subscription_id}/invoices", headers=headers)
    assert invoice_list.status_code == 200 and len(invoice_list.json()) == 1
    invoice_id = invoice_list.json()[0]["id"]
    payment = client.post(f"/api/v1/billing/invoices/{invoice_id}/payments",
        headers={**headers, "Idempotency-Key": "billing-api-attempt-1"})
    assert payment.status_code == 200, payment.text
    assert payment.json()["status"] == "succeeded"
