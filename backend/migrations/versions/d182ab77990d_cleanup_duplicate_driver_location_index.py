"""Remove duplicate GeoAlchemy-generated driver location index.

Revision ID: d182ab77990d
Revises: c62459bc718f
"""
from alembic import op

revision = "d182ab77990d"
down_revision = "c62459bc718f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_driver_profiles_location")


def downgrade() -> None:
    # The intended c62459bc718f schema has one explicit GiST index only.
    pass
