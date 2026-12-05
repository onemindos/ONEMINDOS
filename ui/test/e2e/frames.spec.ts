// SPDX-License-Identifier: Apache-2.0
// WK-1 (docs/testing/CI-MATRIX.md 1.5, closed): WebKit on the Linux runner once appeared to stop producing
// frames on Home, Appearance and the App Store. Frame liveness: count requestAnimationFrame callbacks on
// those screens; a page that is alive delivers at least MIN_FRAMES in one second. Every engine runs it, so a
// stall in any of them fails CI. (CI measured 60 to 63 frames per second in WebKit on 2026-12-05.)
import { expect, test, type Page } from '@playwright/test';
import { FIXED_TIME, UI_URL } from './screens';

const MIN_FRAMES = 5;
const WINDOW_MS = 1000;

/**
 * Number of animation frames delivered in WINDOW_MS. A stalled page delivers none, so the count is
 * returned by a timer (timers do not need frames) instead of by the frame loop.
 */
async function framesDelivered(page: Page): Promise<number> {
  return page.evaluate(
    (ms) =>
      new Promise<number>((resolve) => {
        let n = 0;
        let done = false;
        const end = performance.now() + ms;
        const finish = () => {
          if (done) return;
          done = true;
          resolve(n);
        };
        setTimeout(finish, ms + 2000);
        const tick = () => {
          if (done) return;
          n += 1;
          if (performance.now() < end) requestAnimationFrame(tick);
          else finish();
        };
        requestAnimationFrame(tick);
      }),
    WINDOW_MS,
  );
}

const SCREENS = [
  { name: 'Home', route: '#/home' },
  { name: 'Appearance', route: '#/appearance' },
  { name: 'App Store', route: '#/store' },
] as const;

test.describe('frame liveness', () => {
  for (const s of SCREENS) {
    test(`${s.name} keeps producing frames`, async ({ page }) => {
      await page.clock.setFixedTime(FIXED_TIME);
      await page.goto(`${UI_URL}?theme=light${s.route}`);
      await expect(page.locator('#om-main')).toBeVisible();
      // The stall starts soon after load; wait, then measure.
      await page.waitForTimeout(1500);
      const frames = await framesDelivered(page);
      expect(frames, `${s.name} delivered ${frames} frames in ${WINDOW_MS} ms`).toBeGreaterThanOrEqual(MIN_FRAMES);
    });
  }
});
