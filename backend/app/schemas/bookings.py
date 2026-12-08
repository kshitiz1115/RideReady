from datetime import date, datetime, time
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.db.models.enums import (
    BookingStatus,
    RecurrenceFrequency,
    RecurringBookingStatus,
    RideOccurrenceStatus,
)


class Coordinates(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class BookingWrite(BaseModel):
    pickup_label: str = Field(min_length=1, max_length=240)
    pickup: Coordinates
    dropoff_label: str = Field(min_length=1, max_length=240)
    dropoff: Coordinates
    scheduled_at: datetime
    passenger_count: int = Field(default=1, ge=1, le=12)
    accessibility_requirements: list[dict[str, Any]] = Field(default_factory=list)
    special_assistance_instructions: str | None = Field(default=None, max_length=1000)
    notes: str | None = Field(default=None, max_length=1000)
    subscription_id: UUID | None = None

    @field_validator("scheduled_at")
    @classmethod
    def aware_datetime(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("scheduled_at must include a timezone")
        return value


class RecurringBookingWrite(BaseModel):
    frequency: RecurrenceFrequency
    interval_count: int = Field(default=1, ge=1, le=52)
    weekdays: list[int] | None = None
    custom_rule: dict[str, Any] | None = None
    starts_on: date
    ends_on: date | None = None
    local_time: time
    timezone_name: str = Field(min_length=1, max_length=64)
    pickup_label: str = Field(min_length=1, max_length=240)
    pickup: Coordinates
    dropoff_label: str = Field(min_length=1, max_length=240)
    dropoff: Coordinates
    passenger_count: int = Field(default=1, ge=1, le=12)
    accessibility_requirements: list[dict[str, Any]] = Field(default_factory=list)
    special_assistance_instructions: str | None = Field(default=None, max_length=1000)
    cancellation_cutoff_minutes: int = Field(default=0, ge=0, le=10080)
    subscription_id: UUID | None = None

    @model_validator(mode="after")
    def recurrence_shape(self):
        if self.ends_on and self.ends_on < self.starts_on:
            raise ValueError("ends_on must not precede starts_on")
        if self.frequency is RecurrenceFrequency.WEEKLY:
            if not self.weekdays or any(day not in range(7) for day in self.weekdays):
                raise ValueError("weekly schedules require weekdays numbered 0 (Monday) through 6")
            if len(set(self.weekdays)) != len(self.weekdays):
                raise ValueError("weekdays must be unique")
        elif self.weekdays:
            raise ValueError("weekdays are only valid for weekly schedules")
        if self.frequency is RecurrenceFrequency.CUSTOM:
            validate_custom_rule(self.custom_rule)
        elif self.custom_rule is not None:
            raise ValueError("custom_rule is only valid for custom recurrence")
        return self


def validate_custom_rule(rule: dict[str, Any] | None) -> None:
    if not rule or rule.get("unit") not in {"day", "week", "month"}:
        raise ValueError("custom_rule requires unit day, week, or month")
    if not isinstance(rule.get("interval"), int) or not 1 <= rule["interval"] <= 52:
        raise ValueError("custom_rule interval must be between 1 and 52")
    if rule["unit"] == "week" and (
        not rule.get("weekdays") or any(d not in range(7) for d in rule["weekdays"])
    ):
        raise ValueError("weekly custom rules require weekdays numbered 0 through 6")
    if rule["unit"] == "month" and not 1 <= rule.get("day_of_month", 0) <= 31:
        raise ValueError("monthly custom rules require day_of_month between 1 and 31")


class BookingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    status: BookingStatus
    scheduled_at: datetime
    pickup_label: str
    pickup: Coordinates
    dropoff_label: str
    dropoff: Coordinates
    passenger_count: int
    accessibility_requirements: list[dict[str, Any]]
    special_assistance_instructions: str | None
    notes: str | None
    cancellation_reason: str | None
    subscription_id: UUID | None = None
    created_by_user_id: UUID | None = None


class CancelWrite(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


class RecurringBookingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    frequency: RecurrenceFrequency
    interval_count: int
    weekdays: list[int] | None
    custom_rule: dict[str, Any] | None
    starts_on: date
    ends_on: date | None
    local_time: time
    timezone_name: str
    status: RecurringBookingStatus
    pickup_label: str
    dropoff_label: str
    passenger_count: int
    subscription_id: UUID | None = None
    created_by_user_id: UUID | None = None


class OccurrenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    scheduled_at: datetime
    status: RideOccurrenceStatus
    cancelled_at: datetime | None
    cancellation_reason: str | None
