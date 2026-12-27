// SPDX-License-Identifier: Apache-2.0
// WO-89: opening a window closes no other, each app has its own, a narrow screen gives them all back, and a window
// nobody can see asks the hub once a minute. Each test loads the page once: WebKit keeps the main file, see fabric.spec.ts.
import { expect, test, type Page } from '@playwright/test';
import { expectLive, liveHub, signIn } from './sample-hub';
import { DASH_URL, FIXED_TIME } from './screens';

const WIDE = { width: 1400, height: 800 };
const NARROW = { width: 600, height: 800 };
const APPS = ['notes', 'calendar', 'calculator', 'contacts', 'tasks', 'journal', 'habits', 'timers', 'lists', 'reading', 'budget', 'trips']
  .map((id) => ({ id, name: id[0]!.toUpperCase() + id.slice(1), route: `/apps/${id}`, state: 'records', icon: 'NotePencil', color: '#6D55C0', roles: ['owner'], kinds: [], panels: [] }));
const paths = (count: number) => APPS.slice(0, count).map((app) => app.route);
const RECT = { x: 6, y: 4, width: 46, height: 70 };

/** The desktop with these windows open, the last one in front. The hub keeps the Space that is chosen. */
async function desktop(page: Page, open: { path: string; rect?: typeof RECT }[]) {
  await page.setViewportSize(WIDE);
  await signIn(page);
  const hub = await liveHub(page, { spaces: true });
  await page.route('**/v1/builtin-apps', (route) => route.fulfill({ json: APPS }));
  await page.route('**/v1/system-apps', (route) => route.fulfill({ json: [] }));
  await page.route(/\/v1\/builtin-apps\/[^/]+\/records/, (route) => route.fulfill({ json: [] }));
  let spaces: unknown;
  await page.route('**/v1/me/spaces', async (route) => {
    if (route.request().method() === 'PUT') spaces = route.request().postDataJSON();
    if (spaces) await route.fulfill({ json: spaces, headers: { etag: '"2"' } });
    else await route.fallback();
  });
  await page.addInitScript((saved) => window.localStorage.setItem('onemind.person.owner:shell.windows.overview', saved),
    JSON.stringify(open.map((item) => ({ rect: RECT, ...item }))));
  await page.goto(DASH_URL);
  await expect(windows(page)).toHaveCount(open.length);
  expectLive(hub);
}
const windows = (page: Page) => page.locator('[data-window-id]');
const ids = (page: Page) => windows(page).evaluateAll((all) => all.map((one) => one.getAttribute('data-window-id')!).sort());
const saved = (page: Page) => page.evaluate(() =>
  (JSON.parse(window.localStorage.getItem('onemind.person.owner:shell.windows.overview') ?? '[]') as { path: string }[]).map((item) => item.path).sort());
const windowIds = (list: string[]) => list.map((path) => path.replace('/apps/', 'app:').replace(/^\//, '')).sort();
const dock = (page: Page) => page.getByRole('navigation', { name: 'Main', exact: true });

test('twelve windows are open, Notes and Calendar are two of them, and the first still has the text typed in it', async ({ page }) => {
  await desktop(page, [{ path: '/market' }]);
  const search = page.getByRole('region', { name: 'Market' }).getByRole('searchbox');
  await search.fill('garden');
  for (const app of APPS.slice(0, 10)) {
    await dock(page).getByRole('link', { name: 'Apps', exact: true }).click();
    await page.getByRole('region', { name: 'OneMind apps', exact: true }).getByRole('link', { name: app.name, exact: true }).click();
    await expect(page.locator(`[data-window-id="app:${app.id}"]`)).toBeVisible();
  }
  await expect(windows(page)).toHaveCount(12);
  await expect(page.locator('[data-window-id="app:notes"]')).toHaveCount(1);
  await expect(page.locator('[data-window-id="app:calendar"]')).toHaveCount(1);
  await expect(page.locator('[data-window-id="market"]').locator('input[type=search], [role=searchbox]').first()).toHaveValue('garden');
});

test('twelve windows come back after a visit to another Space on a narrow screen', async ({ page }) => {
  await desktop(page, paths(12).map((path) => ({ path })));
  await page.setViewportSize(NARROW);
  await expect(windows(page)).toHaveCount(1);
  for (const name of ['Kitchen wall', 'Overview']) {
    await page.locator('.dsk-space-slot button').first().click();
    await page.getByRole('group', { name: 'Space menu' }).getByRole('button', { name: new RegExp(`^${name}`) }).click();
    await expect(page.locator('.dsk-space-slot button').first()).toContainText(name);
  }
  await page.setViewportSize(WIDE);
  await expect(windows(page)).toHaveCount(12);
  expect(await ids(page)).toEqual(windowIds(paths(12)));
  expect(await saved(page)).toEqual(paths(12).sort());
});

test('the window in front comes back when another was opened on the narrow screen', async ({ page }) => {
  await desktop(page, [...paths(4), '/storage'].map((path) => ({ path })));
  await page.setViewportSize(NARROW);
  await expect(windows(page)).toHaveCount(1);
  expect(await ids(page)).toEqual(['storage']);
  await dock(page).getByRole('link', { name: 'Files', exact: true }).click();
  await expect(page.locator('[data-window-id="files"]')).toBeVisible();
  await expect(windows(page)).toHaveCount(1);
  await page.setViewportSize(WIDE);
  await expect(windows(page)).toHaveCount(6);
  expect(await ids(page)).toEqual(windowIds([...paths(4), '/storage', '/files']));
  expect(await saved(page)).toEqual([...paths(4), '/storage', '/files'].sort());
});

for (const [where, x, times] of [['beside another asks every 30 seconds', 50, 2], ['wholly behind another asks once a minute', RECT.x, 1]] as const) {
  test(`a window ${where}`, async ({ page }) => {
    await page.clock.install({ time: FIXED_TIME });
    let asked = 0;
    page.on('request', (request) => { if (new URL(request.url()).pathname === '/v1/storage/devices') asked++; });
    await desktop(page, [{ path: '/storage' }, { path: '/market', rect: { ...RECT, x } }]);
    await expect.poll(() => asked).toBeGreaterThan(0);
    // Past the first questions, so that what is counted is the rhythm. Then two minutes.
    await page.clock.runFor(1_000);
    asked = 0;
    for (let i = 0; i < 24; i++) await page.clock.runFor(5_000);
    await expect.poll(() => asked).toBe(times * 2);
  });
}
