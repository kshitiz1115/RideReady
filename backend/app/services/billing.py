"""Subscription, invoice, payment and allowance workflows.

The only configured provider is deliberately simulated. This module never accepts a
client-supplied amount or payment outcome.
"""

import calendar
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import (
    BillingAuditEvent,
    Booking,
    CaregiverRelationship,
    Invoice,
    PassengerProfile,
    PaymentTransaction,
    RideOccurrence,
    Subscription,
    SubscriptionMember,
    SubscriptionPlan,
    SubscriptionUsage,
    User,
)
from app.db.models.enums import (
    BillingCycle,
    CaregiverPermission,
    InvoiceStatus,
    PaymentStatus,
    RelationshipStatus,
    SubscriptionStatus,
    TransactionType,
)
from app.services.payment_providers import get_payment_provider

ACTIVE_SUBSCRIPTION_STATUSES = {
    SubscriptionStatus.PENDING,
    SubscriptionStatus.TRIALING,
    SubscriptionStatus.ACTIVE,
    SubscriptionStatus.PAST_DUE,
    SubscriptionStatus.GRACE_PERIOD,
    SubscriptionStatus.PAUSED,
}


def _http(code: int, message: str):
    raise HTTPException(code, message)


def _period_end(start: datetime, cycle: BillingCycle, count: int) -> datetime:
    if cycle is BillingCycle.WEEKLY:
        return start + timedelta(weeks=count)
    if cycle is BillingCycle.YEARLY:
        year = start.year + count
        return start.replace(
            year=year, day=min(start.day, calendar.monthrange(year, start.month)[1])
        )
    index = start.year * 12 + start.month - 1 + count
    year, month = divmod(index, 12)
    month += 1
    return start.replace(
        year=year, month=month, day=min(start.day, calendar.monthrange(year, month)[1])
    )


def _audit(
    db: Session,
    event: str,
    *,
    actor: User | None = None,
    subscription: Subscription | None = None,
    invoice: Invoice | None = None,
    transaction: PaymentTransaction | None = None,
    details: dict | None = None,
) -> None:
    audit = BillingAuditEvent(
            id=uuid4(),
            actor_user_id=actor.id if actor else None,
            subscription_id=subscription.id if subscription else None,
            invoice_id=invoice.id if invoice else None,
            transaction_id=transaction.id if transaction else None,
            event_type=event,
            details=details or {},
        )
    db.add(audit)
    titles = {
        "subscription.created": ("Subscription started", "Your subscription was created."),
        "subscription.pause": ("Subscription paused", "Your subscription was paused."),
        "subscription.resume": ("Subscription resumed", "Your subscription was resumed."),
        "subscription.cancel": ("Subscription cancelled", "Your subscription was cancelled."),
        "payment.succeeded": ("Payment successful", "A subscription payment was successful."),
        "payment.failed": ("Payment needs attention", "A subscription payment could not be completed."),
        "payment.refund_processed": ("Refund update", "A refund update is available."),
    }
    if subscription is not None and event in titles:
        from app.services.notifications import enqueue_notification

        event_type = event
        title, message = titles[event]
        if details and details.get("renewal") is True:
            if event == "payment.succeeded":
                event_type, title, message = "subscription.renewal_succeeded", "Subscription renewed", "Your subscription renewal payment was successful."
            elif event == "payment.failed":
                event_type, title, message = "subscription.renewal_failed", "Renewal needs attention", "Your subscription renewal payment could not be completed."
        if event == "payment.refund_processed" and transaction is not None:
            if transaction.status is PaymentStatus.FAILED:
                title, message = "Refund failed", "Your refund could not be completed. Contact support if you need help."
            elif transaction.status is PaymentStatus.PENDING:
                title, message = "Refund pending", "Your refund request is still being processed."
        marker = (transaction.id or audit.id) if transaction else audit.id
        enqueue_notification(
            db, user_id=subscription.user_id, category="billing", event_type=event_type,
            event_key=f"billing:{event_type}:{marker}", title=title, message=message,
            related_entity_type="subscription", related_entity_id=subscription.id,
        )


def _snapshot(plan: SubscriptionPlan) -> dict:
    return {
        "price_snapshot": plan.price,
        "currency_snapshot": plan.currency,
        "billing_cycle_snapshot": plan.billing_cycle,
        "billing_cycle_count_snapshot": plan.billing_cycle_count,
        "ride_allowance_snapshot": plan.ride_allowance,
        "family_enabled_snapshot": plan.is_family_plan,
        "max_dependents_snapshot": plan.max_dependents,
        "shared_ride_allowance_snapshot": plan.shared_ride_allowance,
    }


