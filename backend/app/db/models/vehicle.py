from datetime import date
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Table,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.models.common import TimestampMixin
from app.db.models.enums import VehicleCapabilityCode, VerificationStatus, enum_type

if TYPE_CHECKING:
    from app.db.models.assignment import RideAssignment
    from app.db.models.booking import Booking, RideOccurrence
    from app.db.models.driver import DriverProfile

vehicle_capability_links = Table(
    "vehicle_capability_links",
    Base.metadata,
    Column("vehicle_id", Uuid(as_uuid=True), ForeignKey("vehicles.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "capability_id",
        Uuid(as_uuid=True),
        ForeignKey("vehicle_capabilities.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)
Index("ix_vehicle_capability_links_capability", vehicle_capability_links.c.capability_id)


class Vehicle(TimestampMixin, Base):
    __tablename__ = "vehicles"
    __table_args__ = (
        UniqueConstraint("registration_region", "registration_number", name="uq_vehicle_registration_jurisdiction"),
        CheckConstraint("seating_capacity > 0", name="positive_seating_capacity"),
        CheckConstraint("wheelchair_spaces >= 0", name="nonnegative_wheelchair_spaces"),
        CheckConstraint("wheelchair_spaces <= seating_capacity", name="wheelchair_spaces_within_capacity"),
        Index("ix_vehicles_wheelchair_accessible", "wheelchair_accessible"),
        Index("ix_vehicles_driver_profile", "driver_profile_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    registration_number: Mapped[str] = mapped_column(String(32), nullable=False)
    registration_region: Mapped[str] = mapped_column(String(8), nullable=False)
    make: Mapped[str] = mapped_column(String(80), nullable=False)
    model: Mapped[str] = mapped_column(String(80), nullable=False)
    model_year: Mapped[int | None] = mapped_column(SmallInteger)
    seating_capacity: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    wheelchair_accessible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    wheelchair_spaces: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    driver_profile_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("driver_profiles.id", ondelete="SET NULL"))
    colour: Mapped[str | None] = mapped_column(String(40))
    category: Mapped[str | None] = mapped_column(String(40))
    insurance_expiry: Mapped[date | None] = mapped_column(Date)
    registration_details: Mapped[str | None] = mapped_column(String(300))
    verification_status: Mapped[VerificationStatus] = mapped_column(
        enum_type(VerificationStatus, "vehicle_verification_status"), nullable=False, default=VerificationStatus.NOT_SUBMITTED
    )
    review_feedback: Mapped[str | None] = mapped_column(String(1000))

    driver_profile: Mapped["DriverProfile | None"] = relationship(back_populates="vehicles")

    capabilities: Mapped[list["VehicleCapability"]] = relationship(
        secondary=vehicle_capability_links, back_populates="vehicles", lazy="selectin"
    )
    bookings: Mapped[list["Booking"]] = relationship(back_populates="vehicle")
    ride_occurrences: Mapped[list["RideOccurrence"]] = relationship(back_populates="vehicle")
    assignments: Mapped[list["RideAssignment"]] = relationship(back_populates="vehicle")


class VehicleCapability(TimestampMixin, Base):
    __tablename__ = "vehicle_capabilities"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    code: Mapped[VehicleCapabilityCode] = mapped_column(
        enum_type(VehicleCapabilityCode, "vehicle_capability_code"), nullable=False, unique=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500))

    vehicles: Mapped[list[Vehicle]] = relationship(
        secondary=vehicle_capability_links, back_populates="capabilities"
    )
