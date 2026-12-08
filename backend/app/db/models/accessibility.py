from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.models.common import TimestampMixin
from app.db.models.enums import (
    AccessibilityNeed,
    AssistancePreference,
    CaregiverPermission,
    InterfaceMode,
    MobilityDevice,
    RelationshipStatus,
    enum_type,
)

if TYPE_CHECKING:
    from app.db.models.booking import Booking, RecurringBooking
    from app.db.models.safety import EmergencyIncident, TrustedContact
    from app.db.models.user import User


class PassengerProfile(TimestampMixin, Base):
    __tablename__ = "passenger_profiles"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    assistance_preference: Mapped[AssistancePreference] = mapped_column(
        enum_type(AssistancePreference, "assistance_preference"),
        nullable=False,
        default=AssistancePreference.INDEPENDENT,
    )
    assistance_instructions: Mapped[str | None] = mapped_column(Text)
    interface_mode: Mapped[InterfaceMode] = mapped_column(
        enum_type(InterfaceMode, "interface_mode"),
        nullable=False,
        default=InterfaceMode.STANDARD,
        server_default="standard",
    )

    user: Mapped["User"] = relationship(back_populates="passenger_profile")
    accessibility_requirements: Mapped[list["AccessibilityRequirement"]] = relationship(
        back_populates="passenger_profile", cascade="all, delete-orphan", passive_deletes=True
    )
    caregiver_relationships: Mapped[list["CaregiverRelationship"]] = relationship(
        back_populates="passenger_profile", cascade="all, delete-orphan", passive_deletes=True
    )
    bookings: Mapped[list["Booking"]] = relationship(back_populates="passenger_profile")
    recurring_bookings: Mapped[list["RecurringBooking"]] = relationship(back_populates="passenger_profile")
    trusted_contacts: Mapped[list["TrustedContact"]] = relationship(
        back_populates="passenger_profile", cascade="all, delete-orphan", passive_deletes=True
    )
    emergency_incidents: Mapped[list["EmergencyIncident"]] = relationship(back_populates="passenger_profile")


class AccessibilityRequirement(TimestampMixin, Base):
    __tablename__ = "accessibility_requirements"
    __table_args__ = (
        UniqueConstraint("passenger_profile_id", "need", name="uq_accessibility_profile_need"),
        CheckConstraint(
            "NOT requires_wheelchair_access OR mobility_device IS NOT NULL",
            name="wheelchair_requires_device_detail",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    passenger_profile_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("passenger_profiles.id", ondelete="CASCADE"), nullable=False
    )
    need: Mapped[AccessibilityNeed] = mapped_column(enum_type(AccessibilityNeed, "accessibility_need"), nullable=False)
    mobility_device: Mapped[MobilityDevice | None] = mapped_column(
        enum_type(MobilityDevice, "mobility_device")
    )
    requires_wheelchair_access: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    requires_ramp: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    requires_lift: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    requires_transfer_assistance: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[str | None] = mapped_column(String(500))
    required_qualifications: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )

    passenger_profile: Mapped[PassengerProfile] = relationship(back_populates="accessibility_requirements")


class CaregiverRelationship(TimestampMixin, Base):
    __tablename__ = "caregiver_relationships"
    __table_args__ = (
        UniqueConstraint(
            "passenger_profile_id", "caregiver_user_id", name="uq_caregiver_relationship_passenger_user"
        ),
        Index("ix_caregiver_relationships_caregiver", "caregiver_user_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    passenger_profile_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("passenger_profiles.id", ondelete="CASCADE"), nullable=False
    )
    caregiver_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    permission_level: Mapped[CaregiverPermission] = mapped_column(
        enum_type(CaregiverPermission, "caregiver_permission"),
        nullable=False,
        default=CaregiverPermission.VIEW_ONLY,
    )
    status: Mapped[RelationshipStatus] = mapped_column(
        enum_type(RelationshipStatus, "relationship_status"),
        nullable=False,
        default=RelationshipStatus.PENDING,
    )

    passenger_profile: Mapped[PassengerProfile] = relationship(back_populates="caregiver_relationships")
    caregiver: Mapped["User"] = relationship(back_populates="caregiver_relationships")
