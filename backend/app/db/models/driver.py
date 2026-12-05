from datetime import date, datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.models.common import TimestampMixin
from app.db.models.enums import (
    BackgroundCheckStatus,
    VerificationDocumentType,
    VerificationStatus,
    enum_type,
)

if TYPE_CHECKING:
    from app.db.models.booking import Booking, RideOccurrence
    from app.db.models.user import User


class DriverProfile(TimestampMixin, Base):
    __tablename__ = "driver_profiles"
    __table_args__ = (
        UniqueConstraint("licence_issuing_country", "licence_number", name="uq_driver_licence_jurisdiction"),
        CheckConstraint("licence_expiry >= DATE '1900-01-01'", name="valid_licence_expiry_date"),
        Index("ix_driver_profiles_verification_status", "verification_status"),
        Index("ix_driver_profiles_background_status", "background_status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    licence_number: Mapped[str] = mapped_column(String(80), nullable=False)
    licence_issuing_country: Mapped[str] = mapped_column(String(2), nullable=False)
    licence_expiry: Mapped[date] = mapped_column(Date, nullable=False)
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

    user: Mapped["User"] = relationship(back_populates="driver_profile")
    verification_documents: Mapped[list["DriverVerificationDocument"]] = relationship(
        back_populates="driver_profile", cascade="all, delete-orphan", passive_deletes=True
    )
    bookings: Mapped[list["Booking"]] = relationship(back_populates="driver_profile")
    ride_occurrences: Mapped[list["RideOccurrence"]] = relationship(back_populates="driver_profile")


class DriverVerificationDocument(TimestampMixin, Base):
    __tablename__ = "driver_verification_documents"
    __table_args__ = (
        Index("ix_driver_verification_documents_driver_status", "driver_profile_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    driver_profile_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("driver_profiles.id", ondelete="CASCADE"), nullable=False
    )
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
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )

    driver_profile: Mapped[DriverProfile] = relationship(back_populates="verification_documents")
    reviewed_by: Mapped["User | None"] = relationship(foreign_keys=[reviewed_by_user_id])
