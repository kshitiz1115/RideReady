"""Add idempotent SOS activation and auditable incident transitions.

Revision ID: 2bd73a1c90ef
Revises: c42e9a7d31bf
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "2bd73a1c90ef"
down_revision = "c42e9a7d31bf"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE emergency_status RENAME VALUE 'open' TO 'active'")
    op.add_column("emergency_incidents", sa.Column("incident_reference", sa.String(20), nullable=True))
    op.add_column("emergency_incidents", sa.Column("idempotency_key", sa.String(128), nullable=True))
    op.add_column("emergency_incidents", sa.Column("driver_profile_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_emergency_incidents_driver_profile_id_driver_profiles",
        "emergency_incidents", "driver_profiles", ["driver_profile_id"], ["id"], ondelete="SET NULL",
    )
    op.execute("""
        UPDATE emergency_incidents
        SET incident_reference = 'SOS-' || upper(substr(replace(id::text, '-', ''), 1, 12)),
            idempotency_key = 'legacy:' || id::text,
            driver_profile_id = COALESCE(
                (SELECT b.driver_profile_id FROM bookings b WHERE b.id = emergency_incidents.booking_id),
                (SELECT ro.driver_profile_id FROM ride_occurrences ro WHERE ro.id = emergency_incidents.ride_occurrence_id)
            )
    """)
    op.alter_column("emergency_incidents", "incident_reference", nullable=False)
    op.alter_column("emergency_incidents", "idempotency_key", nullable=False)
    op.create_unique_constraint("uq_emergency_incidents_incident_reference", "emergency_incidents", ["incident_reference"])
    op.create_unique_constraint(
        "uq_emergency_incident_idempotency", "emergency_incidents", ["passenger_profile_id", "idempotency_key"]
    )
    op.create_table(
        "emergency_incident_status_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("incident_id", sa.Uuid(), nullable=False),
        sa.Column("previous_status", postgresql.ENUM(name="emergency_status", create_type=False), nullable=True),
        sa.Column("status", postgresql.ENUM(name="emergency_status", create_type=False), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("reason", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["incident_id"], ["emergency_incidents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_emergency_incident_status_events_incident_created",
        "emergency_incident_status_events", ["incident_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_emergency_incident_status_events_incident_created", table_name="emergency_incident_status_events")
    op.drop_table("emergency_incident_status_events")
    op.drop_constraint("uq_emergency_incident_idempotency", "emergency_incidents", type_="unique")
    op.drop_constraint("uq_emergency_incidents_incident_reference", "emergency_incidents", type_="unique")
    op.drop_constraint("fk_emergency_incidents_driver_profile_id_driver_profiles", "emergency_incidents", type_="foreignkey")
    op.drop_column("emergency_incidents", "driver_profile_id")
    op.drop_column("emergency_incidents", "idempotency_key")
    op.drop_column("emergency_incidents", "incident_reference")
    op.execute("ALTER TYPE emergency_status RENAME VALUE 'active' TO 'open'")