def _invoice(
    db: Session,
    sub: Subscription,
    start: datetime,
    end: datetime,
    price: Decimal,
    currency: str,
    description: str,
) -> Invoice:
    existing = db.scalar(
        select(Invoice)
        .where(
            Invoice.subscription_id == sub.id,
            Invoice.period_start == start,
            Invoice.period_end == end,
        )
        .with_for_update()
    )
    if existing:
        return existing
    amount = Decimal(price).quantize(Decimal("0.01"))
    invoice = Invoice(
        subscription_id=sub.id,
        invoice_number=f"MM-{UUID(int=__import__('secrets').randbits(128)).hex[:20].upper()}",
        status=InvoiceStatus.OPEN,
        subtotal=amount,
        tax_amount=Decimal("0.00"),
        total_amount=amount,
        currency=currency,
        issued_at=datetime.now(UTC),
        due_at=datetime.now(UTC) + timedelta(days=7),
        period_start=start,
        period_end=end,
        line_items=[
            {
                "description": description,
                "quantity": 1,
                "unit_amount": str(amount),
                "amount": str(amount),
            }
        ],
        tax_details={"configured": False, "amount": "0.00"},
    )
    db.add(invoice)
    db.flush()
    return invoice


def list_plans(db: Session, *, include_inactive: bool = False) -> list[SubscriptionPlan]:
    stmt = select(SubscriptionPlan).order_by(SubscriptionPlan.price, SubscriptionPlan.name)
    if not include_inactive:
        stmt = stmt.where(SubscriptionPlan.is_active.is_(True))
    return list(db.scalars(stmt))


def create_plan(db: Session, data: dict) -> SubscriptionPlan:
    plan = SubscriptionPlan(**data)
    db.add(plan)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        _http(status.HTTP_409_CONFLICT, "A plan with that name or invalid terms already exists.")
    db.refresh(plan)
    return plan


def update_plan(db: Session, plan_id: UUID, data: dict) -> SubscriptionPlan:
    plan = db.scalar(
        select(SubscriptionPlan).where(SubscriptionPlan.id == plan_id).with_for_update()
    )
    if plan is None:
        _http(404, "Subscription plan was not found.")
    for key, value in data.items():
        if value is not None:
            setattr(plan, key, value)
    plan.version += 1
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        _http(
            status.HTTP_409_CONFLICT,
            "Plan update conflicts with existing subscriptions or plan constraints.",
        )
    db.refresh(plan)
    return plan


def create_subscription(db: Session, user: User, plan_id: UUID) -> tuple[Subscription, Invoice]:
    # Serialize subscription creation for the same account, including the no-row case.
    db.scalar(select(User).where(User.id == user.id).with_for_update())
    plan = db.get(SubscriptionPlan, plan_id)
    if plan is None or not plan.is_active:
        _http(404, "Active subscription plan was not found.")
    existing = db.scalar(
        select(Subscription)
        .where(
            Subscription.user_id == user.id, Subscription.status.in_(ACTIVE_SUBSCRIPTION_STATUSES)
        )
        .with_for_update()
    )
    if existing:
        _http(409, "An active subscription already exists for this account.")
    now = datetime.now(UTC)
    end = _period_end(now, plan.billing_cycle, plan.billing_cycle_count)
    sub = Subscription(
        user_id=user.id,
        plan_id=plan.id,
        status=SubscriptionStatus.PENDING,
        started_at=now,
        current_period_start=now,
        current_period_end=end,
        next_renewal_at=end,
        cancel_at_period_end=False,
        **_snapshot(plan),
    )
    db.add(sub)
    db.flush()
    invoice = _invoice(db, sub, now, end, plan.price, plan.currency, plan.name)
    _audit(
        db,
        "subscription.created",
        actor=user,
        subscription=sub,
        invoice=invoice,
        details={"plan_id": str(plan.id), "plan_version": plan.version},
    )
    db.commit()
    db.refresh(sub)
    db.refresh(invoice)
    return sub, invoice


