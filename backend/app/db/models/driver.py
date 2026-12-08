from datetime import date, datetime, time
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from geoalchemy2 import Geography
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.models.common import TimestampMixin
from app.db.models.enums import (
    BackgroundCheckStatus,
    QualificationType,
    VerificationDocumentType,
    VerificationStatus,
    enum_type,
)

if TYPE_CHECKING:
    from app.db.models.assignment import RideAssignment
    from app.db.models.booking import Booking, RideOccurrence
    from app.db.models.user import User
    from app.db.models.vehicle import Vehicle, VehicleCapability


class DriverProfile(TimestampMixin, Base):
    __tablename__ = "driver_profiles"
    __table_args__ = (
        UniqueConstraint("licence_issuing_country", "licence_number", name="uq_driver_licence_jurisdiction"),
        CheckConstraint("licence_expiry >= DATE '1900-01-01'", name="valid_licence_expiry_date"),
        CheckConstraint("years_experience IS NULL OR years_experience BETWEEN 0 AND 70", name="valid_driver_experience"),
        CheckConstraint("emergency_contact_phone IS NULL OR emergency_contact_phone ~ '^\\+[1-9][0-9]{7,14}$'", name="driver_emergency_phone_e164"),
        Index("ix_driver_profiles_verification_status", "verification_status"),
        Index("ix_driver_profiles_background_status", "background_status"),
        Index("ix_driver_profiles_location", "location", postgresql_using="gist"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    licence_number: Mapped[str] = mapped_column(String(80), nullable=False)
    legal_name: Mapped[str | None] = mapped_column(String(160))
    licence_issuing_country: Mapped[str] = mapped_column(String(2), nullable=False)
    licence_expiry: Mapped[date] = mapped_column(Date, nullable=False)
    address: Mapped[str | None] = mapped_column(String(500))
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    years_experience: Mapped[int | None] = mapped_column(SmallInteger)
    emergency_contact_name: Mapped[str | None] = mapped_column(String(160))
    emergency_contact_phone: Mapped[str | None] = mapped_column(String(16))
    review_feedback: Mapped[str | None] = mapped_column(Text)
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    unavailable_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verification_status: Mapped[VerificationStatus] = mapped_column(
        enum_type(VerificationStatus, "verification_status"),
        nullable=False,
        default=VerificationStatus.NOT_SUBMITTED,
    )
    background_status: Mapped[BackgroundCheckStatus] = mapped_column(
        enum_type(BackgroundCheckStatus, "background_check_status"),
        nullable=False,
        default=BackgroundCheckStatus.NOT_STARTED,
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    location: Mapped[object | None] = mapped_column(Geography(geometry_type="POINT", srid=4326, spatial_index=False))
    location_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    timezone_name: Mapped[str] = mapped_column(String(64), nullable=False, default="UTC", server_default="UTC")

    user: Mapped["User"] = relationship(back_populates="driver_profile")
    verification_documents: Mapped[list["DriverVerificationDocument"]] = relationship(
        back_populates="driver_profile", cascade="all, delete-orphan", passive_deletes=True
    )
    availability_schedules: Mapped[list["DriverAvailabilitySchedule"]] = relationship(
        back_populates="driver_profile", cascade="all, delete-orphan", passive_deletes=True
    )
    audit_events: Mapped[list["DriverAuditEvent"]] = relationship(back_populates="driver_profile")
    vehicles: Mapped[list["Vehicle"]] = relationship(back_populates="driver_profile")
    bookings: Mapped[list["Booking"]] = relationship(back_populates="driver_profile")
    ride_occurrences: Mapped[list["RideOccurrence"]] = relationship(back_populates="driver_profile")
    assignments: Mapped[list["RideAssignment"]] = relationship(back_populates="driver_profile")
    assistance_capabilities: Mapped[list["DriverCapability"]] = relationship(
        back_populates="driver_profile", cascade="all, delete-orphan", passive_deletes=True
    )
    qualifications: Mapped[list["DriverQualification"]] = relationship(
        back_populates="driver_profile",
        cascade="all, delete-orphan", passive_deletes=True, foreign_keys="DriverQualification.driver_profile_id"
    )


class DriverCapability(TimestampMixin, Base):
    """Assistance skill explicitly reviewed and granted by an administrator."""

    __tablename__ = "driver_capabilities"
    __table_args__ = (Index("ix_driver_capabilities_profile", "driver_profile_id"),)

    driver_profile_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("driver_profiles.id", ondelete="CASCADE"), primary_key=True
    )
    capability_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("vehicle_capabilities.id", ondelete="RESTRICT"), primary_key=True
    )
    approved_by_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    driver_profile: Mapped[DriverProfile] = relationship(back_populates="assistance_capabilities")
    capability: Mapped["VehicleCapability"] = relationship()
    approved_by: Mapped["User"] = relationship()


class DriverQualification(TimestampMixin, Base):
    """Platform-reviewed driver qualification record."""

    __tablename__ = "driver_qualifications"
    __table_args__ = (
        UniqueConstraint("driver_profile_id", "qualification_type", name="uq_driver_qualification_type"),
        Index("ix_driver_qualifications_status", "status"),
        Index("ix_driver_qualifications_expires", "expires_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    driver_profile_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("driver_profiles.id", ondelete="CASCADE"), nullable=False
    )
    qualification_type: Mapped[QualificationType] = mapped_column(
        enum_type(QualificationType, "driver_qualification_type"), nullable=False
    )
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[VerificationStatus] = mapped_column(
        enum_type(VerificationStatus, "qualification_verification_status"),
        nullable=False,
        default=VerificationStatus.PENDING,
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[date | None] = mapped_column(Date)
    review_reason: Mapped[str | None] = mapped_column(String(1000))
    supporting_document_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("driver_verification_documents.id", ondelete="SET NULL"),
    )
    reviewed_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    review_history: Mapped[list[dict]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )

    driver_profile: Mapped[DriverProfile] = relationship(
        back_populates="qualifications", foreign_keys=[driver_profile_id]
    )
    supporting_document: Mapped["DriverVerificationDocument | None"] = relationship(
        foreign_keys=[supporting_document_id]
    )
    reviewed_by: Mapped["User | None"] = relationship(foreign_keys=[reviewed_by_user_id])


class DriverVerificationDocument(TimestampMixin, Base):
    __tablename__ = "driver_verification_documents"
    __table_args__ = (
        Index("ix_driver_verification_documents_driver_status", "driver_profile_id", "status"),
        CheckConstraint("file_size >= 0", name="nonnegative_driver_document_file_size"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    driver_profile_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("driver_profiles.id", ondelete="CASCADE"), nullable=False
    )
    vehicle_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("vehicles.id", ondelete="CASCADE"))
    document_type: Mapped[VerificationDocumentType] = mapped_column(
        enum_type(VerificationDocumentType, "verification_document_type"), nullable=False
    )
    status: Mapped[VerificationStatus] = mapped_column(
        enum_type(VerificationStatus, "document_verification_status"),
        nullable=False,
        default=VerificationStatus.PENDING,
    )
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_reason: Mapped[str | None] = mapped_column(String(1000))
    content_type: Mapped[str] = mapped_column(String(100), nullable=False, default="application/octet-stream")
    file_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )

    driver_profile: Mapped[DriverProfile] = relationship(back_populates="verification_documents")
    reviewed_by: Mapped["User | None"] = relationship(foreign_keys=[reviewed_by_user_id])


class DriverAvailabilitySchedule(TimestampMixin, Base):
    __tablename__ = "driver_availability_schedules"
    __table_args__ = (
        CheckConstraint("weekday BETWEEN 0 AND 6", name="valid_availability_weekday"),
        CheckConstraint("start_time < end_time", name="valid_availability_time_range"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    driver_profile_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("driver_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    weekday: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)

    driver_profile: Mapped[DriverProfile] = relationship(back_populates="availability_schedules")


class DriverAuditEvent(TimestampMixin, Base):
    __tablename__ = "driver_audit_events"
    __table_args__ = (Index("ix_driver_audit_profile_created", "driver_profile_id", "created_at"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    driver_profile_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("driver_profiles.id", ondelete="CASCADE"), nullable=False)
    actor_user_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    details: Mapped[str | None] = mapped_column(Text)

    driver_profile: Mapped[DriverProfile] = relationship(back_populates="audit_events")
