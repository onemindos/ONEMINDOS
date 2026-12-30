// SPDX-License-Identifier: Apache-2.0
/**
 * The one bar at the top (WO-76), measured in a real browser: a page test has no layout, so it cannot see what is cut
 * off. The person gets a Space with the longest name the hub allows (80 letters) and an app in front.
 */
import { expect, test, type Locator, type Page } from '@playwright/test';
import { hubEnv, type HubEnv } from '../lib/env';
import { skipUnlessExpected } from '../lib/expected';
import { signIn } from '../lib/session';

const env = hubEnv();
const E = env as HubEnv;
skipUnlessExpected('missing' in env, 'missing' in env ? env.missing : '');

const LONG = 'Workshop with the long name that a person gave it to see what the bar does with '.padEnd(80, 'x').slice(0, 80);
const SPACES = '/v1/me/spaces';

/** What of this element a person cannot see: cut by the screen, cut by a parent, under something else, or shortened. */
async function cutOff(target: Locator): Promise<string[]> {
  return target.evaluate(element => {
    const box = element.getBoundingClientRect();
    const found: string[] = [];
    if (box.left < 0 || box.right > innerWidth + 0.5 || box.top < 0) found.push(`outside the screen: ${box.left} to ${box.right}`);
    for (const part of [element, ...element.querySelectorAll('*')]) {
      if (part.scrollWidth > part.clientWidth + 1 && part.clientWidth > 1 && getComputedStyle(part).overflowX !== 'visible') found.push(`shortened: ${part.textContent}`);
    }
    for (const x of [box.left + 2, (box.left + box.right) / 2, box.right - 2]) {
      const top = document.elementFromPoint(x, (box.top + box.bottom) / 2);
      if (top !== element && !element.contains(top)) found.push(`covered at ${x} by ${top?.className || top?.tagName}`);
    }
    return found;
  });
}

const spaceName = (page: Page) => page.getByRole('button', { name: /^Space menu, current Space: / });

test('web Control Centre and STOP open from real pointer clicks in the desktop work area', async ({ page }) => {
  const width = 1280;
  const height = 658;
  await page.setViewportSize({ width, height });
  await signIn(page, E.ownerToken);
  const bar = page.getByRole('banner');
  const pointer = async (target: Locator) => {
    await expect(target).toBeVisible();
    const { x, y, hit } = await target.evaluate(button => {
      const bounds = button.getBoundingClientRect();
      const x = bounds.left + bounds.width / 2;
      const y = bounds.top + bounds.height / 2;
      return { x, y, hit: button.contains(document.elementFromPoint(x, y)) };
    });
    expect(hit).toBe(true);
    await page.mouse.click(x, y);
  };
  const controls = bar.getByRole('button', { name: 'Control centre', exact: true });
  await pointer(controls);
  const centre = bar.getByRole('group', { name: 'Control centre', exact: true });
  await expect(centre.getByRole('button', { name: 'Network' })).toBeFocused();
  const bounds = (await centre.boundingBox())!;
  const strip = (await bar.boundingBox())!;
  expect(bounds.y).toBeGreaterThanOrEqual(strip.y + strip.height);
  expect(bounds.x + bounds.width).toBeLessThanOrEqual(width);
  expect(bounds.y + bounds.height).toBeLessThanOrEqual(height);
  await page.keyboard.press('Escape');
  await expect(centre).toBeHidden();
  await expect(controls).toBeFocused();

  const writes: string[] = [];
  page.on('request', request => {
    if (new URL(request.url()).pathname.startsWith('/v1/stop') && !['GET', 'HEAD'].includes(request.method())) {
      writes.push(request.method());
    }
  });
  const stop = bar.getByRole('button', { name: /^STOP/ });
  await pointer(stop);
  const stopPanel = bar.getByRole('group', { name: 'Stop', exact: true });
  await expect(stopPanel).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(stopPanel).toBeHidden();
  await expect(stop).toBeFocused();
  expect(writes).toEqual([]);
});

