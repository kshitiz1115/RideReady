# Admin subscription and billing dashboard

## Routes

Routes are nested beneath the existing `ProtectedRoute roles={['admin']}` boundary:

| Route | Purpose |
| --- | --- |
| `/admin/billing` | Billing overview, bounded record metrics, renewal count and recent audit events. |
| `/admin/billing/plans` | List, create, edit, activate and deactivate subscription plans. |
| `/admin/billing/subscriptions` | Search and filter the returned subscription list. |
| `/admin/billing/subscriptions/:subscriptionId` | Inspect a subscription snapshot with related returned invoices and transactions. |
| `/admin/billing/payments` | Search/filter payment and refund transaction rows. |
| `/admin/billing/refunds` | Request eligible partial/full refunds through the existing admin refund service. |
| `/admin/billing/invoices` | Search/filter returned invoice records. |
| `/admin/billing/invoices/:invoiceId` | Inspect invoice amounts, periods, line items and associated transactions. |
| `/admin/billing/renewals` | View the server-provided due-renewal count and subscription renewal timestamps. |
| `/admin/billing/audit` | Search backend billing audit events and safe reason metadata. |

Admin navigation exposes Billing only to accounts with the admin role. The backend remains the authorization authority for all requests.

## Backend endpoints reused

All paths below are relative to `/api/v1`.

| Operation | Endpoint |
| --- | --- |
| List plans including inactive | `GET /admin/billing/plans` |
| Create plan | `POST /admin/billing/plans` |
| Patch plan | `PATCH /admin/billing/plans/{plan_id}` |
| List latest subscription records | `GET /admin/billing/subscriptions` |
| List latest invoice records | `GET /admin/billing/invoices` |
| List latest payment/refund transactions | `GET /admin/billing/payments` |
| Submit a refund | `POST /admin/billing/payments/{transaction_id}/refund` with `{ amount, reason }` and `Idempotency-Key` |
| List billing audit events | `GET /admin/billing/audit-events` |
| Get due-renewal count | `GET /admin/billing/renewals` |

Typed response models reuse the passenger billing response structures for plans, subscriptions, invoices and transactions, with the backend's `BillingAuditRead` and `{ due: number }` renewal result. Authenticated requests use the existing `AuthContext` API client. TanStack Query keys and mutations are defined in `frontend/src/features/admin-billing/api.ts`; successful plan and refund mutations invalidate the related admin billing datasets.

## Behavior and safeguards

- Overview counts and payment totals are computed only from records returned by the list endpoints. A clear warning states that each list is capped at 500 and those statistics are not complete ledger totals. The due count is the exact count returned by its dedicated endpoint.
- Successful original charge amounts and successful refunds are reported separately and grouped by currency. Failed or pending attempts are not counted as collected revenue.
- Plans use the actual `PlanWrite` and `PlanPatch` fields. Price and allowance changes apply to new subscriptions; subscription price/benefit snapshots are shown unchanged. The current plan patch service ignores `null` values, so the UI blocks clearing a non-null ride allowance to unlimited rather than reporting a false success.
- Subscription/invoice detail pages resolve IDs from the returned capped admin lists because there is no separate admin detail endpoint. Only the account UUID is exposed in subscription records; the admin response does not provide customer display/contact information.
- No admin usage or family-member detail endpoint exists. Subscription allowance and family configuration snapshots are displayed; per-member usage is unavailable.
- Refund eligibility and remaining balance shown by the UI are advisory. The backend rechecks charge status and refundable amount under transaction locking and records the required reason. The UI disables submission while pending, supplies an idempotency key, reuses it after uncertain transport errors, and withholds a charge from refund selection while a pending refund record is returned. Backend validation remains authoritative.
- The prominent payment disclosure is **“DEMO PAYMENT PROVIDER — NO REAL MONEY IS BEING PROCESSED.”** The current provider is a simulator. Refund outcomes do not move real funds; no payment credentials are collected.
- Renewal APIs return only a due count, not a queue of due subscription IDs, renewal history or processing results. Renewal dates shown in the dashboard are informational fields from the latest subscription records. The interface provides no manual renewal action; Celery's existing renewal task is the supported workflow.
- Audit event details are not dumped wholesale. Only a string `reason` is surfaced, along with event IDs, record references, actor ID and timestamp. Events are never synthesized.
- The admin billing API has no server pagination, search/filter parameters, CSV export, invoice PDF generation or email delivery. Client filtering is limited to the latest 500 rows returned by each list.
- There are no admin subscription pause/resume/cancel operations in the current API, so the dashboard does not offer direct lifecycle mutation controls.

## Testing

From `frontend/`:

```powershell
npm test -- --run
npm run build
npm run test:e2e
```

The unit tests use API fixtures. Playwright mocks the documented API responses to verify admin navigation, plan creation, subscription details and the simulated refund workflow. These tests do not demonstrate live provider processing.

## Manual verification

1. Start the existing API and frontend, configure the frontend's existing `VITE_API_BASE_URL`, and sign in with a provisioned administrator account.
2. Open `/admin/billing`; compare the simulator disclosure, bounded list metrics and due count with backend responses.
3. Create or edit a plan and toggle its availability. Verify changes through `GET /api/v1/admin/billing/plans`; existing subscription snapshots should remain unchanged.
4. Open Subscriptions, Payments and Invoices to inspect records returned by the admin APIs; use filters and open details.
5. On Refunds, select a successful charge, enter an amount no greater than the displayed estimate and a reason, then confirm. Compare the shown result and audit event with backend data. The action is simulated and does not move money.
6. Open Renewals and Audit. Confirm the renewal page only reports the available count and that no manual processing action is exposed.
7. Sign in as a passenger or driver and verify `/admin/billing` redirects away without requesting admin billing records.

No backend changes or database migrations were needed for this frontend milestone.
