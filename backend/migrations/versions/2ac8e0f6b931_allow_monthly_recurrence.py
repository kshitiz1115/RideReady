"""allow monthly recurring schedules

Revision ID: 2ac8e0f6b931
Revises: 9af7c41449ef
"""
from collections.abc import Sequence

from alembic import op

revision: str = "2ac8e0f6b931"
down_revision: str | Sequence[str] | None = "9af7c41449ef"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("frequency_has_matching_schedule_config", "recurring_bookings", type_="check")
    op.create_check_constraint(
        "frequency_has_matching_schedule_config",
        "recurring_bookings",
        "(frequency = 'daily' AND weekdays IS NULL AND custom_rule IS NULL) OR "
        "(frequency = 'weekly' AND weekdays IS NOT NULL AND cardinality(weekdays) > 0 AND custom_rule IS NULL) OR "
        "(frequency = 'monthly' AND weekdays IS NULL AND custom_rule IS NULL) OR "
        "(frequency = 'custom' AND custom_rule IS NOT NULL AND weekdays IS NULL)",
    )


def downgrade() -> None:
    op.drop_constraint("frequency_has_matching_schedule_config", "recurring_bookings", type_="check")
    op.create_check_constraint(
        "frequency_has_matching_schedule_config",
        "recurring_bookings",
        "(frequency = 'daily' AND weekdays IS NULL AND custom_rule IS NULL) OR "
        "(frequency = 'weekly' AND weekdays IS NOT NULL AND cardinality(weekdays) > 0 AND custom_rule IS NULL) OR "
        "(frequency = 'custom' AND custom_rule IS NOT NULL AND weekdays IS NULL)",
    )
