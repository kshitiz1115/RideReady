from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from geoalchemy2 import Geography
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.models.common import TimestampMixin
from app.db.models.enums import EmergencyStatus, enum_type

if TYPE_CHECKING:
    from app.db.models.accessibility import PassengerProfile
    from app.db.models.booking import Booking, RideOccurrence


class TrustedContact(TimestampMixin, Base):
    __tablename__ = "trusted_contacts"
    __table_args__ = (
        CheckConstraint("priority > 0", name="positive_contact_priority"),
        Index("ix_trusted_contacts_passenger_priority", "passenger_profile_id", "priority"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    passenger_profile_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("passenger_profiles.id", ondelete="CASCADE"), nullable=False
    )
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    phone_number: Mapped[str] = mapped_column(String(16), nullable=False)
    email: Mapped[str | None] = mapped_column(String(320))
    relationship_label: Mapped[str | None] = mapped_column(String(80))
    priority: Mapped[int] = mapped_column(nullable=False, default=1)
    notify_on_emergency: Mapped[bool] = mapped_column(nullable=False, default=True)

    passenger_profile: Mapped["PassengerProfile"] = relationship(back_populates="trusted_contacts")


class EmergencyIncident(TimestampMixin, Base):
    __tablename__ = "emergency_incidents"
    __table_args__ = (
        CheckConstraint(
            "booking_id IS NULL OR ride_occurrence_id IS NULL",
            name="incident_has_at_most_one_ride_reference",
        ),
        CheckConstraint("resolved_at IS NULL OR resolved_at >= occurred_at", name="resolution_after_occurrence"),
        Index("ix_emergency_incidents_passenger_occurred", "passenger_profile_id", "occurred_at"),
        Index("ix_emergency_incidents_status_occurred", "status", "occurred_at"),
        Index("ix_emergency_incidents_booking", "booking_id"),
        Index("ix_emergency_incidents_ride_occurrence", "ride_occurrence_id"),
        Index("idx_emergency_incidents_location", "location", postgresql_using="gist"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    passenger_profile_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("passenger_profiles.id", ondelete="RESTRICT"), nullable=False
    )
    booking_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("bookings.id", ondelete="SET NULL")
    )
    ride_occurrence_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ride_occurrences.id", ondelete="SET NULL")
    )
    status: Mapped[EmergencyStatus] = mapped_column(
        enum_type(EmergencyStatus, "emergency_status"), nullable=False, default=EmergencyStatus.OPEN
    )
    summary: Mapped[str] = mapped_column(String(240), nullable=False)
    details: Mapped[str | None] = mapped_column(Text)
    location: Mapped[object | None] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=False)
    )
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    passenger_profile: Mapped["PassengerProfile"] = relationship(back_populates="emergency_incidents")
    booking: Mapped["Booking | None"] = relationship(back_populates="emergency_incidents")
    ride_occurrence: Mapped["RideOccurrence | None"] = relationship(back_populates="emergency_incidents")
