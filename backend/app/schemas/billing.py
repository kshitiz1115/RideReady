from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.db.models.enums import BillingCycle, InvoiceStatus, PaymentStatus, SubscriptionStatus


class PlanWrite(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    price: Decimal = Field(ge=Decimal("0.00"), max_digits=12, decimal_places=2)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    billing_cycle: BillingCycle
    billing_cycle_count: int = Field(default=1, ge=1, le=52)
    ride_allowance: int | None = Field(default=None, ge=0)
    is_family_plan: bool = False
    max_dependents: int = Field(default=0, ge=0, le=100)
    shared_ride_allowance: bool = True
    benefits: list[str] = Field(default_factory=list, max_length=30)
    is_active: bool = True

    @field_validator("currency")
    @classmethod
    def uppercase_currency(cls, value: str) -> str:
        value = value.upper()
        if not value.isalpha():
            raise ValueError("Currency must be a three-letter ISO-style code.")
        return value

    @field_validator("benefits")
    @classmethod
    def clean_benefits(cls, values: list[str]) -> list[str]:
        cleaned = [value.strip() for value in values]
        if any(not value or len(value) > 160 for value in cleaned) or len(set(cleaned)) != len(
            cleaned
        ):
            raise ValueError("Benefits must be unique non-empty descriptions up to 160 characters.")
        return cleaned


class PlanPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    price: Decimal | None = Field(default=None, ge=Decimal("0.00"), max_digits=12, decimal_places=2)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    billing_cycle: BillingCycle | None = None
    billing_cycle_count: int | None = Field(default=None, ge=1, le=52)
    ride_allowance: int | None = Field(default=None, ge=0)
    is_family_plan: bool | None = None
    max_dependents: int | None = Field(default=None, ge=0, le=100)
    shared_ride_allowance: bool | None = None
    benefits: list[str] | None = Field(default=None, max_length=30)
    is_active: bool | None = None

    @field_validator("currency")
    @classmethod
    def uppercase_currency(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.upper()
        if not value.isalpha():
            raise ValueError("Currency must be a three-letter ISO-style code.")
        return value


class PlanRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    description: str | None
    price: Decimal
    currency: str
    billing_cycle: BillingCycle
    billing_cycle_count: int
    ride_allowance: int | None
    is_family_plan: bool
    max_dependents: int
    shared_ride_allowance: bool
    benefits: list[str]
    version: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


class SubscriptionCreate(BaseModel):
    plan_id: UUID


class SubscriptionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    user_id: UUID
    plan_id: UUID
    pending_plan_id: UUID | None
    status: SubscriptionStatus
    started_at: datetime
    current_period_start: datetime
    current_period_end: datetime
    next_renewal_at: datetime | None
    cancel_at_period_end: bool
    cancelled_at: datetime | None
    cancellation_effective_at: datetime | None
    paused_at: datetime | None
    resumed_at: datetime | None
    grace_until: datetime | None
    retry_count: int
    price_snapshot: Decimal
    currency_snapshot: str
    billing_cycle_snapshot: BillingCycle
    billing_cycle_count_snapshot: int
    ride_allowance_snapshot: int | None
    family_enabled_snapshot: bool
    max_dependents_snapshot: int
    shared_ride_allowance_snapshot: bool
    created_at: datetime
    updated_at: datetime


class SubscriptionTransitionWrite(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class SubscriptionCancelWrite(BaseModel):
    cancel_at_period_end: bool = True
    reason: str = Field(min_length=3, max_length=500)


class PlanChangeWrite(BaseModel):
    plan_id: UUID


class InvoiceLineItem(BaseModel):
    description: str = Field(min_length=1, max_length=200)
    quantity: int = Field(ge=1)
    unit_amount: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    amount: Decimal = Field(ge=0, max_digits=12, decimal_places=2)


class InvoiceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    subscription_id: UUID
    invoice_number: str
    status: InvoiceStatus
    subtotal: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    currency: str
    issued_at: datetime
    due_at: datetime | None
    paid_at: datetime | None
    period_start: datetime | None
    period_end: datetime | None
    line_items: list[dict[str, Any]]
    tax_details: dict[str, Any]
    created_at: datetime


class PaymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    invoice_id: UUID
    original_transaction_id: UUID | None
    transaction_type: str
    status: PaymentStatus
    amount: Decimal
    currency: str
    provider: str
    provider_reference: str | None
    processed_at: datetime | None
    attempt_number: int
    payment_method_category: str | None
    failure_code: str | None
    failure_description: str | None
    is_simulated: bool
    created_at: datetime


class FamilyMemberRead(BaseModel):
    id: UUID
    user_id: UUID
    passenger_profile_id: UUID
    status: str
    added_at: datetime
    removed_at: datetime | None


class FamilyMemberCreate(BaseModel):
    dependent_user_id: UUID


class UsageSummaryRead(BaseModel):
    subscription_id: UUID
    ride_allowance: int | None
    used: int
    reserved: int
    remaining: int | None
    shared: bool
    current_period_start: datetime
    current_period_end: datetime


class RefundWrite(BaseModel):
    amount: Decimal = Field(gt=Decimal("0.00"), max_digits=12, decimal_places=2)
    reason: str = Field(min_length=3, max_length=500)


class BillingAuditRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    actor_user_id: UUID | None
    subscription_id: UUID | None
    invoice_id: UUID | None
    transaction_id: UUID | None
    event_type: str
    details: dict[str, Any]
    created_at: datetime
