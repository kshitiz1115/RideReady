import { expect, test, type Page } from '@playwright/test';

const incident = {
  id: 'incident-1234',
  incident_reference: 'SOS-ABC123',
  status: 'active',
  incident_type: 'medical assistance',
  description: 'Passenger requested help',
  ride_type: 'occurrence',
  ride_id: 'ride-occurrence-123',
  driver_profile_id: 'driver-profile-123',
  latitude: 37.7,
  longitude: -122.4,
  occurred_at: '2026-12-07T10:00:00Z',
  created_at: '2026-12-07T10:00:00Z',
  updated_at: '2026-12-07T10:00:00Z',
  status_history: [{
    previous_status: null,
    status: 'active',
    actor_user_id: 'user-actor-123',
    reason: 'SOS activated',
    created_at: '2026-12-07T10:00:00Z',
  }],
};

function user(roles: string[]) {
  return { id: 'user-1', full_name: 'Alex Admin', email: 'admin@example.test', phone_number: null, status: 'active', roles };
}

async function mockApi(page: Page, roles: string[] | null, options?: { recordAdmin?: { called: boolean } }) {
  let current = structuredClone(incident);
  await page.route('**/api/v1/**', async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname.replace('/api/v1/', '');
    const method = request.method();
    if (path === 'auth/refresh' && method === 'POST') {
      if (!roles) return route.fulfill({ status: 401, json: { error: { code: 'http_error', message: 'Not authenticated.' } } });
      return route.fulfill({ json: { access_token: 'e2e-token', token_type: 'bearer', expires_in: 900 } });
    }
    if (path === 'auth/me') return route.fulfill({ json: user(roles ?? []) });
    if (path === 'notifications/unread-count') return route.fulfill({ json: { unread_count: 0 } });
    if (path.startsWith('bookings/') || path === 'recurring-bookings') return route.fulfill({ json: [] });
    if (path.startsWith('admin/emergency')) {
      if (options?.recordAdmin) options.recordAdmin.called = true;
      if (path.startsWith('admin/emergency/incidents/') && path.endsWith('/status') && method === 'PATCH') {
        const body = request.postDataJSON() as { status: string; reason?: string };
        current = {
          ...current,
          status: body.status,
          status_history: [...current.status_history, {
            previous_status: current.status,
            status: body.status,
            actor_user_id: 'user-1',
            reason: body.reason ?? null,
            created_at: '2026-12-07T10:10:00Z',
          }],
        };
        return route.fulfill({ json: current });
      }
      if (path === 'admin/emergency/incidents/incident-1234') return route.fulfill({ json: current });
      if (path === 'admin/emergency/incidents') {
        const status = url.searchParams.get('status');
        const reference = url.searchParams.get('reference');
        const matches = (!status || current.status === status) && (!reference || current.incident_reference.toLowerCase() === reference.toLowerCase());
        return route.fulfill({ json: { items: matches ? [current] : [], total: matches ? 1 : 0, limit: 30, offset: Number(url.searchParams.get('offset') ?? 0) } });
      }
    }
    return route.fulfill({ status: 404, json: { error: { code: 'http_error', message: `Unmocked request: ${method} ${path}` } } });
  });
}

test('visitors and non-admin accounts cannot open emergency response', async ({ page }) => {
  await mockApi(page, null);
  await page.goto('/admin/emergency/incidents');
  await expect(page).toHaveURL(/login$/);
  await expect(page.getByRole('heading', { name: /sign in to your space/i })).toBeVisible();

  const adminCalls = { called: false };
  await mockApi(page, ['passenger'], { recordAdmin: adminCalls });
  await page.goto('/admin/emergency/incidents');
  await expect(page).toHaveURL(/dashboard$/);
  await expect(page.getByRole('link', { name: 'Emergency response' })).toHaveCount(0);
  expect(adminCalls.called).toBe(false);

  await mockApi(page, ['driver'], { recordAdmin: adminCalls });
  await page.goto('/admin/emergency/incidents/incident-1234');
  await expect(page).toHaveURL(/dashboard$/);
  await expect(page.getByRole('heading', { name: /Welcome, Alex/ })).toBeVisible();
  expect(adminCalls.called).toBe(false);
});

test('admin reviews, acknowledges, and resolves an incident', async ({ page }) => {
  await mockApi(page, ['admin']);
  await page.goto('/admin/emergency/incidents');
  await expect(page.getByRole('link', { name: 'Emergency response' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'SOS-ABC123' })).toBeVisible();
  await expect(page.getByText('Passenger requested help')).toBeVisible();
  await page.getByLabel('Status').selectOption('acknowledged');
  await expect(page.getByRole('heading', { name: 'No matching incidents' })).toBeVisible();
  await page.getByLabel('Status').selectOption('all');
  await page.getByLabel('Incident reference (exact)').fill('SOS-ABC123');
  await page.getByRole('button', { name: 'Search incidents' }).click();
  await page.getByRole('link', { name: 'SOS-ABC123' }).click();
  await expect(page.getByText('SOS activated')).toBeVisible();
  await expect(page.getByText(/37\.700000, -122\.400000/)).toBeVisible();
  await expect(page.getByText(/Passenger identity is not returned/)).toBeVisible();
  await page.getByRole('button', { name: 'Acknowledge incident' }).click();
  await expect(page.locator('.emergency-admin-status')).toHaveText('acknowledged');
  await expect(page.getByRole('button', { name: 'Acknowledge incident' })).toHaveCount(0);
  const resolve = page.getByRole('button', { name: 'Resolve incident' });
  await expect(resolve).toBeDisabled();
  await page.getByLabel('Resolution reason (required)').fill('Passenger safe; response completed');
  await resolve.click();
  await expect(page.getByRole('alertdialog', { name: 'Resolve this incident?' })).toBeVisible();
  await page.getByRole('button', { name: 'Confirm resolution' }).click();
  await expect(page.locator('.emergency-admin-history').getByText('Passenger safe; response completed')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Resolve incident' })).toHaveCount(0);
});
