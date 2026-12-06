from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Uuid, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.db.base import Base
from app.db.models.common import TimestampMixin
from app.db.models.enums import AccountStatus, UserRole, enum_type

if TYPE_CHECKING:
    from app.db.models.accessibility import CaregiverRelationship, PassengerProfile
    from app.db.models.auth import RefreshTokenSession
    from app.db.models.billing import Subscription
    from app.db.models.driver import DriverProfile


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "phone_number IS NULL OR phone_number ~ '^\\+[1-9][0-9]{7,14}$'",
            name="phone_e164_format",
        ),
        Index("uq_users_email_lower", func.lower(text("email")), unique=True),
        Index("ix_users_status", "status"),
        {"comment": "Account identity and profile shared by passengers, caregivers, and drivers."},
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    phone_number: Mapped[str | None] = mapped_column(String(16), unique=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[AccountStatus] = mapped_column(
        enum_type(AccountStatus, "account_status"), nullable=False, default=AccountStatus.PENDING_VERIFICATION
    )
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    phone_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    role_assignments: Mapped[list["UserRoleAssignment"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", lazy="selectin"
    )
    passenger_profile: Mapped["PassengerProfile | None"] = relationship(back_populates="user", uselist=False)
    driver_profile: Mapped["DriverProfile | None"] = relationship(back_populates="user", uselist=False)
    caregiver_relationships: Mapped[list["CaregiverRelationship"]] = relationship(
        back_populates="caregiver", foreign_keys="CaregiverRelationship.caregiver_user_id"
    )
    subscriptions: Mapped[list["Subscription"]] = relationship(back_populates="user")
    refresh_token_sessions: Mapped[list["RefreshTokenSession"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )

    @validates("email")
    def normalize_email(self, _: str, value: str) -> str:
        return value.strip().lower()


class UserRoleAssignment(Base):
    __tablename__ = "user_roles"

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[UserRole] = mapped_column(enum_type(UserRole, "user_role"), primary_key=True)

    user: Mapped[User] = relationship(back_populates="role_assignments")
