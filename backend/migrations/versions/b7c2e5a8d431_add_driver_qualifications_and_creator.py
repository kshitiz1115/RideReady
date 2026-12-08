"""Add structured driver qualifications and booking creator audit fields."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "b7c2e5a8d431"
down_revision = "a12f4d6c9e31"
branch_labels = None
depends_on = None


qualification_status = postgresql.ENUM(
    "not_submitted", "pending", "verified", "rejected", "expired", "under_review", "suspended",
    name="qualification_verification_status", create_type=False,
)
qualification_type = postgresql.ENUM(
    "wheelchair_assistance", "transfer_assistance", "visual_assistance", "hearing_assistance",
    "assisted_entry", "service_animal", "senior_friendly_assistance",
    name="driver_qualification_type", create_type=False,
)


def upgrade() -> None:
    qualification_status.create(op.get_bind(), checkfirst=True)
    qualification_type.create(op.get_bind(), checkfirst=True)
    op.add_column("accessibility_requirements", sa.Column("required_qualifications", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")))
    op.alter_column("accessibility_requirements", "required_qualifications", server_default=None)
    op.add_column("bookings", sa.Column("created_by_user_id", sa.Uuid(), nullable=True))
    op.add_column("recurring_bookings", sa.Column("created_by_user_id", sa.Uuid(), nullable=True))
    op.create_foreign_key("fk_bookings_created_by_user", "bookings", "users", ["created_by_user_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_recurring_bookings_created_by_user", "recurring_bookings", "users", ["created_by_user_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_bookings_created_by", "bookings", ["created_by_user_id"])
    op.create_index("ix_recurring_bookings_created_by", "recurring_bookings", ["created_by_user_id"])
    op.create_table(
        "driver_qualifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("driver_profile_id", sa.Uuid(), nullable=False),
        sa.Column("qualification_type", qualification_type, nullable=False),
        sa.Column("description", sa.String(500), nullable=False),
        sa.Column("status", qualification_status, nullable=False, server_default=sa.text("'pending'")),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.Date(), nullable=True),
        sa.Column("review_reason", sa.String(1000), nullable=True),
        sa.Column("supporting_document_id", sa.Uuid(), nullable=True),
        sa.Column("reviewed_by_user_id", sa.Uuid(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["driver_profile_id"], ["driver_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["supporting_document_id"], ["driver_verification_documents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["reviewed_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("driver_profile_id", "qualification_type", name="uq_driver_qualification_type"),
    )
    op.create_index("ix_driver_qualifications_status", "driver_qualifications", ["status"])
    op.create_index("ix_driver_qualifications_expires", "driver_qualifications", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_driver_qualifications_expires", table_name="driver_qualifications")
    op.drop_index("ix_driver_qualifications_status", table_name="driver_qualifications")
    op.drop_table("driver_qualifications")
    op.drop_index("ix_recurring_bookings_created_by", table_name="recurring_bookings")
    op.drop_index("ix_bookings_created_by", table_name="bookings")
    op.drop_constraint("fk_recurring_bookings_created_by_user", "recurring_bookings", type="foreignkey")
    op.drop_constraint("fk_bookings_created_by_user", "bookings", type="foreignkey")
    op.drop_column("recurring_bookings", "created_by_user_id")
    op.drop_column("bookings", "created_by_user_id")
    op.drop_column("accessibility_requirements", "required_qualifications")
    qualification_type.drop(op.get_bind(), checkfirst=True)
    qualification_status.drop(op.get_bind(), checkfirst=True)
