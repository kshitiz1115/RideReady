from datetime import date, datetime, time
from decimal import Decimal
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from geoalchemy2 import Geography
from sqlalchemy import (
    ARRAY,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Time,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.models.common import TimestampMixin
from app.db.models.enums import (
    BookingStatus,
    RecurrenceFrequency,
    RecurringBookingStatus,
    RideOccurrenceStatus,
    enum_type,
)

if TYPE_CHECKING:
    from app.db.models.accessibility import PassengerProfile
    from app.db.models.assignment import RideAssignment
    from app.db.models.billing import Subscription
    from app.db.models.driver import DriverProfile
    from app.db.models.safety import EmergencyIncident
    from app.db.models.vehicle import Vehicle


class Booking(TimestampMixin, Base):
    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint("fare_amount IS NULL OR fare_amount >= 0", name="nonnegative_fare"),
        CheckConstraint("fare_currency ~ '^[A-Z]{3}$'", name="valid_fare_currency"),
        CheckConstraint("passenger_count BETWEEN 1 AND 12", name="valid_passenger_count"),
        Index("ix_bookings_passenger_scheduled", "passenger_profile_id", "scheduled_at"),
        Index("ix_bookings_driver_scheduled", "driver_profile_id", "scheduled_at"),
        Index("ix_bookings_status_scheduled", "status", "scheduled_at"),
        Index("ix_bookings_created_by", "created_by_user_id"),
        Index("idx_bookings_pickup_location", "pickup_location", postgresql_using="gist"),
        Index("idx_bookings_dropoff_location", "dropoff_location", postgresql_using="gist"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    passenger_profile_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("passenger_profiles.id", ondelete="RESTRICT"), nullable=False
    )
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    subscription_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("subscriptions.id", ondelete="RESTRICT")
    )
    driver_profile_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("driver_profiles.id", ondelete="SET NULL")
    )
    vehicle_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("vehicles.id", ondelete="SET NULL")
    )
    status: Mapped[BookingStatus] = mapped_column(
        enum_type(BookingStatus, "booking_status"), nullable=False, default=BookingStatus.REQUESTED
    )
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    pickup_label: Mapped[str] = mapped_column(String(240), nullable=False)
    pickup_location: Mapped[Any] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=False), nullable=False
    )
    dropoff_label: Mapped[str] = mapped_column(String(240), nullable=False)
    dropoff_location: Mapped[Any] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=False), nullable=False
    )
    fare_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    fare_currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    passenger_count: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    accessibility_requirements: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    special_assistance_instructions: Mapped[str | None] = mapped_column(String(1000))
    passenger_notes: Mapped[str | None] = mapped_column(String(1000))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancellation_reason: Mapped[str | None] = mapped_column(String(500))

    passenger_profile: Mapped["PassengerProfile"] = relationship(back_populates="bookings")
    subscription: Mapped["Subscription | None"] = relationship()
    driver_profile: Mapped["DriverProfile | None"] = relationship(back_populates="bookings")
    vehicle: Mapped["Vehicle | None"] = relationship(back_populates="bookings")
    emergency_incidents: Mapped[list["EmergencyIncident"]] = relationship(back_populates="booking")
    assignments: Mapped[list["RideAssignment"]] = relationship(back_populates="booking")


