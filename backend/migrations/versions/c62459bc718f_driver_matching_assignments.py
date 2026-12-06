"""Add driver locations and durable ride assignment history.

Revision ID: c62459bc718f
Revises: 2ac8e0f6b931
"""
import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geography
from sqlalchemy.dialects import postgresql

revision = "c62459bc718f"
down_revision = "2ac8e0f6b931"
branch_labels = None
depends_on = None

assignment_status = postgresql.ENUM(
    "offered", "accepted", "rejected", "expired", "cancelled", "completed",
    "reassignment_required", name="assignment_status", create_type=False,
)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.add_column("driver_profiles", sa.Column("location", Geography(geometry_type="POINT", srid=4326, spatial_index=False)))
    op.add_column("driver_profiles", sa.Column("location_updated_at", sa.DateTime(timezone=True)))
    op.add_column("driver_profiles", sa.Column("timezone_name", sa.String(64), server_default="UTC", nullable=False))
    op.create_index("ix_driver_profiles_location", "driver_profiles", ["location"], postgresql_using="gist")
    assignment_status.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "ride_assignments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("booking_id", sa.Uuid(), nullable=True),
        sa.Column("ride_occurrence_id", sa.Uuid(), nullable=True),
        sa.Column("driver_profile_id", sa.Uuid(), nullable=False),
        sa.Column("vehicle_id", sa.Uuid(), nullable=False),
        sa.Column("status", assignment_status, nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("offer_expires_at", sa.DateTime(timezone=True)),
        sa.Column("responded_at", sa.DateTime(timezone=True)),
        sa.Column("rejection_reason", sa.String(500)),
        sa.Column("cancellation_reason", sa.String(500)),
        sa.Column("created_by_user_id", sa.Uuid()),
        sa.Column("accepted_by_user_id", sa.Uuid()),
        sa.Column("score", sa.Float()),
        sa.Column("ranking_breakdown", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("(booking_id IS NULL) <> (ride_occurrence_id IS NULL)", name="ck_ride_assignments_one_ride_target"),
        sa.CheckConstraint("ends_at > starts_at", name="ck_ride_assignments_valid_assignment_interval"),
        sa.CheckConstraint("status <> 'rejected' OR rejection_reason IS NOT NULL", name="ck_ride_assignments_rejection_has_reason"),
        sa.ForeignKeyConstraint(["booking_id"], ["bookings.id"], name="fk_ride_assignments_booking_id_bookings", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["ride_occurrence_id"], ["ride_occurrences.id"], name="fk_ride_assignments_ride_occurrence_id_ride_occurrences", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["driver_profile_id"], ["driver_profiles.id"], name="fk_ride_assignments_driver_profile_id_driver_profiles", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["vehicle_id"], ["vehicles.id"], name="fk_ride_assignments_vehicle_id_vehicles", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], name="fk_ride_assignments_created_by_user_id_users", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["accepted_by_user_id"], ["users.id"], name="fk_ride_assignments_accepted_by_user_id_users", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_ride_assignments"),
    )
    op.execute("ALTER TABLE ride_assignments ADD CONSTRAINT excl_active_driver_assignment_overlap EXCLUDE USING gist (driver_profile_id WITH =, tstzrange(starts_at, ends_at, '[)') WITH &&) WHERE (status IN ('offered', 'accepted'))")
    op.execute("ALTER TABLE ride_assignments ADD CONSTRAINT excl_active_vehicle_assignment_overlap EXCLUDE USING gist (vehicle_id WITH =, tstzrange(starts_at, ends_at, '[)') WITH &&) WHERE (status IN ('offered', 'accepted'))")
    op.create_index("uq_ride_assignment_accepted_booking", "ride_assignments", ["booking_id"], unique=True, postgresql_where=sa.text("booking_id IS NOT NULL AND status = 'accepted'"))
    op.create_index("uq_ride_assignment_accepted_occurrence", "ride_assignments", ["ride_occurrence_id"], unique=True, postgresql_where=sa.text("ride_occurrence_id IS NOT NULL AND status = 'accepted'"))
    op.create_index("uq_ride_assignment_open_offer_booking", "ride_assignments", ["booking_id"], unique=True, postgresql_where=sa.text("booking_id IS NOT NULL AND status = 'offered'"))
    op.create_index("uq_ride_assignment_open_offer_occurrence", "ride_assignments", ["ride_occurrence_id"], unique=True, postgresql_where=sa.text("ride_occurrence_id IS NOT NULL AND status = 'offered'"))
    op.create_index("ix_ride_assignments_driver_status_expiry", "ride_assignments", ["driver_profile_id", "status", "offer_expires_at"])
    op.create_index("ix_ride_assignments_booking_created", "ride_assignments", ["booking_id", "created_at"])
    op.create_index("ix_ride_assignments_occurrence_created", "ride_assignments", ["ride_occurrence_id", "created_at"])
    op.create_table(
        "driver_capabilities",
        sa.Column("driver_profile_id", sa.Uuid(), nullable=False),
        sa.Column("capability_id", sa.Uuid(), nullable=False),
        sa.Column("approved_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["driver_profile_id"], ["driver_profiles.id"], name="fk_driver_capabilities_driver_profile_id_driver_profiles", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["capability_id"], ["vehicle_capabilities.id"], name="fk_driver_capabilities_capability_id_vehicle_capabilities", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["approved_by_user_id"], ["users.id"], name="fk_driver_capabilities_approved_by_user_id_users", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("driver_profile_id", "capability_id", name="pk_driver_capabilities"),
    )
    op.create_index("ix_driver_capabilities_profile", "driver_capabilities", ["driver_profile_id"])


def downgrade() -> None:
    op.drop_table("driver_capabilities")
    op.drop_table("ride_assignments")
    assignment_status.drop(op.get_bind(), checkfirst=True)
    op.drop_index("ix_driver_profiles_location", table_name="driver_profiles")
    op.drop_column("driver_profiles", "timezone_name")
    op.drop_column("driver_profiles", "location_updated_at")
    op.drop_column("driver_profiles", "location")
    # btree_gist is shared PostgreSQL infrastructure; leave it installed on downgrade.
