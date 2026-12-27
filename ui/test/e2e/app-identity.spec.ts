// SPDX-License-Identifier: Apache-2.0
import { expect, test } from '@playwright/test';
import { expectLive, liveHub, signIn } from './sample-hub';
import { DASH_URL, watchErrors } from './screens';

test('the Apps window and dock use the shared Notes and Home tiles in both themes', async ({ page }) => {
  const errors = watchErrors(page);
  await signIn(page);
  const hub = await liveHub(page, { spaces: true });
  await page.route('**/v1/builtin-apps', route => route.fulfill({ json: [
    { id: 'notes', name: 'Notes', route: '/apps/notes', state: 'existing', icon: 'NotePencil', color: '#6D55C0' },
  ] }));
  await page.route('**/v1/system-apps', route => route.fulfill({ json: [] }));
  await page.goto(`${DASH_URL}spaces-apps`);
  const catalogue = page.getByRole('region', { name: 'OneMind apps', exact: true });
  const dock = page.getByRole('navigation', { name: 'Main', exact: true });
  for (const theme of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme: theme });
    await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
    for (const [name, id] of [['Notes', 'notes'], ['Home', 'home']] as const) {
      const tile = catalogue.getByRole('link', { name, exact: true }).locator(`[data-hue="${id}"]`);
      const pinned = dock.getByRole('link', { name, exact: true }).locator(`[data-hue="${id}"]`);
      await expect(tile.locator('svg')).toBeVisible();
      await expect(pinned.locator('svg')).toBeVisible();
      const gradient = await tile.evaluate(element => getComputedStyle(element).backgroundImage);
      expect(gradient).toMatch(/^linear-gradient/);
      await expect(pinned).toHaveCSS('background-image', gradient);
    }
  }
  expectLive(hub);
  expect(errors.filter(error => !error.startsWith('console.error: Failed to load resource:'))).toEqual([]);
});
