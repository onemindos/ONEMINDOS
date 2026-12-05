// SPDX-License-Identifier: Apache-2.0
// WK-1 (docs/testing/CI-MATRIX.md §1.5): WebKit on the Linux runner stops producing frames on Home,
// Appearance and the App Store. Two groups of tests:
//
// 1. "frame liveness" counts requestAnimationFrame callbacks on the three real screens. A page that
//    is alive paints at least MIN_FRAMES in one second. Every engine runs it. In WebKit it is a
//    ratchet like flows.spec.ts "WK-1 ratchet" (test.fail): when the stall is fixed it turns red
//    ("expected to fail, but passed") and the fix deletes the marker, the WK-1 skips in
//    visual.spec.ts and the one in flows.spec.ts.
// 2. "probe" renders one suspect CSS feature at a time on an otherwise empty page and logs how many
//    frames it produced. A probe never fails; read the numbers in the job log (lines "WK-1 probe")
//    or in the attachment. The probe that drops to 0 in WebKit is the cause. The CSS in each probe
//    is copied from ui/src (file named in the probe).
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
    test(`${s.name} keeps producing frames`, async ({ page, browserName }) => {
      test.fail(browserName === 'webkit', 'WK-1: WebKit stops producing frames on this screen');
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

// Each probe: CSS (copied from the file named) on a 1280 x 860 page.
const WALL_RING = 'repeating-radial-gradient(circle at 86% 6%, transparent 0 46px, rgba(0,0,0,0.04) 46px 47px)';
const WALL_RADIALS =
  'radial-gradient(60% 55% at 10% 0%, #1d3a4a, transparent 70%), radial-gradient(55% 50% at 95% 20%, #2b2a4d, transparent 72%), radial-gradient(80% 60% at 55% 105%, #1f3b36, transparent 70%), #0f1a22';
const PROBES: Record<string, string> = {
  // ui/src/home/home.css .omh-wall: fixed full-screen layer behind the page.
  'wall: fixed z-index -1 with rings and radials (home.css)': `<div style="position:fixed;inset:0;z-index:-1;background:${WALL_RING},${WALL_RADIALS}"></div>`,
  'wall: radials only, fixed z-index -1': `<div style="position:fixed;inset:0;z-index:-1;background:${WALL_RADIALS}"></div>`,
  'wall: repeating-radial-gradient only, fixed z-index -1': `<div style="position:fixed;inset:0;z-index:-1;background:${WALL_RING},#0f1a22"></div>`,
  'wall: radials, not fixed, normal flow': `<div style="height:860px;background:${WALL_RADIALS}"></div>`,
  // ui/src/home/home.css .omh-chips: scroller with a fade mask.
  'mask-image on an overflow-x scroller (home.css .omh-chips)':
    '<div style="display:flex;gap:8px;overflow-x:auto;scrollbar-width:none;width:400px;padding:2px 40px 2px 2px;mask-image:linear-gradient(90deg,#000 calc(100% - 40px),transparent)">' +
    Array.from({ length: 20 }, (_, i) => `<span style="flex:none;padding:6px 14px;border:1px solid #888;border-radius:99px">chip ${i}</span>`).join('') +
    '</div>',
  // ui/src/store/store.css .om-store-hero-orb: conic gradient of color-mix() stops.
  'conic-gradient with color-mix stops (store.css hero orb)':
    '<div style="width:180px;height:180px;border-radius:50%;background:conic-gradient(from 200deg,color-mix(in srgb,#d33 40%,transparent),color-mix(in srgb,#39d 30%,transparent),transparent 70%)"></div>',
  'conic-gradient with plain stops': '<div style="width:180px;height:180px;border-radius:50%;background:conic-gradient(from 200deg,#d33,#39d,transparent 70%)"></div>',
  'conic-gradient + filter blur(2px) (store.css hero orb)':
    '<div style="width:180px;height:180px;border-radius:50%;filter:blur(2px);background:conic-gradient(from 200deg,#d33,#39d,transparent 70%)"></div>',
  // ui/src/customize/customize.css: glass over a wallpaper.
  'backdrop-filter blur(16px) over a gradient':
    `<div style="position:absolute;inset:0;background:${WALL_RADIALS}"></div><div style="position:relative;margin:40px;width:400px;height:200px;border-radius:16px;background:rgba(255,255,255,0.1);backdrop-filter:blur(16px)"></div>`,
  'color-mix() background on a plain box': '<div style="width:300px;height:100px;background:color-mix(in srgb,#39d 40%,transparent)"></div>',
  'empty page (control)': '<div>control</div>',
};

test.describe('probe', () => {
  for (const [name, html] of Object.entries(PROBES)) {
    test(name, async ({ page, browserName }, testInfo) => {
      await page.setContent(`<!doctype html><html><body style="margin:0;background:#fff;color:#000">${html}</body></html>`);
      await page.waitForTimeout(1500);
      const frames = await framesDelivered(page);
      const line = `WK-1 probe | ${browserName} | ${frames} frames/s | ${name}`;
      console.log(line);
      testInfo.annotations.push({ type: 'wk1-probe', description: `${frames} frames/s` });
      await testInfo.attach('wk1-probe.txt', { body: line, contentType: 'text/plain' });
    });
  }
});
