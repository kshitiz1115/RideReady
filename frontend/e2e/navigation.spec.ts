import { expect, test } from '@playwright/test';

test('visitor can open passenger registration from the landing page', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: /your journey/i })).toBeVisible();
  await page.getByRole('link', { name: 'Get started' }).first().click();
  await expect(page).toHaveURL(/register$/);
  await expect(page.getByRole('heading', { name: /create your account/i })).toBeVisible();
});
