// SPDX-License-Identifier: Apache-2.0
import { expect, test, type Locator, type Page } from '@playwright/test';
import { expectLive, liveHub, LONG_WORD, signIn } from './sample-hub';
import { DASH_TOKEN, DASH_URL, FIXED_TIME, settle } from './screens';

test('Spaces desktop keeps its three top bar groups and STOP on one line at 1000 px with an app menu open', async ({ page, baseURL }, info) => {
  await page.setViewportSize({ width: 1000, height: 720 });
  await page.clock.setFixedTime(FIXED_TIME);
  await page.addInitScript(token => sessionStorage.setItem('onemind.token', token), DASH_TOKEN);
  await page.goto(new URL('settings/desktop', baseURL ?? DASH_URL).href);
  const preview = page.getByRole('checkbox', { name: 'Spaces desktop' });
  await expect(preview).not.toBeChecked();
  await expect(page.locator('.dsk-preview-bar')).toHaveCount(0);
  await preview.check();

  await page.goto(new URL('market', baseURL ?? DASH_URL).href);
  const bar = page.locator('.dsk-preview-bar');
  await expect(bar.locator(':scope > [role="group"]')).toHaveCount(3);
  for (const name of ['OneMind, Space and app', 'Your box', 'Time and messages']) await expect(bar.getByRole('group', { name, exact: true })).toBeVisible();
  await expect(bar.locator(':scope > [role="group"], :scope > .dsk-preview-stop, :scope > .bar-item')).toHaveCount(4);

  const trigger = bar.getByRole('button', { name: 'Market menu' });
  await trigger.click();
  const menu = bar.locator('[data-bar-item="app"] .bar-panel');
  await expect(menu.getByRole('button', { name: 'Close' })).toBeVisible();
  expect(await bar.evaluate(element => {
    const bounds = element.getBoundingClientRect();
    const groups = Array.from(element.querySelectorAll(':scope > [role="group"], :scope > .dsk-preview-stop, :scope > .bar-item'));
    return groups.every((group, index) => {
      const rectangle = group.getBoundingClientRect();
      return rectangle.top >= bounds.top && rectangle.bottom <= bounds.bottom &&
        rectangle.right <= bounds.right &&
        (index === 0 || rectangle.left >= groups[index - 1]!.getBoundingClientRect().right);
    }) && Math.max(...groups.map(group => group.getBoundingClientRect().bottom)) -
      Math.min(...groups.map(group => group.getBoundingClientRect().top)) < 42;
  })).toBe(true);
  await info.attach('preview-top-bar-1000.png', { body: await page.screenshot(), contentType: 'image/png' });

  await page.keyboard.press('Escape');
  await expect(menu).toBeHidden();
  await expect(trigger).toBeFocused();
  await expect(page.getByRole('region', { name: 'Market' })).toBeVisible();
  // The name beside the logo is the menu to go to another workspace.
  const place = bar.getByRole('button', { name: 'Workspaces, current: Home' });
  await place.click();
  await bar.getByRole('group', { name: 'Workspaces' }).getByRole('button', { name: 'Workspace 2' }).click();
  await expect(bar.getByRole('button', { name: 'Workspaces, current: Workspace 2' })).toBeVisible();
});

/** The dashboard as on a hub that starts everybody on the Desktop. */
async function openDesktop(page: Page, size: { width: number; height: number }, theme: 'light' | 'dark'): Promise<Locator> {
  await page.setViewportSize(size);
  await page.emulateMedia({ colorScheme: theme });
  await page.clock.setFixedTime(FIXED_TIME);
  await signIn(page);
  const hub = await liveHub(page, { desktop: true });
  await page.goto(DASH_URL);
  const bar = page.getByRole('banner');
  await expect(bar.getByRole('button', { name: 'Space menu, current Space: Desktop' })).toBeVisible();
  expectLive(hub);
  return bar;
}

/** What of these a person cannot reach: outside the screen, or under something else. */
const outOfReach = (parts: Locator) => parts.evaluateAll(all => all.filter(part => part.checkVisibility()).flatMap(part => {
  const box = part.getBoundingClientRect();
  const name = part.getAttribute('aria-label') ?? part.textContent;
  if (box.left < -0.5 || box.top < -0.5 || box.right > innerWidth + 0.5 || box.bottom > innerHeight + 0.5) return [`${name} is outside the screen`];
  const top = document.elementFromPoint((box.left + box.right) / 2, (box.top + box.bottom) / 2);
  return top && (part.contains(top) || top.contains(part)) ? [] : [`${name} is under ${top?.className}`];
}));