def owned_subscription(
    db: Session, sub_id: UUID, user: User, *, allow_member: bool = False
) -> Subscription:
    sub = db.scalar(select(Subscription).where(Subscription.id == sub_id).with_for_update())
    if sub is None:
        _http(404, "Subscription was not found.")
    if sub.user_id == user.id:
        return sub
    if allow_member and db.scalar(
        select(SubscriptionMember.id).where(
            SubscriptionMember.subscription_id == sub.id,
            SubscriptionMember.user_id == user.id,
            SubscriptionMember.status == RelationshipStatus.ACTIVE,
        )
    ):
        return sub
    _http(404, "Subscription was not found.")


def list_user_subscriptions(db: Session, user: User) -> list[Subscription]:
    return list(
        db.scalars(
            select(Subscription)
            .where(Subscription.user_id == user.id)
            .order_by(Subscription.created_at.desc())
        )
    )


def set_subscription_state(
    db: Session,
    sub: Subscription,
    action: str,
    actor: User,
    reason: str | None = None,
    *,
    cancel_at_period_end: bool = True,
) -> Subscription:
    now = datetime.now(UTC)
    if action == "pause":
        if sub.status is not SubscriptionStatus.ACTIVE:
            _http(409, "Only active subscriptions can be paused.")
        sub.status, sub.paused_at = SubscriptionStatus.PAUSED, now
    elif action == "resume":
        if sub.status is not SubscriptionStatus.PAUSED or not sub.paused_at:
            _http(409, "Only paused subscriptions can be resumed.")
        delta = now - sub.paused_at
        sub.current_period_end += delta
        if sub.next_renewal_at:
            sub.next_renewal_at += delta
        sub.status, sub.resumed_at, sub.paused_at = SubscriptionStatus.ACTIVE, now, None
    elif action == "cancel":
        if sub.status in {SubscriptionStatus.CANCELLED, SubscriptionStatus.EXPIRED}:
            _http(409, "Subscription is already ended.")
        sub.cancel_at_period_end = cancel_at_period_end
        sub.cancellation_effective_at = sub.current_period_end if cancel_at_period_end else now
        if not cancel_at_period_end:
            sub.status, sub.cancelled_at = SubscriptionStatus.CANCELLED, now
            sub.next_renewal_at = None
        if reason:
            _audit(
                db,
                "subscription.cancellation_requested",
                actor=actor,
                subscription=sub,
                details={"reason": reason},
            )
    else:
        _http(400, "Unsupported subscription action.")
    _audit(db, f"subscription.{action}", actor=actor, subscription=sub)
    db.commit()
    db.refresh(sub)
    return sub


def change_plan(db: Session, sub: Subscription, plan_id: UUID, actor: User) -> Subscription:
    plan = db.get(SubscriptionPlan, plan_id)
    if plan is None or not plan.is_active:
        _http(404, "Active subscription plan was not found.")
    if sub.status not in {
        SubscriptionStatus.ACTIVE,
        SubscriptionStatus.PAST_DUE,
        SubscriptionStatus.GRACE_PERIOD,
    }:
        _http(409, "Plan changes require an active subscription.")
    active_dependents = (
        db.scalar(
            select(func.count())
            .select_from(SubscriptionMember)
            .where(
                SubscriptionMember.subscription_id == sub.id,
                SubscriptionMember.status == RelationshipStatus.ACTIVE,
            )
        )
        or 0
    )
    if active_dependents and (not plan.is_family_plan or active_dependents > plan.max_dependents):
        _http(409, "Remove family members before scheduling a plan with a lower family allowance.")
    sub.pending_plan_id = plan.id
    sub.pending_price_snapshot = plan.price
    sub.pending_currency_snapshot = plan.currency
    sub.pending_billing_cycle_snapshot = plan.billing_cycle
    sub.pending_billing_cycle_count_snapshot = plan.billing_cycle_count
    sub.pending_ride_allowance_snapshot = plan.ride_allowance
    sub.pending_family_enabled_snapshot = plan.is_family_plan
    sub.pending_max_dependents_snapshot = plan.max_dependents
    sub.pending_shared_ride_allowance_snapshot = plan.shared_ride_allowance
    _audit(
        db,
        "subscription.plan_change_scheduled",
        actor=actor,
        subscription=sub,
        details={"plan_id": str(plan.id), "plan_version": plan.version},
    )
    db.commit()
    db.refresh(sub)
    return sub


def invoice_access(db: Session, invoice_id: UUID, user: User) -> Invoice:
    invoice = db.scalar(
        select(Invoice)
        .join(Subscription)
        .where(Invoice.id == invoice_id, Subscription.user_id == user.id)
    )
    if invoice is None:
        _http(404, "Invoice was not found.")
    return invoice


