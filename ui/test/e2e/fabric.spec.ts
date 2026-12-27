// SPDX-License-Identifier: Apache-2.0
// Fabric as one app, against the sample hub: it opens in one window, counts only what joined, every part fits, and the
// addresses from before still open their part.
import { expect, test, type Page } from '@playwright/test';
import { expectLive, liveHub, signIn } from './sample-hub';
import { DASH_URL, FIXED_TIME, settle } from './screens';

async function open(page: Page, size: { width: number; height: number }, theme: 'light' | 'dark', path = 'fabric') {
  await page.setViewportSize(size);
  await page.emulateMedia({ colorScheme: theme });
  await page.clock.setFixedTime(FIXED_TIME);
  await signIn(page);
  const hub = await liveHub(page, { desktop: true });
  await page.goto(new URL(path, DASH_URL).href);
  await expect(page.locator('.fab')).toBeVisible();
  expectLive(hub);
}

/** How far the part, and the side list, slide sideways. */
const slides = (page: Page) => page.evaluate(() => ['.fab-main', '.fab-side'].map(name => { const part = document.querySelector(name)!; return Math.max(0, part.scrollWidth - part.clientWidth - 1); }));

for (const theme of ['light', 'dark'] as const) for (const size of [{ width: 1440, height: 810 }, { width: 1280, height: 720 }, { width: 390, height: 844 }]) {
  test(`every part of Fabric opens in the same window and fits at ${size.width} by ${size.height}, ${theme}`, async ({ page }, info) => {
    await open(page, size, theme);
    const list = page.getByRole('navigation', { name: 'Fabric' });
    const parts = await list.getByRole('link').evaluateAll(all => all.map(link => link.textContent!.trim()));
    expect(parts).toEqual(['Add', 'Overview', 'Computers', 'Virtual machines', 'Phones', 'Devices', 'Apps and services', 'Messages', 'Live events', 'Logs', 'Secrets']);
    for (const part of parts) {
      await list.getByRole('link', { name: part, exact: true }).click();
      await expect(list.getByRole('link', { name: part, exact: true })).toHaveAttribute('aria-current', 'page');
      await settle(page);
      expect(await slides(page), part).toEqual([0, 0]);
      // The part starts at its top, and the entry that was chosen stays in view.
      expect(await page.locator('.dsk-window-body').evaluate(body => body.scrollTop), `${part} starts at its heading`).toBe(0);
      await expect(list.getByRole('link', { name: part, exact: true })).toBeInViewport({ ratio: 0.9 });
      await info.attach(`${part}-${size.width}-${theme}.png`, { body: await page.screenshot(), contentType: 'image/png' });
    }
    await expect(page.locator('.dsk-window')).toHaveCount(1);
  });
}

test('the Overview counts what joined, not the web app of the hub, and each thing has a page', async ({ page }) => {
  await open(page, { width: 1440, height: 900 }, 'light');
  await expect(page.getByRole('heading', { level: 1, name: '4 joined, 1 needs you' })).toBeVisible();
  const map = page.getByRole('list', { name: 'Everything that joined' });
  await expect(map.getByRole('link')).toHaveCount(4);
  await expect(map.getByRole('link', { name: /dashboard/ })).toHaveCount(0);
  await page.getByRole('button', { name: 'List', exact: true }).click();
  await expect(page.locator('.fab-main').getByText('Part of the hub')).toBeVisible();
  await page.locator('.fab-main').getByRole('link', { name: 'garage-workbench-raspberry-pi' }).first().click();
  await expect(page).toHaveURL(/\/fabric\/joined\/node(:|%3A)garage$/);
  await expect(page.getByRole('heading', { level: 1, name: 'garage-workbench-raspberry-pi' })).toBeVisible();
});

// One test for each address: a second load in the same page takes the main file from WebKit's cache, past the sample hub.
for (const [path, part] of [['nodes', 'Computers'], ['machines', 'Virtual machines'], ['devices', 'Devices'], ['onefleet', 'Overview'], ['control-hub?tab=logs', 'Logs'], ['add-machine', 'Add'], ['migrate', 'Add']] as const) {
  test(`the address /${path} from before Fabric was one app opens ${part}`, async ({ page }) => {
    await open(page, { width: 1280, height: 800 }, 'light', path);
    await expect(page.getByRole('navigation', { name: 'Fabric' }).getByRole('link', { name: part, exact: true })).toHaveAttribute('aria-current', 'page');
  });
}
