"""enforce driver management constraints

Revision ID: 91f7100eac78
Revises: fb73c5bdb543
Create Date: 2026-12-06 16:44:39.043826
"""
from collections.abc import Sequence

from alembic import op

revision: str = '91f7100eac78'
down_revision: str | Sequence[str] | None = 'fb73c5bdb543'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_check_constraint(
        "valid_driver_experience",
        "driver_profiles",
        "years_experience IS NULL OR years_experience BETWEEN 0 AND 70",
    )
    op.create_check_constraint(
        "driver_emergency_phone_e164",
        "driver_profiles",
        r"emergency_contact_phone IS NULL OR emergency_contact_phone ~ '^\+[1-9][0-9]{7,14}$'",
    )
    op.create_check_constraint(
        "nonnegative_driver_document_file_size",
        "driver_verification_documents",
        "file_size >= 0",
    )
    op.create_check_constraint(
        "valid_availability_time_range",
        "driver_availability_schedules",
        "start_time < end_time",
    )


def downgrade() -> None:
    op.drop_constraint("valid_availability_time_range", "driver_availability_schedules", type_="check")
    op.drop_constraint("nonnegative_driver_document_file_size", "driver_verification_documents", type_="check")
    op.drop_constraint("driver_emergency_phone_e164", "driver_profiles", type_="check")
    op.drop_constraint("valid_driver_experience", "driver_profiles", type_="check")
