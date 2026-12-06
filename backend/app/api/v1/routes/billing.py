from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.api.dependencies import require_roles
from app.db.dependencies import get_db
from app.db.models import BillingAuditEvent, Invoice, PaymentTransaction, Subscription, User
from app.db.models.enums import UserRole
from app.schemas.billing import (
    BillingAuditRead,
    FamilyMemberCreate,
    FamilyMemberRead,
    InvoiceRead,
    PaymentRead,
    PlanChangeWrite,
    PlanPatch,
    PlanRead,
    PlanWrite,
    RefundWrite,
    SubscriptionCancelWrite,
    SubscriptionCreate,
    SubscriptionRead,
    SubscriptionTransitionWrite,
    UsageSummaryRead,
)
from app.services import billing

router = APIRouter(tags=["billing"])
passenger = require_roles(UserRole.PASSENGER, UserRole.CAREGIVER)
admin = require_roles(UserRole.ADMIN)


@router.get("/billing/plans", response_model=list[PlanRead])
def plans(db: Session = Depends(get_db)):
    return billing.list_plans(db)


@router.get("/admin/billing/plans", response_model=list[PlanRead])
def admin_plans(_user: User = Depends(admin), db: Session = Depends(get_db)):
    return billing.list_plans(db, include_inactive=True)


@router.post("/admin/billing/plans", response_model=PlanRead, status_code=201)
def create_plan(data: PlanWrite, _user: User = Depends(admin), db: Session = Depends(get_db)):
    return billing.create_plan(db, data.model_dump())


@router.patch("/admin/billing/plans/{plan_id}", response_model=PlanRead)
def patch_plan(
    plan_id: UUID, data: PlanPatch, _user: User = Depends(admin), db: Session = Depends(get_db)
):
    return billing.update_plan(db, plan_id, data.model_dump(exclude_unset=True))


@router.post("/subscriptions", response_model=SubscriptionRead, status_code=201)
def create_subscription(
    data: SubscriptionCreate, user: User = Depends(passenger), db: Session = Depends(get_db)
):
    sub, _invoice = billing.create_subscription(db, user, data.plan_id)
    return sub


@router.get("/subscriptions/me", response_model=list[SubscriptionRead])
def my_subscriptions(user: User = Depends(passenger), db: Session = Depends(get_db)):
    return billing.list_user_subscriptions(db, user)


@router.get("/subscriptions/{subscription_id}", response_model=SubscriptionRead)
def get_subscription(
    subscription_id: UUID, user: User = Depends(passenger), db: Session = Depends(get_db)
):
    return billing.owned_subscription(db, subscription_id, user, allow_member=True)


@router.post("/subscriptions/{subscription_id}/pause", response_model=SubscriptionRead)
def pause(
    subscription_id: UUID,
    data: SubscriptionTransitionWrite | None = None,
    user: User = Depends(passenger),
    db: Session = Depends(get_db),
):
    sub = billing.owned_subscription(db, subscription_id, user)
    return billing.set_subscription_state(db, sub, "pause", user, data.reason if data else None)


@router.post("/subscriptions/{subscription_id}/resume", response_model=SubscriptionRead)
def resume(
    subscription_id: UUID,
    data: SubscriptionTransitionWrite | None = None,
    user: User = Depends(passenger),
    db: Session = Depends(get_db),
):
    sub = billing.owned_subscription(db, subscription_id, user)
    return billing.set_subscription_state(db, sub, "resume", user, data.reason if data else None)


@router.post("/subscriptions/{subscription_id}/cancel", response_model=SubscriptionRead)
def cancel(
    subscription_id: UUID,
    data: SubscriptionCancelWrite,
    user: User = Depends(passenger),
    db: Session = Depends(get_db),
):
    sub = billing.owned_subscription(db, subscription_id, user)
    return billing.set_subscription_state(
        db, sub, "cancel", user, data.reason, cancel_at_period_end=data.cancel_at_period_end
    )


@router.post("/subscriptions/{subscription_id}/plan", response_model=SubscriptionRead)
def plan_change(
    subscription_id: UUID,
    data: PlanChangeWrite,
    user: User = Depends(passenger),
    db: Session = Depends(get_db),
):
    sub = billing.owned_subscription(db, subscription_id, user)
    return billing.change_plan(db, sub, data.plan_id, user)


@router.get("/subscriptions/{subscription_id}/invoices", response_model=list[InvoiceRead])
def invoices(subscription_id: UUID, user: User = Depends(passenger), db: Session = Depends(get_db)):
    sub = billing.owned_subscription(db, subscription_id, user)
    if sub.user_id != user.id:
        raise HTTPException(404, "Subscription was not found.")
    return billing.list_invoices(db, sub)


