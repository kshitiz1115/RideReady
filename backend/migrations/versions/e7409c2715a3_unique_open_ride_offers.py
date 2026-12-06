"""Enforce one open driver offer per ride target.

Revision ID: e7409c2715a3
Revises: d182ab77990d
"""
from alembic import op

revision = "e7409c2715a3"
down_revision = "d182ab77990d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_ride_assignment_open_offer_booking ON ride_assignments (booking_id) WHERE booking_id IS NOT NULL AND status = 'offered'")
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_ride_assignment_open_offer_occurrence ON ride_assignments (ride_occurrence_id) WHERE ride_occurrence_id IS NOT NULL AND status = 'offered'")


def downgrade() -> None:
    op.drop_index("uq_ride_assignment_open_offer_occurrence", table_name="ride_assignments")
    op.drop_index("uq_ride_assignment_open_offer_booking", table_name="ride_assignments")
