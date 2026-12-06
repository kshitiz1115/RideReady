from datetime import datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Index, String, Uuid, func, text
from sqlalchemy.dialects.postgresql import JSONB, ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.models.common import TimestampMixin
from app.db.models.enums import AssignmentStatus, enum_type

if TYPE_CHECKING:
    from app.db.models.booking import Booking, RideOccurrence
    from app.db.models.driver import DriverProfile
    from app.db.models.user import User
    from app.db.models.vehicle import Vehicle


class RideAssignment(TimestampMixin, Base):
    """Immutable assignment lifecycle events; active offers reserve a driver and vehicle."""

    __tablename__ = "ride_assignments"
    __table_args__ = (
        CheckConstraint("(booking_id IS NULL) <> (ride_occurrence_id IS NULL)", name="one_ride_target"),
        CheckConstraint("ends_at > starts_at", name="valid_assignment_interval"),
        CheckConstraint("status <> 'rejected' OR rejection_reason IS NOT NULL", name="rejection_has_reason"),
        CheckConstraint("status <> 'offered' OR offer_expires_at IS NOT NULL", name="offer_requires_expiry"),
        ExcludeConstraint(
            ("driver_profile_id", "="),
            (func.tstzrange(text("starts_at"), text("ends_at"), "[)"), "&&"),
            using="gist",
            where=text("status IN ('offered', 'accepted')"),
            name="excl_active_driver_assignment_overlap",
        ),
        ExcludeConstraint(
            ("vehicle_id", "="),
            (func.tstzrange(text("starts_at"), text("ends_at"), "[)"), "&&"),
            using="gist",
            where=text("status IN ('offered', 'accepted')"),
            name="excl_active_vehicle_assignment_overlap",
        ),
        Index("uq_ride_assignment_accepted_booking", "booking_id", unique=True,
              postgresql_where=text("booking_id IS NOT NULL AND status = 'accepted'")),
        Index("uq_ride_assignment_accepted_occurrence", "ride_occurrence_id", unique=True,
              postgresql_where=text("ride_occurrence_id IS NOT NULL AND status = 'accepted'")),
        Index("uq_ride_assignment_open_offer_booking", "booking_id", unique=True,
              postgresql_where=text("booking_id IS NOT NULL AND status = 'offered'")),
        Index("uq_ride_assignment_open_offer_occurrence", "ride_occurrence_id", unique=True,
              postgresql_where=text("ride_occurrence_id IS NOT NULL AND status = 'offered'")),
        Index("ix_ride_assignments_driver_status_expiry", "driver_profile_id", "status", "offer_expires_at"),
        Index("ix_ride_assignments_booking_created", "booking_id", "created_at"),
        Index("ix_ride_assignments_occurrence_created", "ride_occurrence_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    booking_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("bookings.id", ondelete="RESTRICT"))
    ride_occurrence_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("ride_occurrences.id", ondelete="RESTRICT"))
    driver_profile_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("driver_profiles.id", ondelete="RESTRICT"), nullable=False)
    vehicle_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("vehicles.id", ondelete="RESTRICT"), nullable=False)
    status: Mapped[AssignmentStatus] = mapped_column(enum_type(AssignmentStatus, "assignment_status"), nullable=False, default=AssignmentStatus.OFFERED)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    offer_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[str | None] = mapped_column(String(500))
    cancellation_reason: Mapped[str | None] = mapped_column(String(500))
    created_by_user_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    accepted_by_user_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    score: Mapped[float | None] = mapped_column(Float)
    ranking_breakdown: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)

    booking: Mapped["Booking | None"] = relationship(back_populates="assignments")
    ride_occurrence: Mapped["RideOccurrence | None"] = relationship(back_populates="assignments")
    driver_profile: Mapped["DriverProfile"] = relationship(back_populates="assignments")
    vehicle: Mapped["Vehicle"] = relationship(back_populates="assignments")
    status_history: Mapped[list["AssignmentStatusEvent"]] = relationship(
        back_populates="assignment",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="AssignmentStatusEvent.created_at, AssignmentStatusEvent.id",
    )


class AssignmentStatusEvent(Base):
    """Append-only audit of an assignment state change."""

    __tablename__ = "assignment_status_events"
    __table_args__ = (Index("ix_assignment_status_events_assignment_created", "assignment_id", "created_at"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    assignment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ride_assignments.id", ondelete="CASCADE"), nullable=False
    )
    previous_status: Mapped[AssignmentStatus | None] = mapped_column(
        enum_type(AssignmentStatus, "assignment_status"), nullable=True
    )
    status: Mapped[AssignmentStatus] = mapped_column(
        enum_type(AssignmentStatus, "assignment_status"), nullable=False
    )
    actor_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    reason: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    assignment: Mapped["RideAssignment"] = relationship(back_populates="status_history")
    actor: Mapped["User | None"] = relationship()
