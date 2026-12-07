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
    UniqueConstraint,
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
    from app.db.models.driver import DriverProfile
    from app.db.models.user import User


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
        UniqueConstraint("passenger_profile_id", "idempotency_key", name="uq_emergency_incident_idempotency"),
        Index("ix_emergency_incidents_passenger_occurred", "passenger_profile_id", "occurred_at"),
        Index("ix_emergency_incidents_status_occurred", "status", "occurred_at"),
        Index("ix_emergency_incidents_booking", "booking_id"),
        Index("ix_emergency_incidents_ride_occurrence", "ride_occurrence_id"),
        Index("idx_emergency_incidents_location", "location", postgresql_using="gist"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    incident_reference: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, default=lambda: f"SOS-{uuid4().hex[:12].upper()}")
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False, default=lambda: str(uuid4()))
    passenger_profile_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("passenger_profiles.id", ondelete="RESTRICT"), nullable=False
    )
    booking_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("bookings.id", ondelete="SET NULL")
    )
    ride_occurrence_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ride_occurrences.id", ondelete="SET NULL")
    )
    driver_profile_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("driver_profiles.id", ondelete="SET NULL")
    )
    status: Mapped[EmergencyStatus] = mapped_column(
        enum_type(EmergencyStatus, "emergency_status"), nullable=False, default=EmergencyStatus.ACTIVE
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
    driver_profile: Mapped["DriverProfile | None"] = relationship()
    status_history: Mapped[list["EmergencyIncidentStatusEvent"]] = relationship(
        back_populates="incident", cascade="all, delete-orphan", order_by="EmergencyIncidentStatusEvent.created_at"
    )


class EmergencyIncidentStatusEvent(Base):
    __tablename__ = "emergency_incident_status_events"
    __table_args__ = (Index("ix_emergency_incident_status_events_incident_created", "incident_id", "created_at"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    incident_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("emergency_incidents.id", ondelete="CASCADE"), nullable=False
    )
    previous_status: Mapped[EmergencyStatus | None] = mapped_column(enum_type(EmergencyStatus, "emergency_status"))
    status: Mapped[EmergencyStatus] = mapped_column(enum_type(EmergencyStatus, "emergency_status"), nullable=False)
    actor_user_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    reason: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    incident: Mapped[EmergencyIncident] = relationship(back_populates="status_history")
    actor: Mapped["User | None"] = relationship()