class RecurringBooking(TimestampMixin, Base):
    __tablename__ = "recurring_bookings"
    __table_args__ = (
        CheckConstraint("interval_count > 0", name="positive_interval_count"),
        CheckConstraint("ends_on IS NULL OR ends_on >= starts_on", name="valid_recurrence_date_range"),
        CheckConstraint("cancellation_cutoff_minutes >= 0", name="nonnegative_cancellation_cutoff"),
        CheckConstraint("passenger_count BETWEEN 1 AND 12", name="valid_passenger_count"),
        CheckConstraint(
            "weekdays IS NULL OR (0 <= ALL(weekdays) AND 6 >= ALL(weekdays))",
            name="weekdays_in_range",
        ),
        CheckConstraint(
            "(frequency = 'daily' AND weekdays IS NULL AND custom_rule IS NULL) OR "
            "(frequency = 'weekly' AND weekdays IS NOT NULL AND cardinality(weekdays) > 0 "
            "AND custom_rule IS NULL) OR "
            "(frequency = 'monthly' AND weekdays IS NULL AND custom_rule IS NULL) OR "
            "(frequency = 'custom' AND custom_rule IS NOT NULL AND weekdays IS NULL)",
            name="frequency_has_matching_schedule_config",
        ),
        CheckConstraint(
            "custom_rule IS NULL OR jsonb_typeof(custom_rule) = 'object'",
            name="custom_rule_is_object",
        ),
        CheckConstraint("fare_amount IS NULL OR fare_amount >= 0", name="nonnegative_fare"),
        CheckConstraint("fare_currency ~ '^[A-Z]{3}$'", name="valid_fare_currency"),
        Index("ix_recurring_bookings_passenger_status", "passenger_profile_id", "status"),
        Index("ix_recurring_bookings_created_by", "created_by_user_id"),
        Index("idx_recurring_bookings_pickup_location", "pickup_location", postgresql_using="gist"),
        Index("idx_recurring_bookings_dropoff_location", "dropoff_location", postgresql_using="gist"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    passenger_profile_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("passenger_profiles.id", ondelete="RESTRICT"), nullable=False
    )
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    subscription_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("subscriptions.id", ondelete="RESTRICT")
    )
    frequency: Mapped[RecurrenceFrequency] = mapped_column(
        enum_type(RecurrenceFrequency, "recurrence_frequency"), nullable=False
    )
    interval_count: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    weekdays: Mapped[list[int] | None] = mapped_column(ARRAY(SmallInteger))
    custom_rule: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    ends_on: Mapped[date | None] = mapped_column(Date)
    local_time: Mapped[time] = mapped_column(Time(timezone=False), nullable=False)
    timezone_name: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[RecurringBookingStatus] = mapped_column(
        enum_type(RecurringBookingStatus, "recurring_booking_status"),
        nullable=False,
        default=RecurringBookingStatus.ACTIVE,
    )
    pickup_label: Mapped[str] = mapped_column(String(240), nullable=False)
    pickup_location: Mapped[Any] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=False), nullable=False
    )
    dropoff_label: Mapped[str] = mapped_column(String(240), nullable=False)
    dropoff_location: Mapped[Any] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=False), nullable=False
    )
    fare_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    fare_currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    passenger_count: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    accessibility_requirements: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    special_assistance_instructions: Mapped[str | None] = mapped_column(String(1000))
    cancellation_cutoff_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cancel_future_occurrences: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    passenger_profile: Mapped["PassengerProfile"] = relationship(back_populates="recurring_bookings")
    subscription: Mapped["Subscription | None"] = relationship()
    occurrences: Mapped[list["RideOccurrence"]] = relationship(
        back_populates="recurring_booking", passive_deletes=True
    )


class RideOccurrence(TimestampMixin, Base):
    __tablename__ = "ride_occurrences"
    __table_args__ = (
        UniqueConstraint("recurring_booking_id", "scheduled_at", name="uq_occurrence_schedule_instance"),
        CheckConstraint(
            "status != 'picked_up' OR pickup_confirmed_at IS NOT NULL",
            name="picked_up_requires_confirmation",
        ),
        CheckConstraint(
            "status != 'completed' OR completed_at IS NOT NULL",
            name="completed_requires_timestamp",
        ),
        CheckConstraint(
            "completed_at IS NULL OR pickup_confirmed_at IS NULL OR completed_at >= pickup_confirmed_at",
            name="completion_after_pickup",
        ),
        Index("ix_ride_occurrences_driver_scheduled", "driver_profile_id", "scheduled_at"),
        Index("ix_ride_occurrences_vehicle_scheduled", "vehicle_id", "scheduled_at"),
        Index("ix_ride_occurrences_status_scheduled", "status", "scheduled_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    recurring_booking_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("recurring_bookings.id", ondelete="RESTRICT"), nullable=False
    )
    driver_profile_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("driver_profiles.id", ondelete="SET NULL")
    )
    vehicle_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("vehicles.id", ondelete="SET NULL")
    )
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[RideOccurrenceStatus] = mapped_column(
        enum_type(RideOccurrenceStatus, "ride_occurrence_status"),
        nullable=False,
        default=RideOccurrenceStatus.SCHEDULED,
    )
    pickup_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancellation_reason: Mapped[str | None] = mapped_column(String(500))

    recurring_booking: Mapped[RecurringBooking] = relationship(back_populates="occurrences")
    driver_profile: Mapped["DriverProfile | None"] = relationship(back_populates="ride_occurrences")
    vehicle: Mapped["Vehicle | None"] = relationship(back_populates="ride_occurrences")
    emergency_incidents: Mapped[list["EmergencyIncident"]] = relationship(back_populates="ride_occurrence")
    assignments: Mapped[list["RideAssignment"]] = relationship(back_populates="ride_occurrence")
