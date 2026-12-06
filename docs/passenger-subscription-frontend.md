# Passenger subscription and billing frontend

## Routes

All routes are nested under the existing passenger-only `ProtectedRoute`:

| Route | Purpose |
| --- | --- |
| `/passenger/subscriptions` | Compare backend-listed active plans and open checkout. |
| `/passenger/subscriptions/checkout/:planId` | Review the selected plan, create a pending subscription, and submit its invoice to the configured development payment simulator. |
| `/passenger/subscriptions/manage` | View the current subscription, server-calculated ride allowance and supported management actions. |
| `/passenger/subscriptions/billing` | View invoice and charge-attempt history for the passenger's own subscriptions. |
| `/passenger/subscriptions/family` | View and manage family membership for an owned family-enabled subscription. |

The passenger navigation includes a Subscriptions link. Route protection is a usability boundary only; the backend continues to enforce authorization.

## Backend API integrations

The pages use the existing authenticated `apiRequest` function from `AuthContext` and TanStack Query hooks in `frontend/src/features/subscriptions/api.ts`. They do not create a separate client.

| Backend operation | Frontend use |
| --- | --- |
| `GET /api/v1/billing/plans` | Active plan listing and plan comparisons. Prices, allowance, benefits, family configuration and currency come from the response. |
| `POST /api/v1/subscriptions` with `{ plan_id }` | Create a pending subscription. |
| `GET /api/v1/subscriptions/me` | Find subscriptions owned by the signed-in passenger. |
| `GET /api/v1/subscriptions/{subscription_id}` | Refresh server status during checkout. |
| `POST /api/v1/billing/invoices/{invoice_id}/payments` with `Idempotency-Key` | Submit payment to the backend simulator. The frontend does not send payment credentials. |
| `GET /api/v1/subscriptions/{subscription_id}/invoices` | Load invoice totals and billing dates. |
| `GET /api/v1/subscriptions/{subscription_id}/payments` | Load the payment attempts returned by the billing service. |
| `GET /api/v1/subscriptions/{subscription_id}/usage` | Display server-calculated allowance, used, reserved, remaining and period values. |
| `POST /api/v1/subscriptions/{subscription_id}/pause` | Pause a subscription. |
| `POST /api/v1/subscriptions/{subscription_id}/resume` | Resume a subscription. |
| `POST /api/v1/subscriptions/{subscription_id}/cancel` with `{ cancel_at_period_end, reason }` | Cancel now or at period end, as supported by the service. A reason is required in the UI. |
| `POST /api/v1/subscriptions/{subscription_id}/plan` with `{ plan_id }` | Schedule a plan change at the next renewal. |
| `GET /api/v1/subscriptions/{subscription_id}/family` | Load family membership records. |
| `POST /api/v1/subscriptions/{subscription_id}/family` with `{ dependent_user_id }` | Add an eligible dependent. Backend verifies caregiver relationship, permission and capacity. |
| `DELETE /api/v1/subscriptions/{subscription_id}/family/{dependent_user_id}` | Remove a dependent. |

Query keys are centralized under `subscriptionKeys`. Successful mutations invalidate the owner's subscription list and, where applicable, its detail, usage, invoice, payment and family queries. Error UI distinguishes session expiry, forbidden access, not found, validation errors and service errors while displaying safe backend messages.

## Checkout and demo payment

Checkout presents the selected plan's live server price and terms, then creates a pending subscription to obtain its invoice. It submits the invoice payment request with a client-generated idempotency key. If the backend reports a failed attempt, a retry uses a new key; while a request is pending, the submit control is disabled.

The checkout prominently states **“DEMO PAYMENT — NO REAL MONEY WILL BE CHARGED.”** The page never requests card numbers, CVV, UPI PINs or banking credentials. Payment initiated/pending/failed/successful states follow the API response. A successful transaction is not presented as an active subscription until a follow-up subscription read reports the active status.

## Subscription, allowance and family behavior

- Pause, resume and cancellation are confirmed before sending. Cancellation requires a reason and exposes the backend-supported immediate/period-end choice.
- Plan changes are described as scheduled for the next renewal, matching the backend API.
- Allowance figures are displayed directly from the usage endpoint. The UI notes that assignment acceptance may reserve usage and eligible cancellation may release it; completion finalization is not implemented.
- Family membership is owner-managed. The backend must approve the dependent's existing caregiver relationship and booking permission. The UI requests a dependent user ID because the backend has no invitation delivery service; it does not expose another member's bookings or the owner's invoices to dependents.

## Known backend limitations

- Payment uses a development simulator; no real payment provider or card collection is integrated.
- Invoice PDF generation/email delivery is not available; invoices are shown as structured details.
- Family APIs return account/profile identifiers rather than display names and do not expose per-dependent usage summaries.
- Ride completion allowance finalization is not supported by the current ride lifecycle.
- The service returns payment attempts as currently implemented (charge records); the frontend does not fabricate refunds or missing transaction history.

## Manual testing

1. Start the backend and frontend using the repository's normal development commands, configure `VITE_API_BASE_URL` for the local API, and sign in with a passenger account.
2. Open `/passenger/subscriptions`; compare the plans returned by the backend and check an empty-plan state if none are active.
3. Choose a plan, verify the demo warning and invoice summary, then create the pending subscription.
4. Submit the simulator payment. Confirm the displayed result follows the configured simulator response; a success result should only show activation after the API reports the subscription active.
5. Visit Manage, Billing, and Family. Verify that data is account-specific and that pause/resume/cancel/plan change/family mutations return backend-confirmed feedback.
6. Try the same routes as a non-passenger and verify redirection. Use backend authorization to validate forbidden owner/member operations.

Automated checkout coverage is in `frontend/e2e/subscriptions.spec.ts`; its network stubs are Playwright test fixtures and are not used by production pages.
