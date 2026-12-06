# Milestone 7A Existing Schema Audit

Inspected before implementation (2026-12-07). This records the pre-Milestone 7A state; the implementation will extend these entities rather than define replacement billing tables.

## Existing entities

- `SubscriptionPlan` (`subscription_plans`) already has UUID ID, unique name, description, `Numeric(12,2)` price, three-letter currency, weekly/monthly/yearly billing cycle, cycle count, active flag and timestamps.
- `Subscription` (`subscriptions`) already references a user and plan, stores status, start/current-period/next-renewal timestamps, cancel-at-period-end and cancelled timestamp. It does **not** snapshot price, currency, billing terms or allowance; plan edits could therefore change historical subscriber terms.
- `Invoice` (`invoices`) already has unique invoice number, subscription FK, status, Decimal subtotal/tax/total, currency, issue/due/paid times. It has no line-item or tax-configuration snapshot and no unique billing-period key.
- `PaymentTransaction` (`payment_transactions`) already stores invoice, charge/refund type, payment status, Decimal amount/currency, provider/reference, processing timestamp and a refund-to-original-transaction self-reference. It lacks idempotency, attempt, method category and safe failure metadata.
- `CaregiverRelationship` already links a passenger profile to a caregiver user with permission and active/revoked status. This can authorize family membership without duplicating caregiver relationships.
- Bookings and generated `RideOccurrence` records have independent status lifecycles. Bookings become confirmed after an accepted or admin-confirmed assignment; occurrences have a completed enum but no existing ride-completion endpoint/service transition was found.
- Celery already uses Redis and has Beat entries for recurring occurrence generation and ride matching. No billing renewal task exists.

## Required extension areas

Additive fields/constraints are needed for subscription term snapshots and renewal policy, plan allowance/family configuration and plan versions, immutable invoice billing-period/line-item snapshots, idempotent payment/refund attempts and audit metadata, family membership, and booking/occurrence entitlement reservations. Existing money columns already use SQL `NUMERIC`; the new financial values will continue to use Decimal and `NUMERIC`, never floating point.

The existing auth router, `require_roles` dependencies, modular v1 router, SQLAlchemy model registry, Alembic `Base.metadata`, real PostgreSQL test fixture, and Celery app will be reused.