for (const theme of ['light', 'dark'] as const) {
  for (const size of [{ width: 1440, height: 810 }, { width: 1280, height: 720 }, { width: 390, height: 844 }]) {
    test(`every item of the bar can be reached and its panel fits at ${size.width} by ${size.height}, ${theme}`, async ({ page }, info) => {
      const bar = await openDesktop(page, size, theme);
      const items = bar.locator('[data-bar-trigger], a.dsk-preview-stop');
      expect(await outOfReach(items)).toEqual([]);
      const shown = bar.locator('[data-bar-item]').filter({ has: page.locator('[data-bar-trigger]:visible') });
      const ids = await shown.evaluateAll(all => all.map(item => item.getAttribute('data-bar-item')!));
      expect(ids).toEqual(expect.arrayContaining(['onemind', 'space', 'controls', 'notifications', ...(size.width > 720 ? ['stop'] : [])]));
      for (const id of ids) {
        const item = bar.locator(`[data-bar-item="${id}"]`);
        await item.locator('[data-bar-trigger]').click();
        const panel = item.locator(':scope > .bar-panel');
        await expect(panel).toBeVisible();
        expect(await outOfReach(panel), `the panel of ${id}`).toEqual([]);
        expect(await panel.evaluate(element => element.scrollWidth - element.clientWidth), `the panel of ${id} slides sideways`).toBeLessThanOrEqual(1);
        await info.attach(`${id}-${size.width}-${theme}.png`, { body: await page.screenshot(), contentType: 'image/png' });
        await page.keyboard.press('Escape');
        await expect(panel).toBeHidden();
        await expect(item.locator('[data-bar-trigger]')).toBeFocused();
      }
      // On a phone STOP is the way to the Stop page, where everything has room.
      if (size.width <= 720) await expect(bar.getByRole('link', { name: 'STOP' })).toHaveAttribute('href', '/stop');
    });
  }

  for (const size of [{ width: 1366, height: 768 }, { width: 1440, height: 810 }]) {
    test(`no Space makes the page slide at ${size.width} by ${size.height}, ${theme}`, async ({ page }) => {
      const bar = await openDesktop(page, size, theme);
      for (const name of ['Home', LONG_WORD, 'Overview', 'Desktop']) {
        await bar.getByRole('button', { name: /^Space menu, current Space: / }).click();
        await bar.getByRole('group', { name: 'Space menu' }).getByRole('button', { name: new RegExp(`^${name}`) }).click();
        await expect(bar.getByRole('button', { name: `Space menu, current Space: ${name}` })).toBeVisible();
        await settle(page);
        expect(await page.locator('.dsk-desktop').evaluate(desktop => [document.documentElement.scrollHeight - innerHeight, document.documentElement.scrollWidth - innerWidth, desktop.scrollWidth - desktop.clientWidth].map(over => Math.max(0, over))), name).toEqual([0, 0, 0]);
        if (name === 'Desktop' || name === LONG_WORD) expect(await page.locator('.dsk-desktop').evaluate(desktop => desktop.scrollHeight - desktop.clientHeight), `${name}, up and down`).toBeLessThanOrEqual(0);
      }
    });
  }
}

test('a new person meets a desktop: the wallpaper, the dock, and a window they can pull anywhere and get back', async ({ page }) => {
  const size = { width: 1280, height: 800 };
  await openDesktop(page, size, 'light');
  const quiet = page.getByText('Open an app from the dock.');
  await expect(quiet).toBeVisible();
  await expect(page.locator('.dsk-window')).toHaveCount(0);
  // One wallpaper from edge to edge: none ends above the dock with another one under it.
  await expect(page.locator('.om-cz-wallpaper')).toBeHidden();
  expect(await page.locator('.dsk-space-wallpaper').evaluate(element => { const box = element.getBoundingClientRect(); return [box.left, box.top, box.width, box.height]; })).toEqual([0, 0, size.width, size.height]);
  await page.locator('.dsk-dock').getByRole('link', { name: /^Files/ }).click();
  const frame = page.locator('.dsk-window:not([hidden])');
  await expect(frame).toBeVisible();
  await expect(quiet).toBeHidden();

  const bar = frame.locator('.dsk-window-bar').first();
  for (const [x, y] of [[-3000, 3000], [3000, -3000]] as const) {
    const at = (await bar.boundingBox())!;
    // A free place of the title bar that is on the screen now.
    const from = { x: Math.max(8, Math.min(size.width - 8, at.x + at.width / 2)), y: at.y + at.height / 2 };
    await page.mouse.move(from.x, from.y);
    await page.mouse.down();
    await page.mouse.move(Math.max(4, Math.min(size.width - 4, from.x + x)), Math.max(60, Math.min(size.height - 4, from.y + y)), { steps: 5 });
    await page.mouse.up();
    const now = (await bar.boundingBox())!;
    expect(Math.min(size.width, now.x + now.width) - Math.max(0, now.x), 'enough of the title bar to catch').toBeGreaterThan(60);
    expect(now.y).toBeGreaterThanOrEqual(0);
    expect(now.y + now.height).toBeLessThanOrEqual(size.height);
  }
  expect(await frame.evaluate(element => { const [, alpha] = /rgba\([^)]*,\s*([\d.]+)\)/.exec(getComputedStyle(element).backgroundColor) ?? []; return alpha ?? '1'; }), 'the window is solid').toBe('1');
});