def list_invoices(db: Session, sub: Subscription) -> list[Invoice]:
    return list(
        db.scalars(
            select(Invoice)
            .where(Invoice.subscription_id == sub.id)
            .order_by(Invoice.issued_at.desc())
        )
    )


def _run_charge(
    db: Session, invoice_id: UUID, key: str, *, actor: User | None, renewal: bool = False
) -> PaymentTransaction:
    key = key.strip()
    if not key or len(key) > 128 or any(ord(char) < 32 for char in key):
        _http(422, "A valid Idempotency-Key header is required.")
    invoice = db.scalar(select(Invoice).where(Invoice.id == invoice_id).with_for_update())
    if invoice is None:
        _http(404, "Invoice was not found.")
    existing = db.scalar(
        select(PaymentTransaction).where(PaymentTransaction.idempotency_key == key)
    )
    if existing:
        if (
            existing.invoice_id != invoice.id
            or existing.transaction_type is not TransactionType.CHARGE
        ):
            _http(409, "Idempotency key has already been used for another operation.")
        return existing
    if invoice.status is InvoiceStatus.PAID:
        _http(409, "Invoice has already been paid.")
    pending = db.scalar(
        select(PaymentTransaction).where(
            PaymentTransaction.invoice_id == invoice.id,
            PaymentTransaction.transaction_type == TransactionType.CHARGE,
            PaymentTransaction.status == PaymentStatus.PENDING,
        )
    )
    if pending:
        _http(409, "A payment attempt is already pending for this invoice.")
    attempt = (
        db.scalar(
            select(func.max(PaymentTransaction.attempt_number)).where(
                PaymentTransaction.invoice_id == invoice.id,
                PaymentTransaction.transaction_type == TransactionType.CHARGE,
            )
        )
        or 0
    ) + 1
    settings = get_settings()
    txn = PaymentTransaction(
        invoice_id=invoice.id,
        transaction_type=TransactionType.CHARGE,
        status=PaymentStatus.PENDING,
        amount=invoice.total_amount,
        currency=invoice.currency,
        provider=settings.billing_payment_provider,
        idempotency_key=key,
        attempt_number=attempt,
        is_simulated=True,
    )
    db.add(txn)
    _audit(
        db,
        "payment.attempted",
        actor=actor,
        subscription=invoice.subscription,
        invoice=invoice,
        transaction=txn,
        details={"attempt": attempt},
    )
    db.commit()  # Persist idempotency record before calling provider.
    db.refresh(txn)
    try:
        result = get_payment_provider().charge(
            amount=txn.amount, currency=txn.currency, idempotency_key=key
        )
    except RuntimeError:  # provider exceptions must not leak or lose the attempt record
        result = None
    txn = db.scalar(
        select(PaymentTransaction).where(PaymentTransaction.id == txn.id).with_for_update()
    )
    invoice = db.scalar(select(Invoice).where(Invoice.id == invoice_id).with_for_update())
    sub = db.scalar(
        select(Subscription).where(Subscription.id == invoice.subscription_id).with_for_update()
    )
    now = datetime.now(UTC)
    txn.processed_at = now
    if result is None:
        txn.status, txn.failure_code, txn.failure_description = (
            PaymentStatus.FAILED,
            "provider_error",
            "Payment could not be processed.",
        )
    else:
        txn.provider_reference = result.reference
        txn.status = result.status
        if txn.status is PaymentStatus.FAILED:
            txn.failure_code, txn.failure_description = (
                "payment_declined",
                "Payment was not successful.",
            )
    if txn.status is PaymentStatus.SUCCEEDED:
        first_activation = sub.status in {SubscriptionStatus.PENDING, SubscriptionStatus.TRIALING}
        invoice.status, invoice.paid_at = InvoiceStatus.PAID, now
        if sub.status in {
            SubscriptionStatus.PENDING,
            SubscriptionStatus.PAST_DUE,
            SubscriptionStatus.GRACE_PERIOD,
            SubscriptionStatus.TRIALING,
        } or (invoice.period_end and invoice.period_end > sub.current_period_end):
            sub.status = SubscriptionStatus.ACTIVE
            sub.current_period_start = invoice.period_start or now
            sub.current_period_end = invoice.period_end or sub.current_period_end
            sub.next_renewal_at = sub.current_period_end
            sub.retry_count, sub.grace_until = 0, None
            if sub.pending_plan_id and invoice.period_end:
                sub.plan_id = sub.pending_plan_id
                sub.pending_plan_id = None
                for dst, src in (
                    ("price_snapshot", "pending_price_snapshot"),
                    ("currency_snapshot", "pending_currency_snapshot"),
                    ("billing_cycle_snapshot", "pending_billing_cycle_snapshot"),
                    ("billing_cycle_count_snapshot", "pending_billing_cycle_count_snapshot"),
                    ("ride_allowance_snapshot", "pending_ride_allowance_snapshot"),
                    ("family_enabled_snapshot", "pending_family_enabled_snapshot"),
                    ("max_dependents_snapshot", "pending_max_dependents_snapshot"),
                    ("shared_ride_allowance_snapshot", "pending_shared_ride_allowance_snapshot"),
                ):
                    setattr(sub, dst, getattr(sub, src))
                    setattr(sub, src, None)
        _audit(db, "payment.succeeded", actor=actor, subscription=sub, invoice=invoice,
               transaction=txn, details={"renewal": renewal})
        if first_activation and sub.status is SubscriptionStatus.ACTIVE:
            from app.services.notifications import enqueue_notification

            enqueue_notification(db, user_id=sub.user_id, category="billing",
                event_type="subscription.activated", event_key=f"subscription.activated:{txn.id}",
                title="Subscription activated", message="Your subscription is active.",
                related_entity_type="subscription", related_entity_id=sub.id)
    elif txn.status is PaymentStatus.FAILED:
        invoice.status = InvoiceStatus.PAST_DUE
        grace_started = False
        if renewal:
            sub.status = SubscriptionStatus.GRACE_PERIOD
            sub.retry_count += 1
            if sub.grace_until is None:
                grace_started = True
                sub.grace_until = now + timedelta(days=settings.billing_grace_period_days)
            delays = settings.billing_retry_delays_days
            sub.next_renewal_at = (
                now + timedelta(days=delays[min(sub.retry_count - 1, len(delays) - 1)])
                if delays
                else sub.grace_until
            )
        _audit(
            db,
            "payment.failed",
            actor=actor,
            subscription=sub,
            invoice=invoice,
            transaction=txn,
            details={"failure_code": txn.failure_code, "renewal": renewal},
        )
        if grace_started:
            from app.services.notifications import enqueue_notification

            enqueue_notification(db, user_id=sub.user_id, category="billing",
                event_type="subscription.grace_period_started",
                event_key=f"subscription.grace_period_started:{txn.id}",
                title="Subscription grace period started",
                message="Your renewal payment did not complete; a grace period is now active.",
                related_entity_type="subscription", related_entity_id=sub.id)
    db.commit()
    db.refresh(txn)
    return txn


