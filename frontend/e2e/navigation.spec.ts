import { expect, test } from '@playwright/test';

test('visitor can navigate from the landing page to the dashboard', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: /your journey/i })).toBeVisible();
  await page.getByRole('link', { name: /explore your dashboard/i }).click();
  await expect(page).toHaveURL(/dashboard$/);
  await expect(page.getByRole('heading', { name: /good to have you here/i })).toBeVisible();
});