@router.get("/billing/invoices/{invoice_id}", response_model=InvoiceRead)
def invoice(invoice_id: UUID, user: User = Depends(passenger), db: Session = Depends(get_db)):
    return billing.invoice_access(db, invoice_id, user)


@router.post("/billing/invoices/{invoice_id}/payments", response_model=PaymentRead)
def pay(
    invoice_id: UUID,
    idempotency_key: str = Header(alias="Idempotency-Key"),
    user: User = Depends(passenger),
    db: Session = Depends(get_db),
):
    item = billing.invoice_access(db, invoice_id, user)
    return billing.initiate_payment(db, item, user, idempotency_key)


@router.get("/subscriptions/{subscription_id}/payments", response_model=list[PaymentRead])
def payments(subscription_id: UUID, user: User = Depends(passenger), db: Session = Depends(get_db)):
    sub = billing.owned_subscription(db, subscription_id, user)
    if sub.user_id != user.id:
        raise HTTPException(404, "Subscription was not found.")
    return billing.list_payments(db, sub)


@router.get("/subscriptions/{subscription_id}/usage", response_model=UsageSummaryRead)
def usage(subscription_id: UUID, user: User = Depends(passenger), db: Session = Depends(get_db)):
    sub = billing.owned_subscription(db, subscription_id, user, allow_member=True)
    return billing.usage_summary(db, sub, user.id)


@router.get("/subscriptions/{subscription_id}/family", response_model=list[FamilyMemberRead])
def family(subscription_id: UUID, user: User = Depends(passenger), db: Session = Depends(get_db)):
    sub = billing.owned_subscription(db, subscription_id, user)
    return billing.family_members(db, sub)


@router.post(
    "/subscriptions/{subscription_id}/family", response_model=FamilyMemberRead, status_code=201
)
def add_family(
    subscription_id: UUID,
    data: FamilyMemberCreate,
    user: User = Depends(passenger),
    db: Session = Depends(get_db),
):
    sub = billing.owned_subscription(db, subscription_id, user)
    return billing.add_family_member(db, sub, user, data.dependent_user_id)


@router.delete("/subscriptions/{subscription_id}/family/{dependent_user_id}", status_code=204)
def remove_family(
    subscription_id: UUID,
    dependent_user_id: UUID,
    user: User = Depends(passenger),
    db: Session = Depends(get_db),
):
    sub = billing.owned_subscription(db, subscription_id, user)
    billing.remove_family_member(db, sub, dependent_user_id, user)


@router.post("/admin/billing/payments/{transaction_id}/refund", response_model=PaymentRead)
def refund(
    transaction_id: UUID,
    data: RefundWrite,
    idempotency_key: str = Header(alias="Idempotency-Key"),
    user: User = Depends(admin),
    db: Session = Depends(get_db),
):
    return billing.refund_payment(
        db, transaction_id, data.amount, data.reason, idempotency_key, user
    )


@router.get("/admin/billing/subscriptions", response_model=list[SubscriptionRead])
def admin_subscriptions(_user: User = Depends(admin), db: Session = Depends(get_db)):
    return list(
        db.scalars(select(Subscription).order_by(Subscription.created_at.desc()).limit(500))
    )


@router.get("/admin/billing/invoices", response_model=list[InvoiceRead])
def admin_invoices(_user: User = Depends(admin), db: Session = Depends(get_db)):
    return list(db.scalars(select(Invoice).order_by(Invoice.issued_at.desc()).limit(500)))


@router.get("/admin/billing/payments", response_model=list[PaymentRead])
def admin_payments(_user: User = Depends(admin), db: Session = Depends(get_db)):
    return list(
        db.scalars(
            select(PaymentTransaction).order_by(PaymentTransaction.created_at.desc()).limit(500)
        )
    )


@router.get("/admin/billing/audit-events", response_model=list[BillingAuditRead])
def audit_events(_user: User = Depends(admin), db: Session = Depends(get_db)):
    return list(
        db.scalars(
            select(BillingAuditEvent).order_by(BillingAuditEvent.created_at.desc()).limit(500)
        )
    )


@router.get("/admin/billing/renewals")
def renewal_status(_user: User = Depends(admin), db: Session = Depends(get_db)):
    return {
        "due": db.scalar(
            select(func.count())
            .select_from(Subscription)
            .where(
                Subscription.next_renewal_at <= datetime.now(UTC),
                or_(
                    Subscription.status.in_(["active", "past_due", "grace_period"]),
                    and_(
                        Subscription.status == "paused", Subscription.cancel_at_period_end.is_(True)
                    ),
                ),
            )
        )
        or 0
    }
