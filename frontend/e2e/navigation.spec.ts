import { expect, test } from '@playwright/test';

test('visitor can open passenger registration from the landing page', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: /your journey/i })).toBeVisible();
  await page.getByRole('link', { name: 'Get started' }).first().click();
  await expect(page).toHaveURL(/register$/);
  await expect(page.getByRole('heading', { name: /create your account/i })).toBeVisible();
});

test('unauthenticated visitors cannot open the admin matching dashboard', async ({ page }) => {
  await page.route('**/api/v1/auth/refresh', (route) => route.fulfill({ status: 401, contentType: 'application/json', body: JSON.stringify({ detail: 'Not authenticated.' }) }));
  await page.goto('/admin/matching');
  await expect(page).toHaveURL(/login$/);
  await expect(page.getByRole('heading', { name: /sign in to your space/i })).toBeVisible();
});
