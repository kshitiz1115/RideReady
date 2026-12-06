from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.models.common import TimestampMixin
from app.db.models.enums import (
    BillingCycle,
    InvoiceStatus,
    PaymentStatus,
    RelationshipStatus,
    SubscriptionStatus,
    TransactionType,
    enum_type,
)

if TYPE_CHECKING:
    from app.db.models.accessibility import CaregiverRelationship
    from app.db.models.booking import Booking, RideOccurrence
    from app.db.models.user import User


class SubscriptionPlan(TimestampMixin, Base):
    __tablename__ = "subscription_plans"
    __table_args__ = (
        CheckConstraint("price >= 0", name="nonnegative_plan_price"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="valid_plan_currency"),
        CheckConstraint("billing_cycle_count > 0", name="positive_billing_cycle_count"),
        CheckConstraint(
            "ride_allowance IS NULL OR ride_allowance >= 0", name="valid_ride_allowance"
        ),
        CheckConstraint("max_dependents >= 0", name="nonnegative_max_dependents"),
        CheckConstraint(
            "NOT is_family_plan OR max_dependents > 0", name="family_plan_has_dependents"
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(String(500))
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    billing_cycle: Mapped[BillingCycle] = mapped_column(
        enum_type(BillingCycle, "billing_cycle"), nullable=False
    )
    billing_cycle_count: Mapped[int] = mapped_column(nullable=False, default=1)
    ride_allowance: Mapped[int | None] = mapped_column(Integer)
    is_family_plan: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    max_dependents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    shared_ride_allowance: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    benefits: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_active: Mapped[bool] = mapped_column(nullable=False, default=True)

    subscriptions: Mapped[list["Subscription"]] = relationship(
        back_populates="plan", foreign_keys="Subscription.plan_id"
    )


class Subscription(TimestampMixin, Base):
    __tablename__ = "subscriptions"
    __table_args__ = (
        CheckConstraint(
            "current_period_end > current_period_start", name="positive_subscription_period"
        ),
        CheckConstraint(
            "cancelled_at IS NULL OR cancelled_at >= started_at", name="valid_cancellation_time"
        ),
        Index("ix_subscriptions_user_status", "user_id", "status"),
        Index("ix_subscriptions_renewal", "status", "next_renewal_at"),
        CheckConstraint("price_snapshot >= 0", name="nonnegative_subscription_price_snapshot"),
        CheckConstraint(
            "billing_cycle_count_snapshot > 0", name="positive_subscription_cycle_snapshot"
        ),
        CheckConstraint(
            "ride_allowance_snapshot IS NULL OR ride_allowance_snapshot >= 0",
            name="valid_subscription_allowance_snapshot",
        ),
        CheckConstraint("retry_count >= 0", name="nonnegative_subscription_retry_count"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    plan_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("subscription_plans.id", ondelete="RESTRICT"), nullable=False
    )
    pending_plan_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("subscription_plans.id", ondelete="RESTRICT")
    )
    status: Mapped[SubscriptionStatus] = mapped_column(
        enum_type(SubscriptionStatus, "subscription_status"),
        nullable=False,
        default=SubscriptionStatus.TRIALING,
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    current_period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    current_period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    next_renewal_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_at_period_end: Mapped[bool] = mapped_column(nullable=False, default=False)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancellation_effective_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    grace_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    price_snapshot: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    currency_snapshot: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    billing_cycle_snapshot: Mapped[BillingCycle] = mapped_column(
        enum_type(BillingCycle, "billing_cycle"), nullable=False, default=BillingCycle.MONTHLY
    )
    billing_cycle_count_snapshot: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    ride_allowance_snapshot: Mapped[int | None] = mapped_column(Integer)
    family_enabled_snapshot: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    max_dependents_snapshot: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    shared_ride_allowance_snapshot: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )
    pending_price_snapshot: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    pending_currency_snapshot: Mapped[str | None] = mapped_column(String(3))
    pending_billing_cycle_snapshot: Mapped[BillingCycle | None] = mapped_column(
        enum_type(BillingCycle, "billing_cycle")
    )
    pending_billing_cycle_count_snapshot: Mapped[int | None] = mapped_column(Integer)
    pending_ride_allowance_snapshot: Mapped[int | None] = mapped_column(Integer)
    pending_family_enabled_snapshot: Mapped[bool | None] = mapped_column(Boolean)
    pending_max_dependents_snapshot: Mapped[int | None] = mapped_column(Integer)
    pending_shared_ride_allowance_snapshot: Mapped[bool | None] = mapped_column(Boolean)

    user: Mapped["User"] = relationship(back_populates="subscriptions")
    plan: Mapped[SubscriptionPlan] = relationship(
        back_populates="subscriptions", foreign_keys=[plan_id]
    )
    pending_plan: Mapped[SubscriptionPlan | None] = relationship(foreign_keys=[pending_plan_id])
    invoices: Mapped[list["Invoice"]] = relationship(back_populates="subscription")
    members: Mapped[list["SubscriptionMember"]] = relationship(
        back_populates="subscription", cascade="all, delete-orphan"
    )
    usage_records: Mapped[list["SubscriptionUsage"]] = relationship(back_populates="subscription")


class Invoice(TimestampMixin, Base):
    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint("subtotal >= 0", name="nonnegative_subtotal"),
        CheckConstraint("tax_amount >= 0", name="nonnegative_tax"),
        CheckConstraint("total_amount >= 0", name="nonnegative_total"),
        CheckConstraint(
            "total_amount = subtotal + tax_amount", name="invoice_total_matches_components"
        ),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="valid_invoice_currency"),
        Index("ix_invoices_subscription_issue_date", "subscription_id", "issued_at"),
        Index("ix_invoices_status_due", "status", "due_at"),
        Index(
            "uq_invoice_subscription_period",
            "subscription_id",
            "period_start",
            "period_end",
            unique=True,
        ),
        CheckConstraint(
            "period_end IS NULL OR period_start IS NULL OR period_end > period_start",
            name="valid_invoice_period",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    subscription_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("subscriptions.id", ondelete="RESTRICT"), nullable=False
    )
    invoice_number: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    status: Mapped[InvoiceStatus] = mapped_column(
        enum_type(InvoiceStatus, "invoice_status"), nullable=False, default=InvoiceStatus.DRAFT
    )
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    period_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    line_items: Mapped[list[dict[str, str]]] = mapped_column(JSONB, nullable=False, default=list)
    tax_details: Mapped[dict[str, str]] = mapped_column(JSONB, nullable=False, default=dict)

    subscription: Mapped[Subscription] = relationship(back_populates="invoices")
    payment_transactions: Mapped[list["PaymentTransaction"]] = relationship(
        back_populates="invoice"
    )


class PaymentTransaction(TimestampMixin, Base):
    __tablename__ = "payment_transactions"
    __table_args__ = (
        CheckConstraint("amount > 0", name="positive_transaction_amount"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="valid_transaction_currency"),
        CheckConstraint(
            "(transaction_type = 'charge' AND original_transaction_id IS NULL) OR "
            "(transaction_type = 'refund' AND original_transaction_id IS NOT NULL)",
            name="refund_requires_original_charge",
        ),
        CheckConstraint(
            "original_transaction_id IS NULL OR original_transaction_id <> id",
            name="transaction_not_own_refund",
        ),
        Index("ix_payment_transactions_invoice_status", "invoice_id", "status"),
        Index("ix_payment_transactions_original", "original_transaction_id"),
        CheckConstraint("attempt_number > 0", name="positive_payment_attempt"),
        Index(
            "uq_payment_transaction_idempotency_key",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
        Index(
            "uq_charge_attempt_number",
            "invoice_id",
            "attempt_number",
            unique=True,
            postgresql_where=text("transaction_type = 'charge'"),
        ),
        CheckConstraint(
            "failure_description IS NULL OR length(failure_description) <= 500",
            name="safe_payment_failure_length",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    invoice_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("invoices.id", ondelete="RESTRICT"), nullable=False
    )
    original_transaction_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("payment_transactions.id", ondelete="RESTRICT")
    )
    transaction_type: Mapped[TransactionType] = mapped_column(
        enum_type(TransactionType, "transaction_type"),
        nullable=False,
        default=TransactionType.CHARGE,
    )
    status: Mapped[PaymentStatus] = mapped_column(
        enum_type(PaymentStatus, "payment_status"), nullable=False, default=PaymentStatus.PENDING
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    provider_reference: Mapped[str | None] = mapped_column(String(160), unique=True)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    idempotency_key: Mapped[str | None] = mapped_column(String(128))
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    payment_method_category: Mapped[str | None] = mapped_column(String(32))
    failure_code: Mapped[str | None] = mapped_column(String(80))
    failure_description: Mapped[str | None] = mapped_column(String(500))
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    invoice: Mapped[Invoice] = relationship(back_populates="payment_transactions")
    original_transaction: Mapped["PaymentTransaction | None"] = relationship(
        remote_side="PaymentTransaction.id",
        foreign_keys=[original_transaction_id],
        back_populates="refund_transactions",
    )
    refund_transactions: Mapped[list["PaymentTransaction"]] = relationship(
        foreign_keys=[original_transaction_id], back_populates="original_transaction"
    )


class SubscriptionMember(TimestampMixin, Base):
    __tablename__ = "subscription_members"
    __table_args__ = (
        UniqueConstraint("subscription_id", "user_id", name="uq_subscription_member_user"),
        UniqueConstraint(
            "subscription_id", "passenger_profile_id", name="uq_subscription_member_profile"
        ),
        Index("ix_subscription_members_user", "user_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    subscription_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("subscriptions.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    passenger_profile_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("passenger_profiles.id", ondelete="RESTRICT"), nullable=False
    )
    caregiver_relationship_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("caregiver_relationships.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[RelationshipStatus] = mapped_column(
        enum_type(RelationshipStatus, "relationship_status"),
        nullable=False,
        default=RelationshipStatus.ACTIVE,
    )
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    subscription: Mapped[Subscription] = relationship(back_populates="members")
    user: Mapped["User"] = relationship(foreign_keys=[user_id])
    caregiver_relationship: Mapped["CaregiverRelationship"] = relationship()


class SubscriptionUsage(TimestampMixin, Base):
    __tablename__ = "subscription_usage"
    __table_args__ = (
        CheckConstraint(
            "(booking_id IS NULL) <> (ride_occurrence_id IS NULL)", name="one_usage_ride_target"
        ),
        CheckConstraint("units > 0", name="positive_usage_units"),
        CheckConstraint(
            "status IN ('reserved', 'finalized', 'released')", name="valid_usage_status"
        ),
        UniqueConstraint("booking_id", name="uq_subscription_usage_booking"),
        UniqueConstraint("ride_occurrence_id", name="uq_subscription_usage_occurrence"),
        Index("ix_subscription_usage_period", "subscription_id", "period_start", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    subscription_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("subscriptions.id", ondelete="RESTRICT"), nullable=False
    )
    booking_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("bookings.id", ondelete="RESTRICT")
    )
    ride_occurrence_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ride_occurrences.id", ondelete="RESTRICT")
    )
    member_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    units: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="reserved")
    reserved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    subscription: Mapped[Subscription] = relationship(back_populates="usage_records")
    booking: Mapped["Booking | None"] = relationship()
    ride_occurrence: Mapped["RideOccurrence | None"] = relationship()


class BillingAuditEvent(Base):
    __tablename__ = "billing_audit_events"
    __table_args__ = (
        Index("ix_billing_audit_subscription_created", "subscription_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    actor_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    subscription_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("subscriptions.id", ondelete="SET NULL")
    )
    invoice_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("invoices.id", ondelete="SET NULL")
    )
    transaction_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("payment_transactions.id", ondelete="SET NULL")
    )
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    details: Mapped[dict[str, str | int | bool | None]] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    actor: Mapped["User | None"] = relationship()
