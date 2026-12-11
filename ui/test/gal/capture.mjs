import { chromium } from '@playwright/test';
import { spawn } from 'node:child_process';
import { mkdirSync } from 'node:fs';
const OUT = process.env.GAL_OUT || '../../gallery-out'; mkdirSync(OUT, { recursive: true });
const srv = spawn('node', ['serve.mjs', '../../dashboard/dist', '4174'], { stdio: 'inherit' });
await new Promise(r => setTimeout(r, 1500));
const U = 'http://127.0.0.1:4174';
const FIXED = new Date('2026-11-12T15:05:00Z');
const ONLY = process.env.ONLY; const SCREENS0 = [
  ['signin', '/', false], ['home', '/', true], ['launchpad', '/', true, 'launchpad'],
  ['market', '/market', true], ['app-page', '/market/uptime-kuma', true], ['app-page-ollama', '/market/ollama', true],
  ['installed', '/installed', true], ['installed-manage', '/installed/uptime-kuma', true],
  ['approvals', '/approvals?highlight=act-0001', true], ['files', '/files', true],
  ['settings', '/settings', true], ['settings-appearance', '/settings/appearance', true],
  ['nodes', '/nodes', true], ['machines', '/machines', true], ['storage', '/storage', true], ['backups', '/backups', true],
  ['activity', '/activity', true], ['control-hub', '/control-hub', true], ['install-flow', '/market/vaultwarden', true, 'install'],
];
const SCREENS = ONLY ? SCREENS0.filter(x=>x[0]===ONLY) : SCREENS0;
const SIZES = { desktop: { width: 1440, height: 900 }, phone: { width: 390, height: 844 } };
const browser = await chromium.launch();
for (const theme of ['light', 'dark']) for (const [sz, vp] of Object.entries(SIZES)) {
  const ctx = await browser.newContext({ viewport: vp, colorScheme: theme, reducedMotion: 'reduce', locale: 'en-US', timezoneId: 'UTC', hasTouch: sz === 'phone', isMobile: false });
  for (const [name, path, signed, extra] of SCREENS) {
    const page = await ctx.newPage();
    const errs = []; page.on('pageerror', e => errs.push(e.message));
    try {
      await page.clock.setFixedTime(FIXED);
      await page.addInitScript(([t, s]) => { try { sessionStorage.clear(); if (s) sessionStorage.setItem('onemind.token', t); } catch {} }, ['owner-demo', signed]);
      await page.goto(U + path);
      await page.locator('h1').first().waitFor({ timeout: 15000 });
      await page.waitForTimeout(800);
      await page.addStyleTag({ content: '*{animation:none!important;transition:none!important}' });
      if (extra === 'launchpad') {
        await page.keyboard.press('Control+/');
        const b = page.getByRole('button', { name: /launchpad|apps/i }).first();
        if (!(await page.locator('.dsk-launchpad').count())) await b.click({ timeout: 3000 }).catch(() => {});
        await page.locator('.dsk-launchpad').waitFor({ timeout: 4000 });
      }
      if (extra === 'install') {
        await page.getByRole('button', { name: /install/i }).first().click({ timeout: 4000 });
        await page.waitForTimeout(800);
      }
      await page.waitForTimeout(300);
      await page.screenshot({ path: `${OUT}/${name}-${sz}-${theme}.png`, fullPage: false });
      console.log('ok', name, sz, theme, errs.length ? 'ERR ' + errs[0] : '');
    } catch (e) { console.log('FAIL', name, sz, theme, String(e.message).split('\n')[0]); }
    await page.close();
  }
  await ctx.close();
}
await browser.close(); srv.kill();
