import { expect, test } from '@playwright/test';

test('authenticated passenger opens notification centre, marks read and changes preference', async ({ page }) => {
  let isRead = false;
  let reminders = true;
  await page.route('**/api/v1/auth/refresh', (route) => route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ access_token: 'e2e-token', token_type: 'bearer', expires_in: 600 }) }));
  await page.route('**/api/v1/auth/me', (route) => route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ id: 'passenger-e2e', full_name: 'Avery Passenger', email: 'avery@example.test', phone_number: null, status: 'active', roles: ['passenger'] }) }));
  await page.route('**/api/v1/notifications/unread-count', (route) => route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ unread_count: isRead ? 0 : 1 }) }));
  await page.route('**/api/v1/notifications?**', (route) => route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ items: [{ id: 'n-e2e', category: 'booking', event_type: 'booking.created', title: 'Ride request received', message: 'Your ride request was received.', related_entity_type: 'booking', related_entity_id: 'booking-e2e', read_at: isRead ? '2026-12-01T12:00:00Z' : null, created_at: '2026-12-01T11:00:00Z' }], total: 1, limit: 50, offset: 0 }) }));
  await page.route('**/api/v1/notifications/n-e2e/read', async (route) => { isRead = true; await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ id: 'n-e2e', category: 'booking', event_type: 'booking.created', title: 'Ride request received', message: 'Your ride request was received.', related_entity_type: 'booking', related_entity_id: 'booking-e2e', read_at: '2026-12-01T12:00:00Z', created_at: '2026-12-01T11:00:00Z' }) }); });
  await page.route('**/api/v1/notifications/preferences', async (route) => {
    if (route.request().method() === 'PATCH') reminders = (route.request().postDataJSON() as { reminders: boolean }).reminders;
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ in_app_enabled: true, email_enabled: false, booking_updates: true, assignment_updates: true, billing_updates: true, reminders, updated_at: '2026-12-01T00:00:00Z' }) });
  });

  await page.goto('/dashboard');
  const bell = page.getByRole('button', { name: /notifications/i });
  await expect(bell).toBeVisible();
  await bell.click();
  await expect(page.getByText('Your ride request was received.')).toBeVisible();
  await page.getByRole('link', { name: 'View all', exact: true }).click();
  await expect(page).toHaveURL(/notifications$/);
  await expect(page.getByRole('heading', { name: 'Notifications', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Mark as read' }).click();
  await expect(page.getByRole('button', { name: 'Mark all as read' })).toBeDisabled();
  await page.getByRole('link', { name: 'Notification preferences' }).click();
  await expect(page.getByRole('heading', { name: 'Notification preferences' })).toBeVisible();
  await page.getByRole('checkbox', { name: /ride reminders/i }).click();
  await expect.poll(() => reminders).toBe(false);
});