for (const { width, height, wide } of [
  { width: 1366, height: 768, wide: true },
  { width: 1280, height: 720, wide: true },
  { width: 360, height: 740, wide: false }, // no app menu here, and STOP leads to its page
]) test(`at ${width} by ${height} the Space's name gets shorter before anything that matters`, async ({ page }) => {
  await signIn(page, E.ownerToken);
  const headers = { Authorization: `Bearer ${E.ownerToken}` };
  const before = await page.request.get(SPACES, { headers });
  expect(before.status()).toBe(200);
  const doc = await before.json();
  const long = { ...doc.spaces.at(-1), id: 'e2e-long-name', name: LONG, place_id: null, kind: 'panels', layout: 'one', slots: [{ tabs: ['files'], active_tab: 0 }], saved_layouts: [], active_layout_id: null };
  const put = async (data: unknown) => {
    const now = await page.request.get(SPACES, { headers });
    const saved = await page.request.put(SPACES, { headers: { ...headers, 'If-Match': now.headers()['etag']! }, data });
    expect(saved.status()).toBe(200);
  };
  await put({ ...doc, active_space_id: long.id, spaces: [...doc.spaces, long] });
  try {
    await page.setViewportSize({ width, height });
    await page.goto('/market');
    const bar = page.getByRole('banner');
    await expect(page.getByRole('region', { name: 'Market' })).toBeVisible();
    const name = spaceName(page);
    await expect(name).toHaveAccessibleName(`Space menu, current Space: ${LONG}`);

    // What needs the person stands behind the clock, and the clock says how much it is.
    const clock = bar.getByRole('button', { name: /Notifications: (\d+ needs? you|nothing needs you)$/ });
    const stop = bar.getByRole(wide ? 'button' : 'link', { name: /^STOP/ });
    for (const target of [clock, stop, bar.locator('time')]) {
      await expect(target).toBeVisible();
      expect(await cutOff(target)).toEqual([]);
    }
    if (wide) {
      // The app's name is whole: the Space's name gave the room.
      expect(await cutOff(bar.getByRole('button', { name: 'Market menu' }))).toEqual([]);
    }
    const text = name.locator('span');
    expect(await text.evaluate(element => element.scrollWidth > element.clientWidth)).toBe(true);
    expect((await text.boundingBox())!.width, 'some of the name can still be read').toBeGreaterThan(20);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);

    // One click while the app is in front, and the whole menu is on the screen.
    await name.click();
    const menu = page.getByRole('group', { name: 'Space menu' });
    await expect(menu).toBeVisible();
    const box = (await menu.boundingBox())!;
    expect(box.x).toBeGreaterThanOrEqual(0);
    expect(box.x + box.width).toBeLessThanOrEqual(width);
    expect(box.y + box.height).toBeLessThanOrEqual(height);
    await menu.getByRole('button', { name: 'Edit this Space' }).click();
    await expect(page.getByRole('dialog', { name: 'Edit this Space' })).toBeVisible();
    await page.keyboard.press('Escape');
    await expect(name).toBeFocused();
    await expect(page.getByRole('region', { name: 'Market' })).toBeVisible();

    if (wide) {
      // The panels get the second bar's room, all of it and no more: nothing scrolls behind them.
      await page.getByRole('button', { name: 'Close Market' }).click();
      await expect(page.getByRole('region', { name: 'Panel 1' })).toBeVisible();
      const fit = () => page.evaluate(() => {
        const desktop = document.querySelector('.dsk-desktop')!;
        const panels = document.querySelector('.spaces-panels')!.getBoundingClientRect();
        return { scrolls: desktop.scrollHeight - desktop.clientHeight, under: Math.round(panels.top - document.querySelector('header')!.getBoundingClientRect().bottom) };
      });
      await expect.poll(fit).toEqual({ scrolls: 0, under: 8 });
    }
  } finally {
    await put(doc);
  }
});
