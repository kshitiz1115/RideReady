"""Require expiration timestamps for open driver offers."""

from alembic import op

revision = "f8401b2db9cd"
down_revision = "e7409c2715a3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_check_constraint(
        "ck_ride_assignments_offer_requires_expiry",
        "ride_assignments",
        "status <> 'offered' OR offer_expires_at IS NOT NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_ride_assignments_offer_requires_expiry", "ride_assignments", type_="check"
    )
