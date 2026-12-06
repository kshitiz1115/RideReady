"""add append-only assignment lifecycle history

Revision ID: 8b739bc1de42
Revises: f8401b2db9cd
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "8b739bc1de42"
down_revision = "f8401b2db9cd"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "assignment_status_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("assignment_id", sa.Uuid(), nullable=False),
        sa.Column("previous_status", postgresql.ENUM(name="assignment_status", create_type=False), nullable=True),
        sa.Column("status", postgresql.ENUM(name="assignment_status", create_type=False), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["assignment_id"], ["ride_assignments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_assignment_status_events_assignment_created",
        "assignment_status_events",
        ["assignment_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_assignment_status_events_assignment_created", table_name="assignment_status_events")
    op.drop_table("assignment_status_events")

