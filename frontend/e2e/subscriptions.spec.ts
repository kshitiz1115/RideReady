import { expect, test } from '@playwright/test';

test('passenger can browse a plan and complete the backend-simulated checkout flow', async ({ page }) => {
  const planId = 'plan-accessible-monthly';
  const subscriptionId = 'subscription-demo-1';
  const invoiceId = 'invoice-demo-1';
  let paymentSucceeded = false;

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace('/api/v1/', '');
    const method = request.method();
    const plan = {
      id: planId, name: 'Accessible Monthly', description: 'Accessible journeys for the month.',
      price: '29.50', currency: 'USD', billing_cycle: 'monthly', billing_cycle_count: 1,
      ride_allowance: 12, is_family_plan: true, max_dependents: 3, shared_ride_allowance: true,
      benefits: ['Priority accessible vehicle matching'], version: 1, is_active: true,
      created_at: '2026-12-01T00:00:00Z', updated_at: '2026-12-01T00:00:00Z',
    };
    const subscription = {
      id: subscriptionId, user_id: 'passenger-1', plan_id: planId, pending_plan_id: null,
      status: paymentSucceeded ? 'active' : 'pending', started_at: null,
      current_period_start: '2026-12-07T00:00:00Z', current_period_end: '2027-01-07T00:00:00Z',
      next_renewal_at: '2027-01-07T00:00:00Z', cancel_at_period_end: false,
      cancelled_at: null, cancellation_effective_at: null, paused_at: null, resumed_at: null,
      grace_until: null, retry_count: 0, price_snapshot: '29.50', currency_snapshot: 'USD',
      billing_cycle_snapshot: 'monthly', billing_cycle_count_snapshot: 1, ride_allowance_snapshot: 12,
      family_enabled_snapshot: true, max_dependents_snapshot: 3, shared_ride_allowance_snapshot: true,
      created_at: '2026-12-07T00:00:00Z', updated_at: '2026-12-07T00:00:00Z',
    };
    const invoice = {
      id: invoiceId, subscription_id: subscriptionId, invoice_number: 'MM-DEMO-001', status: paymentSucceeded ? 'paid' : 'open',
      subtotal: '29.50', tax_amount: '0.00', total_amount: '29.50', currency: 'USD',
      issued_at: '2026-12-07T00:00:00Z', due_at: '2026-12-14T00:00:00Z',
      paid_at: paymentSucceeded ? '2026-12-07T00:01:00Z' : null,
      period_start: '2026-12-07T00:00:00Z', period_end: '2027-01-07T00:00:00Z',
      line_items: [], tax_details: { configured: false }, created_at: '2026-12-07T00:00:00Z',
    };

    if (path === 'auth/refresh' && method === 'POST') {
      return route.fulfill({ json: { access_token: 'e2e-access-token', token_type: 'bearer', expires_in: 900 } });
    }
    if (path === 'auth/me' && method === 'GET') {
      return route.fulfill({ json: { id: 'passenger-1', full_name: 'Avery Passenger', email: 'avery@example.test', phone_number: null, status: 'active', roles: ['passenger'] } });
    }
    if (path === 'billing/plans' && method === 'GET') return route.fulfill({ json: [plan] });
    if (path === 'subscriptions/me' && method === 'GET') return route.fulfill({ json: paymentSucceeded ? [subscription] : [] });
    if (path === 'subscriptions' && method === 'POST') return route.fulfill({ status: 201, json: subscription });
    if (path === `subscriptions/${subscriptionId}` && method === 'GET') return route.fulfill({ json: subscription });
    if (path === `subscriptions/${subscriptionId}/invoices` && method === 'GET') return route.fulfill({ json: [invoice] });
    if (path === `subscriptions/${subscriptionId}/payments` && method === 'GET') return route.fulfill({ json: [] });
    if (path === `billing/invoices/${invoiceId}/payments` && method === 'POST') {
      paymentSucceeded = true;
      return route.fulfill({ status: 201, json: {
        id: 'payment-demo-1', invoice_id: invoiceId, original_transaction_id: null, transaction_type: 'charge',
        status: 'succeeded', amount: '29.50', currency: 'USD', provider: 'simulated',
        provider_reference: 'sim_charge_demo', processed_at: '2026-12-07T00:01:00Z', attempt_number: 1,
        payment_method_category: null, failure_code: null, failure_description: null,
        is_simulated: true, created_at: '2026-12-07T00:01:00Z',
      } });
    }
    return route.fulfill({ status: 404, json: { detail: `Unmocked E2E API request: ${method} ${path}` } });
  });

  await page.goto('/passenger/subscriptions');
  await expect(page.getByRole('link', { name: 'Subscriptions' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Accessible Monthly' })).toBeVisible();
  await page.getByRole('button', { name: /choose this plan/i }).click();
  await expect(page).toHaveURL(new RegExp(`/passenger/subscriptions/checkout/${planId}$`));
  await expect(page.getByText('DEMO PAYMENT — NO REAL MONEY WILL BE CHARGED.')).toBeVisible();
  await page.getByRole('button', { name: /create pending subscription/i }).click();
  await page.getByRole('button', { name: /submit demo payment/i }).click();
  await expect(page.getByText('Your subscription is active.')).toBeVisible();
});
