// SPDX-License-Identifier: Apache-2.0
// Temporary measurement for WO-90, never merged: where does WebKit lose its time while a window is pulled?
import { test, type Page } from '@playwright/test';
import { liveHub } from './sample-hub';
import { DASH_TOKEN, DASH_URL, FIXED_TIME, settle } from './screens';

const PAGES = ['settings', 'settings/account', 'settings/appearance', 'settings/about', 'backups', 'activity'];
const VARIANTS = ['asis', 'noblur', 'idle', 'inpage'];

async function openIt(page: Page, name: string) {
  await page.setViewportSize({ width: 1920, height: 1080 });
  await page.clock.setFixedTime(FIXED_TIME);
  await page.addInitScript((t) => window.sessionStorage.setItem('onemind.token', t), DASH_TOKEN);
  if (['settings', 'settings/account', 'backups'].includes(name)) await liveHub(page, { spaces: false });
  await page.goto(new URL(`/${name}`, DASH_URL).href);
  await page.locator('.dsk-window:not([hidden]) > .dsk-window-body:not([inert])').waitFor({ timeout: 15_000 });
  await settle(page);
}

for (const name of PAGES) for (const variant of VARIANTS) for (const n of [1, 2, 3]) {
  test(`${name} ${variant} ${n}`, async ({ page }) => {
    test.setTimeout(170_000);
    const t0 = Date.now();
    const out: string[] = [];
    const time = async <T>(what: string, f: () => Promise<T>): Promise<T> => {
      const s = Date.now();
      try { return await f(); } finally { const d = Date.now() - s; if (d > 1000) out.push(`${what}@${((s - t0) / 1000).toFixed(1)}=${(d / 1000).toFixed(1)}s`); }
    };
    const frame = () => page.evaluate(() => new Promise<void>((r) => requestAnimationFrame(() => requestAnimationFrame(() => r()))));
    try {
      await time('open', () => openIt(page, name));
      if (variant === 'noblur') await page.addStyleTag({ content: '*,*::before,*::after{backdrop-filter:none!important;-webkit-backdrop-filter:none!important;filter:none!important}' });
      if (variant === 'idle') {
        for (let i = 0; i < 12; i++) { await time(`frame${i}`, frame); await page.waitForTimeout(700); }
        return;
      }
      const win = page.locator('.dsk-window:not([hidden])').filter({ has: page.locator('.dsk-window-body:not([inert])') });
      for (const [edge, x] of [['w', 3], ['e', 1597], ['e', 1097], ['e', 777], ['e', 477]] as const) {
        const b = (await win.boundingBox())!;
        const from = edge === 'w' ? b.x + 3 : b.x + b.width - 3;
        const y = b.y + b.height / 2;
        if (variant === 'inpage') {
          await time(`inpage${x}`, () => page.evaluate(([x0, x1, yy]) => {
            const at = document.elementFromPoint(x0!, yy!)!;
            const ev = (t: string, xx: number, to: EventTarget) => to.dispatchEvent(new PointerEvent(t, { bubbles: true, cancelable: true, pointerId: 1, isPrimary: true, button: 0, buttons: 1, clientX: xx, clientY: yy }));
            ev('pointerdown', x0!, at); ev('pointermove', x1!, at); ev('pointerup', x1!, at);
          }, [from, x, y]));
        } else {
          await time(`hover${x}`, () => page.mouse.move(from, y));
          await time(`down${x}`, () => page.mouse.down());
          await time(`drag${x}`, () => page.mouse.move(x, y, { steps: 3 }));
          await time(`up${x}`, () => page.mouse.up());
        }
        await time(`frames${x}`, frame);
      }
      out.push(`w=${(await win.boundingBox())!.width}`);
    } finally {
      console.log(`MEASURE ${process.env.WHICH} ${name} ${variant} ${n} total=${((Date.now() - t0) / 1000).toFixed(1)}s ${out.join(' ')}`);
    }
  });
}
