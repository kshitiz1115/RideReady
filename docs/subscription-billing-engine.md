# MobilityMate subscription and billing engine

## Architecture

The module extends the existing `SubscriptionPlan`, `Subscription`, `Invoice`, and
`PaymentTransaction` tables. `SubscriptionMember` links an owner subscription to
dependents through a previously approved caregiver relationship. `SubscriptionUsage`
tracks reserved, finalized, and released ride units. `BillingAuditEvent` records
financial and lifecycle actions. Money is stored as `NUMERIC(12,2)`/`Decimal`; no
client-provided amount or payment outcome is trusted.

The only provider currently implemented is a deterministic **simulator**. It does not
contact a payment network, store payment credentials, or charge money. Production
startup rejects the simulated provider; a real gateway adapter, secrets, webhook
signature verification, and operational review are still required before production.
Tax is deliberately zero and identified as unconfigured in invoice metadata; no tax
rate is assumed.

```mermaid
stateDiagram-v2
    [*] --> pending: subscribe / issue invoice
    pending --> active: successful initial payment
    pending --> pending: failed or pending payment
    active --> paused: owner pauses
    paused --> active: owner resumes / shift period by pause duration
    active --> past_due: renewal payment fails
    past_due --> grace_period: retry policy applies
    grace_period --> active: retry succeeds
    grace_period --> expired: grace expires
    active --> cancelled: period-end cancellation takes effect
    active --> active: plan change scheduled, applied after successful renewal
```

## Routes

All paths below are prefixed with `/api/v1`.

| Route | Permission | Purpose |
|---|---|---|
| `GET /billing/plans` | Public | List active plans |
| `POST /subscriptions` | Passenger/caregiver account | Start a pending subscription and issue the initial invoice |
| `GET /subscriptions/me` | Passenger/caregiver | List owned subscriptions |
| `GET /subscriptions/{id}` | Owner; active dependent for safe summary | Read subscription summary |
| `POST /subscriptions/{id}/pause`, `/resume`, `/cancel` | Owner | Lifecycle actions (cancel is at period end) |
| `POST /subscriptions/{id}/plan` | Owner | Schedule a plan change for next renewal |
| `GET /subscriptions/{id}/invoices` | Owner only | List financial documents |
| `GET /billing/invoices/{id}` | Owner only | Read invoice |
| `POST /billing/invoices/{id}/payments` | Owner only | Simulated charge; requires `Idempotency-Key` |
| `GET /subscriptions/{id}/payments` | Owner only | Read charge attempts (not exposed to family members) |
| `GET /subscriptions/{id}/usage` | Owner or active family member | Allowance summary only |
| `GET/POST /subscriptions/{id}/family` | Owner | Read/add approved caregiver-linked dependents |
| `DELETE /subscriptions/{id}/family/{user_id}` | Owner | Revoke a family membership |
| `POST /admin/billing/plans`, `PATCH /admin/billing/plans/{id}` | Admin | Create or version plan terms; existing snapshots stay unchanged |
| `GET /admin/billing/plans`, `/admin/billing/subscriptions`, `/admin/billing/invoices`, `/admin/billing/payments`, `/admin/billing/audit-events` | Admin | Administrative lists and audit history |
| `POST /admin/billing/payments/{id}/refund` | Admin | Refund up to remaining successful charge amount; requires idempotency key |
| `GET /admin/billing/renewals` | Admin | Count due renewals |

Schemas are defined in `backend/app/schemas/billing.py`; handlers are in
`backend/app/api/v1/routes/billing.py` and lifecycle/payment logic in
`backend/app/services/billing.py`.

## Pricing, payment, and refunds

Subscription plan terms are copied onto the subscription when it is created. Invoices
contain immutable amounts, currency, service period, tax metadata and line-item
snapshots. Issued invoice financial columns are protected by a PostgreSQL trigger.
The provider reference and the stored idempotency key are unique; amount and currency
come from the invoice. The pending attempt is persisted before the provider call.
Repeated requests with the same key return the prior transaction. Failed attempts may
be retried with a new key; an unresolved pending attempt blocks duplicate charges.

Refunds use a separate transaction linked to the original charge. The sum of
successful refunds cannot exceed the original charge. No automatic refund is issued
when a subscription is cancelled. Payment attempt details and provider errors exposed
to clients are sanitized.

## Family plans and usage

Only the subscription owner may manage family members or view billing history. A
dependent must have a passenger profile and an active caregiver relationship where
the owner has `manage_bookings` or `full` permission. The plan's snapshotted dependent
limit is enforced under a subscription row lock. Family members can see only their
allowance summary, not invoices, transactions, or owner contact/payment data.

A ride may optionally select a subscription ID. The API verifies that it is active,
within its paid period, and owned by the passenger or an active family member. Usage
is reserved after driver assignment acceptance, with uniqueness on booking/occurrence
preventing duplicate reservations. Cancellation releases a reservation. The existing
booking model does not yet provide a supported ride-completion operation, so automatic
finalization at completion is not wired yet; rides without a subscription remain
unchanged.

## Renewal and retries

Celery Beat schedules `app.tasks.billing.process_due_renewals` at
`BILLING_RENEWAL_INTERVAL_SECONDS`. A worker must run alongside Beat. Renewal invoices
are unique by subscription and period; worker selection uses `FOR UPDATE SKIP LOCKED`,
and payment attempts use deterministic invoice/attempt idempotency keys. Failed renewals
enter the grace/retry path; expiry occurs after the configured grace period.

Configuration in `.env` (see `.env.example`):

- `BILLING_PAYMENT_PROVIDER=simulated` (local development only)
- `BILLING_SIMULATED_OUTCOME=succeeded|failed|pending` (development/testing only)
- `BILLING_GRACE_PERIOD_DAYS`
- `BILLING_RETRY_DELAYS_DAYS` (day offsets, e.g. `[1,3,5]`)
- `BILLING_RENEWAL_INTERVAL_SECONDS`

Start the backend from `backend/`, then start a Celery worker and Beat process using
the project's `celery_app`:

```powershell
celery -A app.tasks.celery_app.celery_app worker --loglevel=info
celery -A app.tasks.celery_app.celery_app beat --loglevel=info
```

## Migration

The additive migration is `7f42b61d0ae1`, following `8b739bc1de42`. Apply it with
`alembic upgrade head` from `backend/`. It does not drop or recreate existing tables.
The downgrade removes the new structures and therefore removes data recorded in those
new columns/tables; it intentionally does not remove added PostgreSQL enum labels.

## Limitations requiring follow-up

- No real payment processor, webhook, stored payment method, dispute handling, or
  gateway reconciliation exists.
- No tax calculation or jurisdiction rules are configured.
- No invoice PDF generation or email delivery exists.
- Ride usage finalization needs a ride completion lifecycle/API.
- Existing data is retained. Historical plans/subscriptions are backfilled with current
  plan terms; these are best-effort snapshots because prior billed terms are unavailable.
- Admin list endpoints are currently bounded to the latest 500 records and do not yet
  expose filters/cursors. Subscription creation returns pending status; clients should
  fetch its invoice list and initiate payment explicitly.
