// SPDX-License-Identifier: Apache-2.0
import { expect, test, type Page, type Request } from '@playwright/test';

const demo = 'http://127.0.0.1:4173/#/shell/onboarding-';
// Demo pages (ui/demo/src/shell/ShellScreens.tsx, Build the map 2026-12-02): 1 welcome, 2 place and box, 3 address,
// 4 owner, 5 Spaces, 6 look, 7 apps, 8 approvals, 9 new things, 10 backups, 11 ready.

async function recordFrames(page: Page) {
  await page.evaluate(() => {
    const frames: number[] = [];
    const start = performance.now();
    let last: number | undefined;
    let peak = 0;
    let resolveSample!: (sample: { frames: number[]; peak: number }) => void;
    const result = new Promise<{ frames: number[]; peak: number }>((resolve) => { resolveSample = resolve; });
    const frame = (stamp: number) => {
      if (last !== undefined) frames.push(stamp - last);
      last = stamp;
      peak = Math.max(peak, document.getAnimations().length);
      if (stamp - start < 650) requestAnimationFrame(frame);
      else resolveSample({ frames, peak });
    };
    requestAnimationFrame(frame);
    Object.assign(window, { setupFrameSample: result });
  });
}

// Functional checks only: shared CI runners are too noisy for hard frame-time limits (retries are 0).
// At most 10 animations at once on every setup transition. The signature beat where the map draws itself
// (grid, staggered contours, pin, ring) now plays as its own "Drawing your map" card (Build the map,
// 2026-12-02), not alongside the step change, so it keeps to the hand-back's cap of 9.
const MAP_BEAT_LIMIT = 9;
async function assertFrames(page: Page, limit = 10) {
  const { peak } = await page.evaluate(() =>
    (window as Window & { setupFrameSample?: Promise<{ frames: number[]; peak: number }> }).setupFrameSample!);
  expect(peak).toBeGreaterThan(0);
  expect(peak).toBeLessThanOrEqual(limit);
}

for (const width of [1440, 400]) {
  test(`setup transition and map at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.emulateMedia({ reducedMotion: 'no-preference' });
    await page.goto(demo + '2');
    const next = page.getByRole('button', { name: 'Draw my map' });
    await next.focus();
    await recordFrames(page);
    await page.keyboard.press('Enter');
    // Naming the place is the signature beat: a focused "Drawing your map" card while the map draws itself,
    // then the address step.
    await expect(page.getByRole('heading', { level: 2, name: 'Drawing your map' })).toBeFocused();
    await expect(page.locator('.oms-setup-map[data-drawn] [data-map-grid]')).toHaveCount(1);
    await assertFrames(page, MAP_BEAT_LIMIT);
    await expect(page.getByRole('heading', { level: 2, name: 'Where is your place?' })).toBeFocused();

    await page.goto(demo + '3');
    const map = page.locator('.oms-setup-map svg');
    const finalMap = await map.innerHTML();
    await page.getByRole('button', { name: 'Draw my map' }).focus();
    await recordFrames(page);
    await page.keyboard.press('Enter');
    await expect(page.getByRole('button', { name: 'Replay' })).toBeFocused();
    await assertFrames(page, MAP_BEAT_LIMIT);
    await page.keyboard.press('Escape');
    expect(await map.innerHTML()).toBe(finalMap);
  });
}

test('the address step moves the map offline and sends nothing anywhere', async ({ page }) => {
  const elsewhere: string[] = [];
  // Requests that started and have no answer yet. A finished download is not asked for: Firefox does not always report one.
  const open = new Set<Request>();
  let last = 0;
  page.on('request', (r) => {
    if (new URL(r.url()).hostname !== '127.0.0.1') elsewhere.push(r.url());
    open.add(r);
    last = Date.now();
  });
  page.on('response', (r) => open.delete(r.request()));
  page.on('requestfailed', (r) => open.delete(r));
  await page.goto(demo + '3');
  await page.getByLabel('Your address').fill('12 Orchard Lane, Springfield');
  await page.getByRole('button', { name: 'Find it on this box' }).click();
  await expect(page.getByText(/no address index yet/)).toBeVisible();
  const coords = page.getByLabel('Coordinates');
  await coords.fill('https://www.openstreetmap.org/#map=17/41.8902/12.4922');
  await coords.press('Enter');
  await expect(page.locator('.oms-setup-map figcaption')).toContainText('41.89020° N, 12.49220° E · from a map link you pasted');
  const moved = Date.now();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('heading', { level: 2, name: 'Where is your place?' })).toBeVisible();
  // Half a second after the map moved, or after the last request, without a new one, so a late request counts too.
  await expect.poll(() => ({ open: [...open].map((r) => r.url()), quiet: Date.now() - Math.max(moved, last) >= 500 }))
    .toEqual({ open: [], quiet: true });
  expect(elsewhere).toEqual([]);
});