def initiate_payment(db: Session, invoice: Invoice, user: User, key: str) -> PaymentTransaction:
    if invoice.subscription.user_id != user.id:
        _http(404, "Invoice was not found.")
    return _run_charge(db, invoice.id, key, actor=user)


def list_payments(db: Session, sub: Subscription) -> list[PaymentTransaction]:
    return list(
        db.scalars(
            select(PaymentTransaction)
            .join(Invoice)
            .where(
                Invoice.subscription_id == sub.id,
                PaymentTransaction.transaction_type == TransactionType.CHARGE,
            )
            .order_by(PaymentTransaction.created_at.desc())
        )
    )


def refund_payment(
    db: Session, transaction_id: UUID, amount: Decimal, reason: str, key: str, actor: User
) -> PaymentTransaction:
    key = key.strip()
    if not key or len(key) > 128 or any(ord(char) < 32 for char in key):
        _http(422, "A valid Idempotency-Key header is required.")
    original = db.scalar(
        select(PaymentTransaction).where(PaymentTransaction.id == transaction_id).with_for_update()
    )
    if (
        original is None
        or original.transaction_type is not TransactionType.CHARGE
        or original.status not in {PaymentStatus.SUCCEEDED, PaymentStatus.PARTIALLY_REFUNDED}
    ):
        _http(409, "Only successful charges can be refunded.")
    prior = db.scalar(select(PaymentTransaction).where(PaymentTransaction.idempotency_key == key))
    if prior:
        if prior.original_transaction_id != original.id:
            _http(409, "Idempotency key has already been used for another operation.")
        return prior
    refunded = db.scalar(
        select(func.coalesce(func.sum(PaymentTransaction.amount), 0)).where(
            PaymentTransaction.original_transaction_id == original.id,
            PaymentTransaction.transaction_type == TransactionType.REFUND,
            PaymentTransaction.status == PaymentStatus.SUCCEEDED,
        )
    ) or Decimal(0)
    if amount <= 0 or amount > original.amount - refunded:
        _http(422, "Refund amount exceeds the remaining refundable balance.")
    txn = PaymentTransaction(
        invoice_id=original.invoice_id,
        original_transaction_id=original.id,
        transaction_type=TransactionType.REFUND,
        status=PaymentStatus.PENDING,
        amount=amount,
        currency=original.currency,
        provider=original.provider,
        idempotency_key=key,
        attempt_number=1,
        is_simulated=True,
    )
    db.add(txn)
    db.flush()
    _audit(
        db,
        "payment.refund_requested",
        actor=actor,
        invoice=txn.invoice,
        transaction=txn,
        details={"reason": reason[:500]},
    )
    db.commit()
    db.refresh(txn)
    try:
        result = get_payment_provider().refund(
            original_reference=original.provider_reference,
            amount=amount,
            currency=txn.currency,
            idempotency_key=key,
        )
    except RuntimeError:
        result = None
    original = db.scalar(
        select(PaymentTransaction).where(PaymentTransaction.id == transaction_id).with_for_update()
    )
    txn = db.scalar(
        select(PaymentTransaction).where(PaymentTransaction.id == txn.id).with_for_update()
    )
    txn.processed_at = datetime.now(UTC)
    if result and result.status is PaymentStatus.SUCCEEDED:
        txn.status, txn.provider_reference = PaymentStatus.SUCCEEDED, result.reference
        refunded = (
            db.scalar(
                select(func.coalesce(func.sum(PaymentTransaction.amount), 0)).where(
                    PaymentTransaction.original_transaction_id == original.id,
                    PaymentTransaction.transaction_type == TransactionType.REFUND,
                    PaymentTransaction.status == PaymentStatus.SUCCEEDED,
                )
            )
            or Decimal(0)
        ) + amount
        original.status = (
            PaymentStatus.REFUNDED
            if refunded >= original.amount
            else PaymentStatus.PARTIALLY_REFUNDED
        )
        if original.status is PaymentStatus.REFUNDED:
            txn.invoice.status = InvoiceStatus.REFUNDED
    else:
        txn.status, txn.failure_code, txn.failure_description = (
            PaymentStatus.FAILED,
            "refund_failed",
            "Refund could not be processed.",
        )
    _audit(db, "payment.refund_processed", actor=actor, invoice=txn.invoice, transaction=txn)
    db.commit()
    db.refresh(txn)
    return txn


