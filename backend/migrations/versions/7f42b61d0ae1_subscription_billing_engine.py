"""extend existing billing tables for subscriptions, payment safety and usage

Revision ID: 7f42b61d0ae1
Revises: 8b739bc1de42
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "7f42b61d0ae1"
down_revision = "8b739bc1de42"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Additive PostgreSQL enum extension. Existing enum values remain valid.
    op.execute("ALTER TYPE subscription_status ADD VALUE IF NOT EXISTS 'pending'")
    op.execute("ALTER TYPE subscription_status ADD VALUE IF NOT EXISTS 'grace_period'")
    op.execute("ALTER TYPE invoice_status ADD VALUE IF NOT EXISTS 'failed'")
    op.execute("ALTER TYPE invoice_status ADD VALUE IF NOT EXISTS 'refunded'")

    op.add_column("subscription_plans", sa.Column("ride_allowance", sa.Integer(), nullable=True))
    op.add_column(
        "subscription_plans",
        sa.Column("is_family_plan", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "subscription_plans",
        sa.Column("max_dependents", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "subscription_plans",
        sa.Column("shared_ride_allowance", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.add_column(
        "subscription_plans",
        sa.Column(
            "benefits", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
    )
    op.add_column(
        "subscription_plans", sa.Column("version", sa.Integer(), server_default="1", nullable=False)
    )
    op.create_check_constraint(
        "ck_subscription_plans_valid_ride_allowance",
        "subscription_plans",
        "ride_allowance IS NULL OR ride_allowance >= 0",
    )
    op.create_check_constraint(
        "ck_subscription_plans_nonnegative_max_dependents",
        "subscription_plans",
        "max_dependents >= 0",
    )
    op.create_check_constraint(
        "ck_subscription_plans_family_plan_has_dependents",
        "subscription_plans",
        "NOT is_family_plan OR max_dependents > 0",
    )

    op.add_column("subscriptions", sa.Column("pending_plan_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_subscriptions_pending_plan_id_subscription_plans",
        "subscriptions",
        "subscription_plans",
        ["pending_plan_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.add_column(
        "subscriptions",
        sa.Column("cancellation_effective_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "subscriptions", sa.Column("paused_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "subscriptions", sa.Column("resumed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "subscriptions", sa.Column("grace_until", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "subscriptions", sa.Column("retry_count", sa.Integer(), server_default="0", nullable=False)
    )
    op.add_column("subscriptions", sa.Column("price_snapshot", sa.Numeric(12, 2), nullable=True))
    op.add_column("subscriptions", sa.Column("currency_snapshot", sa.String(3), nullable=True))
    op.add_column(
        "subscriptions",
        sa.Column(
            "billing_cycle_snapshot",
            postgresql.ENUM("weekly", "monthly", "yearly", name="billing_cycle", create_type=False),
            nullable=True,
        ),
    )
    op.add_column(
        "subscriptions", sa.Column("billing_cycle_count_snapshot", sa.Integer(), nullable=True)
    )
    op.add_column(
        "subscriptions", sa.Column("ride_allowance_snapshot", sa.Integer(), nullable=True)
    )
    op.add_column(
        "subscriptions", sa.Column("family_enabled_snapshot", sa.Boolean(), nullable=True)
    )
    op.add_column(
        "subscriptions", sa.Column("max_dependents_snapshot", sa.Integer(), nullable=True)
    )
    op.add_column(
        "subscriptions", sa.Column("shared_ride_allowance_snapshot", sa.Boolean(), nullable=True)
    )
    op.add_column(
        "subscriptions", sa.Column("pending_price_snapshot", sa.Numeric(12, 2), nullable=True)
    )
    op.add_column(
        "subscriptions", sa.Column("pending_currency_snapshot", sa.String(3), nullable=True)
    )
    op.add_column(
        "subscriptions",
        sa.Column(
            "pending_billing_cycle_snapshot",
            postgresql.ENUM("weekly", "monthly", "yearly", name="billing_cycle", create_type=False),
            nullable=True,
        ),
    )
    op.add_column(
        "subscriptions",
        sa.Column("pending_billing_cycle_count_snapshot", sa.Integer(), nullable=True),
    )
    op.add_column(
        "subscriptions", sa.Column("pending_ride_allowance_snapshot", sa.Integer(), nullable=True)
    )
    op.add_column(
        "subscriptions", sa.Column("pending_family_enabled_snapshot", sa.Boolean(), nullable=True)
    )
    op.add_column(
        "subscriptions", sa.Column("pending_max_dependents_snapshot", sa.Integer(), nullable=True)
    )
    op.add_column(
        "subscriptions",
        sa.Column("pending_shared_ride_allowance_snapshot", sa.Boolean(), nullable=True),
    )
    op.execute("""UPDATE subscriptions s SET price_snapshot=p.price, currency_snapshot=p.currency,
        billing_cycle_snapshot=p.billing_cycle, billing_cycle_count_snapshot=p.billing_cycle_count,
        ride_allowance_snapshot=p.ride_allowance, family_enabled_snapshot=p.is_family_plan,
        max_dependents_snapshot=p.max_dependents, shared_ride_allowance_snapshot=p.shared_ride_allowance
        FROM subscription_plans p WHERE s.plan_id=p.id""")
    for name in (
        "price_snapshot",
        "currency_snapshot",
        "billing_cycle_snapshot",
        "billing_cycle_count_snapshot",
        "family_enabled_snapshot",
        "max_dependents_snapshot",
        "shared_ride_allowance_snapshot",
    ):
        op.alter_column("subscriptions", name, nullable=False)
    op.create_check_constraint(
        "ck_subscriptions_nonnegative_subscription_price_snapshot",
        "subscriptions",
        "price_snapshot >= 0",
    )
    op.create_check_constraint(
        "ck_subscriptions_positive_subscription_cycle_snapshot",
        "subscriptions",
        "billing_cycle_count_snapshot > 0",
    )
    op.create_check_constraint(
        "ck_subscriptions_valid_subscription_allowance_snapshot",
        "subscriptions",
        "ride_allowance_snapshot IS NULL OR ride_allowance_snapshot >= 0",
    )
    op.create_check_constraint(
        "ck_subscriptions_nonnegative_subscription_retry_count", "subscriptions", "retry_count >= 0"
    )

    op.add_column("bookings", sa.Column("subscription_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_bookings_subscription_id_subscriptions",
        "bookings",
        "subscriptions",
        ["subscription_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.add_column("recurring_bookings", sa.Column("subscription_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_recurring_bookings_subscription_id_subscriptions",
        "recurring_bookings",
        "subscriptions",
        ["subscription_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.add_column("invoices", sa.Column("period_start", sa.DateTime(timezone=True), nullable=True))
    op.add_column("invoices", sa.Column("period_end", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "invoices",
        sa.Column(
            "line_items", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
    )
    op.add_column(
        "invoices",
        sa.Column(
            "tax_details", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False
        ),
    )
    op.create_check_constraint(
        "ck_invoices_valid_invoice_period",
        "invoices",
        "period_end IS NULL OR period_start IS NULL OR period_end > period_start",
    )
    op.create_index(
        "uq_invoice_subscription_period",
        "invoices",
        ["subscription_id", "period_start", "period_end"],
        unique=True,
    )

    op.add_column(
        "payment_transactions", sa.Column("idempotency_key", sa.String(128), nullable=True)
    )
    op.add_column(
        "payment_transactions",
        sa.Column("attempt_number", sa.Integer(), server_default="1", nullable=False),
    )
    op.add_column(
        "payment_transactions", sa.Column("payment_method_category", sa.String(32), nullable=True)
    )
    op.add_column("payment_transactions", sa.Column("failure_code", sa.String(80), nullable=True))
    op.add_column(
        "payment_transactions", sa.Column("failure_description", sa.String(500), nullable=True)
    )
    op.add_column(
        "payment_transactions",
        sa.Column("is_simulated", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.create_index(
        "uq_payment_transaction_idempotency_key",
        "payment_transactions",
        ["idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )
    op.create_index(
        "uq_charge_attempt_number",
        "payment_transactions",
        ["invoice_id", "attempt_number"],
        unique=True,
        postgresql_where=sa.text("transaction_type = 'charge'"),
    )
    op.create_check_constraint(
        "ck_payment_transactions_positive_payment_attempt",
        "payment_transactions",
        "attempt_number > 0",
    )
    op.create_check_constraint(
        "ck_payment_transactions_safe_payment_failure_length",
        "payment_transactions",
        "failure_description IS NULL OR length(failure_description) <= 500",
    )

    op.create_table(
        "subscription_members",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("subscription_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("passenger_profile_id", sa.Uuid(), nullable=False),
        sa.Column("caregiver_relationship_id", sa.Uuid(), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(
                "pending", "active", "revoked", name="relationship_status", create_type=False
            ),
            nullable=False,
        ),
        sa.Column(
            "added_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["subscription_id"], ["subscriptions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["passenger_profile_id"], ["passenger_profiles.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["caregiver_relationship_id"], ["caregiver_relationships.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("subscription_id", "user_id", name="uq_subscription_member_user"),
        sa.UniqueConstraint(
            "subscription_id", "passenger_profile_id", name="uq_subscription_member_profile"
        ),
    )
    op.create_index("ix_subscription_members_user", "subscription_members", ["user_id"])

    op.create_table(
        "subscription_usage",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("subscription_id", sa.Uuid(), nullable=False),
        sa.Column("booking_id", sa.Uuid(), nullable=True),
        sa.Column("ride_occurrence_id", sa.Uuid(), nullable=True),
        sa.Column("member_user_id", sa.Uuid(), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("units", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column(
            "reserved_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("finalized_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(booking_id IS NULL) <> (ride_occurrence_id IS NULL)",
            name="ck_subscription_usage_one_usage_ride_target",
        ),
        sa.CheckConstraint("units > 0", name="ck_subscription_usage_positive_usage_units"),
        sa.CheckConstraint(
            "status IN ('reserved', 'finalized', 'released')",
            name="ck_subscription_usage_valid_usage_status",
        ),
        sa.ForeignKeyConstraint(["subscription_id"], ["subscriptions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["booking_id"], ["bookings.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["ride_occurrence_id"], ["ride_occurrences.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["member_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("booking_id", name="uq_subscription_usage_booking"),
        sa.UniqueConstraint("ride_occurrence_id", name="uq_subscription_usage_occurrence"),
    )
    op.create_index(
        "ix_subscription_usage_period",
        "subscription_usage",
        ["subscription_id", "period_start", "status"],
    )

    op.create_table(
        "billing_audit_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("subscription_id", sa.Uuid(), nullable=True),
        sa.Column("invoice_id", sa.Uuid(), nullable=True),
        sa.Column("transaction_id", sa.Uuid(), nullable=True),
        sa.Column("event_type", sa.String(80), nullable=False),
        sa.Column(
            "details", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["subscription_id"], ["subscriptions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["invoice_id"], ["invoices.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["transaction_id"], ["payment_transactions.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_billing_audit_subscription_created",
        "billing_audit_events",
        ["subscription_id", "created_at"],
    )

    op.execute("""
    CREATE FUNCTION prevent_issued_invoice_financial_edits() RETURNS trigger AS $$
    BEGIN
      IF OLD.status <> 'draft' AND (
        NEW.subscription_id IS DISTINCT FROM OLD.subscription_id OR
        NEW.invoice_number IS DISTINCT FROM OLD.invoice_number OR
        NEW.subtotal IS DISTINCT FROM OLD.subtotal OR
        NEW.tax_amount IS DISTINCT FROM OLD.tax_amount OR
        NEW.total_amount IS DISTINCT FROM OLD.total_amount OR
        NEW.currency IS DISTINCT FROM OLD.currency OR
        NEW.issued_at IS DISTINCT FROM OLD.issued_at OR
        NEW.period_start IS DISTINCT FROM OLD.period_start OR
        NEW.period_end IS DISTINCT FROM OLD.period_end OR
        NEW.line_items IS DISTINCT FROM OLD.line_items OR
        NEW.tax_details IS DISTINCT FROM OLD.tax_details
      ) THEN
        RAISE EXCEPTION 'issued invoice financial fields are immutable' USING ERRCODE = 'check_violation';
      END IF;
      RETURN NEW;
    END;
    $$ LANGUAGE plpgsql;
    CREATE TRIGGER trg_issued_invoice_immutable
    BEFORE UPDATE ON invoices FOR EACH ROW EXECUTE FUNCTION prevent_issued_invoice_financial_edits();
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_issued_invoice_immutable ON invoices")
    op.execute("DROP FUNCTION IF EXISTS prevent_issued_invoice_financial_edits()")
    op.drop_index("ix_billing_audit_subscription_created", table_name="billing_audit_events")
    op.drop_table("billing_audit_events")
    op.drop_index("ix_subscription_usage_period", table_name="subscription_usage")
    op.drop_table("subscription_usage")
    op.drop_index("ix_subscription_members_user", table_name="subscription_members")
    op.drop_table("subscription_members")
    op.drop_constraint(
        "fk_recurring_bookings_subscription_id_subscriptions",
        "recurring_bookings",
        type_="foreignkey",
    )
    op.drop_column("recurring_bookings", "subscription_id")
    op.drop_constraint("fk_bookings_subscription_id_subscriptions", "bookings", type_="foreignkey")
    op.drop_column("bookings", "subscription_id")
    op.drop_constraint(
        "ck_payment_transactions_safe_payment_failure_length", "payment_transactions", type_="check"
    )
    op.drop_constraint(
        "ck_payment_transactions_positive_payment_attempt", "payment_transactions", type_="check"
    )
    op.drop_index("uq_charge_attempt_number", table_name="payment_transactions")
    op.drop_index("uq_payment_transaction_idempotency_key", table_name="payment_transactions")
    for name in (
        "is_simulated",
        "failure_description",
        "failure_code",
        "payment_method_category",
        "attempt_number",
        "idempotency_key",
    ):
        op.drop_column("payment_transactions", name)
    op.drop_index("uq_invoice_subscription_period", table_name="invoices")
    op.drop_constraint("ck_invoices_valid_invoice_period", "invoices", type_="check")
    for name in ("tax_details", "line_items", "period_end", "period_start"):
        op.drop_column("invoices", name)
    for name in (
        "nonnegative_subscription_retry_count",
        "valid_subscription_allowance_snapshot",
        "positive_subscription_cycle_snapshot",
        "nonnegative_subscription_price_snapshot",
    ):
        op.drop_constraint(f"ck_subscriptions_{name}", "subscriptions", type_="check")
    for name in (
        "pending_shared_ride_allowance_snapshot",
        "pending_max_dependents_snapshot",
        "pending_family_enabled_snapshot",
        "pending_ride_allowance_snapshot",
        "pending_billing_cycle_count_snapshot",
        "pending_billing_cycle_snapshot",
        "pending_currency_snapshot",
        "pending_price_snapshot",
        "shared_ride_allowance_snapshot",
        "max_dependents_snapshot",
        "family_enabled_snapshot",
        "ride_allowance_snapshot",
        "billing_cycle_count_snapshot",
        "billing_cycle_snapshot",
        "currency_snapshot",
        "price_snapshot",
        "retry_count",
        "grace_until",
        "resumed_at",
        "paused_at",
        "cancellation_effective_at",
    ):
        op.drop_column("subscriptions", name)
    op.drop_constraint(
        "fk_subscriptions_pending_plan_id_subscription_plans", "subscriptions", type_="foreignkey"
    )
    op.drop_column("subscriptions", "pending_plan_id")
    for name in (
        "family_plan_has_dependents",
        "nonnegative_max_dependents",
        "valid_ride_allowance",
    ):
        op.drop_constraint(f"ck_subscription_plans_{name}", "subscription_plans", type_="check")
    for name in (
        "version",
        "benefits",
        "shared_ride_allowance",
        "max_dependents",
        "is_family_plan",
        "ride_allowance",
    ):
        op.drop_column("subscription_plans", name)
    # PostgreSQL enum values are intentionally retained on downgrade: safely removing
    # values requires proving they are absent from every row and dependent type.
