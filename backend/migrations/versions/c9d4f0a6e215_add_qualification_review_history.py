"""Add structured qualification review history."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "c9d4f0a6e215"
down_revision = "b7c2e5a8d431"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "driver_qualifications",
        sa.Column(
            "review_history",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.alter_column("driver_qualifications", "review_history", server_default=None)


def downgrade() -> None:
    op.drop_column("driver_qualifications", "review_history")
