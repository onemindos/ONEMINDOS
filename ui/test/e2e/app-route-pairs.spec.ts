// SPDX-License-Identifier: Apache-2.0
import { expect, test, type Page } from '@playwright/test';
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
      await expect(frame.getByRole('heading', { name: title, exact: true, ...(id === 'work' && { level: 1 }) })).toBeVisible();
      expectLive(hub);
    });
  }
}

async function libraryHub(page: Page) {
  await signIn(page);
  const hub = await liveHub(page, { spaces: true, books: true });
  await page.route('**/v1/content', route => route.fulfill({
    json: { app: { in_catalog: false }, library: [], packs: [], auto_update: { enabled: false } },
  }));

  return hub;
}

test('Library switches from My books to Offline in the same window and dock tile', async ({ page }) => {
  const hub = await libraryHub(page);
  await page.goto(DASH_URL + 'apps/library');
  const library = page.locator('[data-window-id="library"]');
  await expect(library).toHaveCount(1);
  await expect(library.getByRole('tab', { name: 'My books' })).toHaveAttribute('aria-selected', 'true');
  await expect(library.getByText('The sample book', { exact: true })).toBeVisible();
  const original = await library.elementHandle();
  await library.getByRole('tab', { name: 'Offline' }).click();
  await expect(page).toHaveURL(DASH_URL + 'library');
  await expect(library).toHaveCount(1);
  await expect(library.getByRole('tab', { name: 'Offline' })).toHaveAttribute('aria-selected', 'true');
  expect(await library.evaluate((current, previous) => current === previous, original)).toBe(true);
  await expect(page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Library', exact: true })).toHaveCount(1);
  expectLive(hub);
});

test('the old /library address opens Offline directly in the Library window', async ({ page }) => {
  const hub = await libraryHub(page);
  await page.goto(DASH_URL + 'library');
  await expect(page).toHaveURL(DASH_URL + 'library');
  const library = page.locator('[data-window-id="library"]');
  await expect(library).toHaveCount(1);
  await expect(library.getByRole('tab', { name: 'Offline' })).toHaveAttribute('aria-selected', 'true');
  await expect(library.getByRole('heading', { name: 'Offline library', exact: true })).toBeVisible();
  expectLive(hub);
});
