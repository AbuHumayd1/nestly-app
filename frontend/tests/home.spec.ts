import { test, expect } from '@playwright/test';
test('foundation landing page', async ({page}) => {
  await page.goto('/');
  await expect(page.getByRole('heading', {name:/A little closer to home\s*\./})).toBeVisible();
});
