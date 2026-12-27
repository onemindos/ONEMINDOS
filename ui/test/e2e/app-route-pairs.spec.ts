// SPDX-License-Identifier: Apache-2.0
import { expect, test } from '@playwright/test';
import { expectLive, liveHub, signIn } from './sample-hub';
import { DASH_URL } from './screens';

for (const [id, title, paths] of [
  ['legacy', 'Legacy', ['apps/legacy', 'legacy']],
  ['map', 'OneMap', ['onemap', 'map']],
  ['work', 'Projects', ['apps/work', 'projects']],
] as const) {
  for (const path of paths) {
    test(`/${path} opens the ${title} window`, async ({ page }) => {
      await signIn(page);
      const hub = await liveHub(page, { spaces: true });
      await page.goto(DASH_URL + path);
      const frame = page.locator(`[data-window-id="${id}"]`);
      await expect(frame).toHaveCount(1);
      await expect(frame.getByRole('heading', { name: title, exact: true })).toBeVisible();
      expectLive(hub);
    });
  }
}

test('Library switches from My books to Offline in the same window and dock tile', async ({ page }) => {
  await signIn(page);
  const hub = await liveHub(page, { spaces: true });
  await page.route('**/v1/builtin-apps', route => route.fulfill({ json: [
    { id: 'library', name: 'Library', route: '/apps/library', state: 'existing' },
  ] }));
  await page.route('**/v1/native-library/library', route => route.fulfill({
    json: { engine: 'calibre-web', state: 'not_set_up', items: [] },
  }));
  await page.route('**/v1/content', route => route.fulfill({
    json: { app: { in_catalog: false }, library: [], packs: [], auto_update: { enabled: false } },
  }));

  await page.goto(DASH_URL + 'apps/library');
  const library = page.locator('[data-window-id="library"]');
  await expect(library.getByRole('tab', { name: 'My books' })).toHaveAttribute('aria-selected', 'true');
  await library.getByRole('tab', { name: 'Offline' }).click();
  await expect(page).toHaveURL(DASH_URL + 'library');
  await expect(library).toHaveCount(1);
  await expect(library.getByRole('tab', { name: 'Offline' })).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Library', exact: true })).toHaveCount(1);
  expectLive(hub);
});