def add_family_member(
    db: Session, sub: Subscription, caregiver: User, dependent_user_id: UUID
) -> SubscriptionMember:
    sub = db.scalar(select(Subscription).where(Subscription.id == sub.id).with_for_update())
    if not sub.family_enabled_snapshot:
        _http(409, "This subscription does not include family membership.")
    if dependent_user_id == sub.user_id:
        _http(422, "The account owner cannot be added as a dependent.")
    profile = db.scalar(
        select(PassengerProfile).where(PassengerProfile.user_id == dependent_user_id)
    )
    relation = db.scalar(
        select(CaregiverRelationship).where(
            CaregiverRelationship.passenger_profile_id == (profile.id if profile else None),
            CaregiverRelationship.caregiver_user_id == sub.user_id,
            CaregiverRelationship.status == RelationshipStatus.ACTIVE,
            CaregiverRelationship.permission_level.in_(
                [CaregiverPermission.MANAGE_BOOKINGS, CaregiverPermission.FULL]
            ),
        )
    )
    if not profile or not relation:
        _http(404, "An approved caregiver relationship with booking permission is required.")
    count = (
        db.scalar(
            select(func.count())
            .select_from(SubscriptionMember)
            .where(
                SubscriptionMember.subscription_id == sub.id,
                SubscriptionMember.status == RelationshipStatus.ACTIVE,
            )
        )
        or 0
    )
    if count >= sub.max_dependents_snapshot:
        _http(409, "This subscription has reached its dependent limit.")
    old = db.scalar(
        select(SubscriptionMember).where(
            SubscriptionMember.subscription_id == sub.id,
            SubscriptionMember.user_id == dependent_user_id,
        )
    )
    if old and old.status is RelationshipStatus.ACTIVE:
        _http(409, "This member is already active on the subscription.")
    if old:
        old.status, old.removed_at, old.added_at = (
            RelationshipStatus.ACTIVE,
            None,
            datetime.now(UTC),
        )
        old.caregiver_relationship_id = relation.id
        member = old
    else:
        member = SubscriptionMember(
            subscription_id=sub.id,
            user_id=dependent_user_id,
            passenger_profile_id=profile.id,
            caregiver_relationship_id=relation.id,
            status=RelationshipStatus.ACTIVE,
        )
        db.add(member)
    _audit(
        db,
        "subscription.member_added",
        actor=caregiver,
        subscription=sub,
        details={"member_user_id": str(dependent_user_id)},
    )
    db.commit()
    db.refresh(member)
    return member


