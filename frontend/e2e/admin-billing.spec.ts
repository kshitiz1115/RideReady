import { expect, test } from '@playwright/test';

const plan = {
  id: 'plan-admin-1', name: 'Access Monthly', description: 'Accessible monthly rides.', price: '29.50', currency: 'USD',
  billing_cycle: 'monthly', billing_cycle_count: 1, ride_allowance: 12, is_family_plan: false,
  max_dependents: 0, shared_ride_allowance: true, benefits: ['Priority support'], version: 1,
  is_active: true, created_at: '2026-12-01T00:00:00Z', updated_at: '2026-12-01T00:00:00Z',
};
const subscription = {
  id: 'subscription-admin-1', user_id: 'passenger-account-1', plan_id: plan.id, pending_plan_id: null, status: 'active',
  started_at: '2026-11-01T00:00:00Z', current_period_start: '2026-12-01T00:00:00Z', current_period_end: '2027-01-01T00:00:00Z',
  next_renewal_at: '2027-01-01T00:00:00Z', cancel_at_period_end: false, cancelled_at: null, cancellation_effective_at: null,
  paused_at: null, resumed_at: null, grace_until: null, retry_count: 0, price_snapshot: '29.50', currency_snapshot: 'USD',
  billing_cycle_snapshot: 'monthly', billing_cycle_count_snapshot: 1, ride_allowance_snapshot: 12, family_enabled_snapshot: false,
  max_dependents_snapshot: 0, shared_ride_allowance_snapshot: true, created_at: '2026-11-01T00:00:00Z', updated_at: '2026-12-01T00:00:00Z',
};
const invoice = {
  id: 'invoice-admin-1', subscription_id: subscription.id, invoice_number: 'MM-ADMIN-001', status: 'paid',
  subtotal: '29.50', tax_amount: '0.00', total_amount: '29.50', currency: 'USD', issued_at: '2026-12-01T00:00:00Z', due_at: '2026-12-08T00:00:00Z', paid_at: '2026-12-02T00:00:00Z',
  period_start: '2026-12-01T00:00:00Z', period_end: '2027-01-01T00:00:00Z', line_items: [], tax_details: { configured: false }, created_at: '2026-12-01T00:00:00Z',
};
const charge = {
  id: 'payment-admin-1', invoice_id: invoice.id, original_transaction_id: null, transaction_type: 'charge', status: 'succeeded',
  amount: '29.50', currency: 'USD', provider: 'simulated', provider_reference: 'sim_charge_admin', processed_at: '2026-12-02T00:00:00Z',
  attempt_number: 1, payment_method_category: null, failure_code: null, failure_description: null, is_simulated: true, created_at: '2026-12-02T00:00:00Z',
};

async function mockAdminApi(page: import('@playwright/test').Page) {
  let refundResponse: Record<string, unknown> | null = null;
  await page.route('**/api/v1/**', async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace('/api/v1/', '');
    const method = request.method();
    if (path === 'auth/refresh' && method === 'POST') return route.fulfill({ json: { access_token: 'admin-e2e-token', token_type: 'bearer', expires_in: 900 } });
    if (path === 'auth/me') return route.fulfill({ json: { id: 'admin-1', full_name: 'Admin One', email: 'admin@example.test', phone_number: null, status: 'active', roles: ['admin'] } });
    if (path === 'admin/billing/plans' && method === 'GET') return route.fulfill({ json: [plan] });
    if (path === 'admin/billing/plans' && method === 'POST') return route.fulfill({ status: 201, json: plan });
    if (path === `admin/billing/plans/${plan.id}` && method === 'PATCH') return route.fulfill({ json: { ...plan, ...request.postDataJSON() } });
    if (path === 'admin/billing/subscriptions') return route.fulfill({ json: [subscription] });
    if (path === 'admin/billing/invoices') return route.fulfill({ json: [invoice] });
    if (path === 'admin/billing/payments') return route.fulfill({ json: refundResponse ? [charge, refundResponse] : [charge] });
    if (path === 'admin/billing/audit-events') return route.fulfill({ json: [] });
    if (path === 'admin/billing/renewals') return route.fulfill({ json: { due: 1 } });
    if (path === `admin/billing/payments/${charge.id}/refund` && method === 'POST') {
      refundResponse = { ...charge, id: 'refund-admin-1', transaction_type: 'refund', original_transaction_id: charge.id, status: 'pending', amount: request.postDataJSON().amount };
      return route.fulfill({ status: 201, json: refundResponse });
    }
    return route.fulfill({ status: 404, json: { detail: `Unmocked admin billing E2E request: ${method} ${path}` } });
  });
}

test('admin navigation, billing overview, plan management and subscription details', async ({ page }) => {
  await mockAdminApi(page);
  await page.goto('/admin/billing');
  await expect(page.getByRole('link', { name: 'Billing' })).toBeVisible();
  await expect(page.getByText('Due renewal count', { exact: true })).toBeVisible();
  await page.getByRole('link', { name: 'Plans', exact: true }).click();
  await expect(page.getByText('Subscription plans', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Create plan' }).click();
  const editor = page.getByRole('dialog');
  await editor.getByLabel('Plan name').fill('Mobility Plus');
  await editor.getByLabel('Price').fill('45.00');
  await editor.getByRole('button', { name: 'Create plan' }).click();
  await page.getByRole('link', { name: 'Subscriptions', exact: true }).click();
  await page.locator(`a[href="/admin/billing/subscriptions/${subscription.id}"]`).click();
  await expect(page.getByRole('heading', { name: 'Access Monthly' })).toBeVisible();
  await expect(page.getByText('passenger-account-1')).toBeVisible();
});

test('admin refund uses simulator disclosure, mandatory reason and backend result', async ({ page }) => {
  await mockAdminApi(page);
  await page.goto('/admin/billing/refunds');
  await expect(page.getByText('DEMO PAYMENT PROVIDER — NO REAL MONEY IS BEING PROCESSED.')).toBeVisible();
  await page.getByRole('button', { name: 'Issue refund' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel(/Refund amount/).fill('10.00');
  await dialog.getByLabel('Reason (required)').fill('Service adjustment');
  await dialog.getByRole('button', { name: 'Submit simulated refund' }).click();
  await expect(page.getByRole('status')).toContainText('Backend refund response: pending');
});

test('passenger role is redirected from admin billing routes', async ({ page }) => {
  await page.route('**/api/v1/auth/refresh', (route) => route.fulfill({ status: 200, json: { access_token: 'passenger-token', token_type: 'bearer', expires_in: 900 } }));
  await page.route('**/api/v1/auth/me', (route) => route.fulfill({ json: { id: 'passenger-1', full_name: 'Passenger', email: 'passenger@example.test', phone_number: null, status: 'active', roles: ['passenger'] } }));
  await page.goto('/admin/billing');
  await expect(page).toHaveURL(/dashboard$/);
});
