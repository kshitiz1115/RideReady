"""Add persisted passenger interface modes."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "a12f4d6c9e31"
down_revision = "2bd73a1c90ef"
branch_labels = None
depends_on = None


interface_mode = postgresql.ENUM(
    "standard", "senior", "child", name="interface_mode", create_type=False
)


def upgrade() -> None:
    interface_mode.create(op.get_bind(), checkfirst=True)
    op.add_column(
        "passenger_profiles",
        sa.Column(
            "interface_mode",
            interface_mode,
            nullable=False,
            server_default=sa.text("'standard'"),
        ),
    )
    op.execute("ALTER TABLE passenger_profiles ALTER COLUMN interface_mode DROP DEFAULT")


def downgrade() -> None:
    op.drop_column("passenger_profiles", "interface_mode")
    interface_mode.drop(op.get_bind(), checkfirst=True)