def remove_family_member(db: Session, sub: Subscription, user_id: UUID, actor: User) -> None:
    member = db.scalar(
        select(SubscriptionMember)
        .where(
            SubscriptionMember.subscription_id == sub.id,
            SubscriptionMember.user_id == user_id,
            SubscriptionMember.status == RelationshipStatus.ACTIVE,
        )
        .with_for_update()
    )
    if member is None:
        _http(404, "Family member was not found.")
    member.status, member.removed_at = RelationshipStatus.REVOKED, datetime.now(UTC)
    _audit(
        db,
        "subscription.member_removed",
        actor=actor,
        subscription=sub,
        details={"member_user_id": str(user_id)},
    )
    db.commit()


def family_members(db: Session, sub: Subscription) -> list[SubscriptionMember]:
    return list(
        db.scalars(
            select(SubscriptionMember)
            .where(SubscriptionMember.subscription_id == sub.id)
            .order_by(SubscriptionMember.added_at)
        )
    )


def subscription_for_ride(db: Session, sub_id: UUID, passenger_user_id: UUID) -> Subscription:
    sub = db.scalar(select(Subscription).where(Subscription.id == sub_id).with_for_update())
    if sub is None or sub.status is not SubscriptionStatus.ACTIVE:
        _http(409, "Selected subscription is not active.")
    if sub.user_id != passenger_user_id and not db.scalar(
        select(SubscriptionMember.id).where(
            SubscriptionMember.subscription_id == sub.id,
            SubscriptionMember.user_id == passenger_user_id,
            SubscriptionMember.status == RelationshipStatus.ACTIVE,
        )
    ):
        _http(404, "Subscription was not found.")
    if sub.current_period_start > datetime.now(UTC) or sub.current_period_end <= datetime.now(UTC):
        _http(409, "Subscription is outside its active billing period.")
    return sub


def reserve_usage(
    db: Session,
    sub_id: UUID,
    member_user_id: UUID,
    *,
    booking: Booking | None = None,
    occurrence: RideOccurrence | None = None,
) -> SubscriptionUsage | None:
    if not sub_id:
        return None
    sub = subscription_for_ride(db, sub_id, member_user_id)
    target_filter = (
        SubscriptionUsage.booking_id == (booking.id if booking else None)
        if booking
        else SubscriptionUsage.ride_occurrence_id == (occurrence.id if occurrence else None)
    )
    found = db.scalar(select(SubscriptionUsage).where(target_filter))
    if found:
        if found.subscription_id != sub.id:
            _http(409, "Ride is already associated with another subscription.")
        return found
    usage_query = select(func.coalesce(func.sum(SubscriptionUsage.units), 0)).where(
        SubscriptionUsage.subscription_id == sub.id,
        SubscriptionUsage.period_start == sub.current_period_start,
        SubscriptionUsage.status.in_(["reserved", "finalized"]),
    )
    if not sub.shared_ride_allowance_snapshot:
        usage_query = usage_query.where(SubscriptionUsage.member_user_id == member_user_id)
    used = db.scalar(usage_query) or 0
    if sub.ride_allowance_snapshot is not None and used >= sub.ride_allowance_snapshot:
        _http(409, "Subscription ride allowance is exhausted.")
    usage = SubscriptionUsage(
        subscription_id=sub.id,
        booking_id=booking.id if booking else None,
        ride_occurrence_id=occurrence.id if occurrence else None,
        member_user_id=member_user_id,
        period_start=sub.current_period_start,
        period_end=sub.current_period_end,
        units=1,
        status="reserved",
    )
    db.add(usage)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        _http(409, "Ride usage was concurrently reserved.")
    return usage


