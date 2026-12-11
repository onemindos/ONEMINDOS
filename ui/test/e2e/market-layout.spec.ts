// SPDX-License-Identifier: Apache-2.0
import { expect, test } from '@playwright/test';
import { DASH_SCREENS, open } from './screens';

for (const width of [1280, 1920, 375]) {
  test.describe(`Market detail at ${width}px`, () => {
    test.use({ viewport: { width, height: width === 375 ? 812 : 860 }, colorScheme: 'light' });
    test('keeps the app heading and installed-app actions visible', async ({ page }) => {
      await open(page, DASH_SCREENS.find(s => s.name === 'dash-market-uptime-kuma')!, 'light');
      const heading = page.getByRole('heading', { level: 1, name: 'Uptime Kuma', exact: true });
      await expect(heading).toBeVisible();
      expect((await heading.boundingBox())!.width).toBeGreaterThan(0);
      await expect(page.locator('.om-store-detail-cta').getByRole('button', { name: 'Open', exact: true })).toBeVisible();
      await expect(page.locator('.om-store-detail-cta').getByRole('link', { name: 'Manage', exact: true })).toBeVisible();
    });
  });
}