def release_usage(
    db: Session,
    *,
    booking_id: UUID | None = None,
    occurrence_id: UUID | None = None,
    finalize: bool = False,
) -> None:
    if not booking_id and not occurrence_id:
        return
    usage = db.scalar(
        select(SubscriptionUsage)
        .where(
            SubscriptionUsage.booking_id == booking_id
            if booking_id
            else SubscriptionUsage.ride_occurrence_id == occurrence_id
        )
        .with_for_update()
    )
    if usage and usage.status == "reserved":
        usage.status = "finalized" if finalize else "released"
        if finalize:
            usage.finalized_at = datetime.now(UTC)
        else:
            usage.released_at = datetime.now(UTC)


def usage_summary(db: Session, sub: Subscription, user_id: UUID | None = None) -> dict:
    stmt = select(
        SubscriptionUsage.status, func.coalesce(func.sum(SubscriptionUsage.units), 0)
    ).where(
        SubscriptionUsage.subscription_id == sub.id,
        SubscriptionUsage.period_start == sub.current_period_start,
    )
    if not sub.shared_ride_allowance_snapshot and user_id:
        stmt = stmt.where(SubscriptionUsage.member_user_id == user_id)
    rows = db.execute(stmt.group_by(SubscriptionUsage.status)).all()
    values = {status_: int(count) for status_, count in rows}
    reserved, used = values.get("reserved", 0), values.get("finalized", 0)
    allowance = sub.ride_allowance_snapshot
    return {
        "subscription_id": sub.id,
        "ride_allowance": allowance,
        "used": used,
        "reserved": reserved,
        "remaining": None if allowance is None else max(0, allowance - used - reserved),
        "shared": sub.shared_ride_allowance_snapshot,
        "current_period_start": sub.current_period_start,
        "current_period_end": sub.current_period_end,
    }


def process_due_renewals(db: Session, limit: int = 100) -> dict[str, int]:
    now = datetime.now(UTC)
    eligible_state = or_(
        Subscription.status.in_(
            [
                SubscriptionStatus.ACTIVE,
                SubscriptionStatus.PAST_DUE,
                SubscriptionStatus.GRACE_PERIOD,
            ]
        ),
        and_(
            Subscription.status == SubscriptionStatus.PAUSED,
            Subscription.cancel_at_period_end.is_(True),
        ),
    )
    ids = list(
        db.scalars(
            select(Subscription.id)
            .where(eligible_state, Subscription.next_renewal_at <= now)
            .order_by(Subscription.next_renewal_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
    )
    processed = failed = 0
    for sub_id in ids:
        sub = db.scalar(select(Subscription).where(Subscription.id == sub_id).with_for_update())
        if not sub:
            continue
        if sub.cancel_at_period_end:
            sub.status, sub.cancelled_at = SubscriptionStatus.CANCELLED, now
            sub.cancellation_effective_at = now
            _audit(db, "subscription.cancelled_at_period_end", subscription=sub)
            db.commit()
            processed += 1
            continue
        if sub.grace_until and now > sub.grace_until:
            sub.status, sub.cancelled_at = SubscriptionStatus.EXPIRED, now
            _audit(db, "subscription.expired_after_grace", subscription=sub)
            db.commit()
            processed += 1
            continue
        start = sub.current_period_end
        if sub.pending_plan_id:
            price = sub.pending_price_snapshot
            currency = sub.pending_currency_snapshot
            cycle, count = (
                sub.pending_billing_cycle_snapshot,
                sub.pending_billing_cycle_count_snapshot,
            )
            desc = f"Subscription plan change {sub.pending_plan_id}"
        else:
            price, currency = sub.price_snapshot, sub.currency_snapshot
            cycle, count = sub.billing_cycle_snapshot, sub.billing_cycle_count_snapshot
            desc = "Subscription renewal"
        end = _period_end(start, cycle, count)
        invoice = _invoice(db, sub, start, end, price, currency, desc)
        db.commit()
        key = f"renewal:{invoice.id}:attempt:{(db.scalar(select(func.max(PaymentTransaction.attempt_number)).where(PaymentTransaction.invoice_id == invoice.id)) or 0) + 1}"
        try:
            txn = _run_charge(db, invoice.id, key, actor=None, renewal=True)
            processed += 1
            if txn.status is PaymentStatus.FAILED:
                failed += 1
        except HTTPException:
            db.rollback()
            failed += 1
    return {"processed": processed, "failed": failed}
