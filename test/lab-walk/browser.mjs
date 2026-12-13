// SPDX-License-Identifier: Apache-2.0
// Robot browser for the lab walk (test/lab-walk/README.md); lab_walk.py starts it.
//
// Headless Chromium visits every dashboard page in LAB_WALK_PAGES by direct navigation: no clicks, no
// typing, no form submits. Every request that is not GET, HEAD or OPTIONS is aborted before it leaves
// the browser and recorded as a blocked write. The session token comes from LAB_WALK_SESSION_TOKEN and is
// put into the dashboard's own session storage (dashboard/src/session.tsx, key onemind.token) by an init
// script, so it never appears in argv, a trace or a screenshot. Writes browser.json and screenshots/.
//
// Playwright comes from tests/e2e (the repo's pinned @playwright/test): `cd tests/e2e && npm ci`.
import { createRequire } from 'node:module';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

const require = createRequire(new URL('../../tests/e2e/package.json', import.meta.url));
const { chromium } = require('@playwright/test');

const SAFE = new Set(['GET', 'HEAD', 'OPTIONS']);
const READY_MS = 20_000;
const base = process.env.LAB_WALK_HUB_URL.replace(/\/$/, '');
const out = process.env.LAB_WALK_OUT;
const token = process.env.LAB_WALK_SESSION_TOKEN ?? '';
const pages = JSON.parse(readFileSync(process.env.LAB_WALK_PAGES, 'utf8'));
delete process.env.LAB_WALK_SESSION_TOKEN; // nothing this process starts inherits it

const scrub = (s) => {
  let t = String(s);
  if (token.length >= 4) t = t.split(token).join('[redacted]');
  return t.replace(/(bearer\s+)[A-Za-z0-9._~+/=-]+/gi, '$1[redacted]').replace(/om_[a-z]{3}_[A-Za-z0-9_-]{8,}/g, '[redacted]');
};

mkdirSync(join(out, 'screenshots'), { recursive: true });
// LAB_WALK_CHROMIUM: a Chromium already on the runner host, instead of Playwright's own download.
const browser = await chromium.launch({ headless: true, executablePath: process.env.LAB_WALK_CHROMIUM || undefined });
const context = await browser.newContext({
  ignoreHTTPSErrors: process.env.LAB_WALK_INSECURE_TLS === '1',
  viewport: { width: 1440, height: 900 },
  serviceWorkers: 'block',
});
await context.addInitScript((t) => {
  try { window.sessionStorage.setItem('onemind.token', t); } catch { /* the page then shows sign-in: a failure */ }
}, token);

// The read-only guard: a write never leaves the browser.
let blocked = [];
await context.route('**/*', (route) => {
  const req = route.request();
  if (SAFE.has(req.method())) return route.continue();
  blocked.push(`${req.method()} ${new URL(req.url()).pathname}`);
  return route.abort('blockedbyclient');
});

const rows = [];
for (const path of pages) {
  const page = await context.newPage();
  const errors = [];
  const failed = [];
  blocked = [];
  page.on('console', (m) => {
    // A request our own guard aborted logs ERR_BLOCKED_BY_CLIENT: recorded as a blocked write, not a page fault.
    if (m.type() === 'error' && !m.text().includes('ERR_BLOCKED_BY_CLIENT')) errors.push(`console: ${scrub(m.text()).slice(0, 300)}`);
  });
  page.on('pageerror', (e) => errors.push(`uncaught: ${scrub(e.message).slice(0, 300)}`));
  page.on('requestfailed', (r) => {
    const why = r.failure()?.errorText ?? '';
    if (why.includes('BLOCKED_BY_CLIENT')) return; // our own guard, recorded as blocked
    failed.push(`${r.method()} ${new URL(r.url()).pathname} ${why}`);
  });
  page.on('response', (r) => { if (r.status() >= 500) failed.push(`${r.request().method()} ${new URL(r.url()).pathname} ${r.status()}`); });
  const t0 = Date.now();
  let ready = true;
  let status = 0;
  try {
    const resp = await page.goto(base + path, { waitUntil: 'load', timeout: READY_MS });
    status = resp?.status() ?? 0;
    await page.waitForLoadState('networkidle', { timeout: READY_MS }).catch(() => undefined);
    // Ready: the signed-in shell is up (its main navigation), not the sign-in screen.
    await page.getByRole('navigation', { name: 'Main' }).first().waitFor({ state: 'visible', timeout: READY_MS });
  } catch (e) {
    ready = false;
    errors.unshift(`not ready: ${scrub(e.message).split('\n')[0].slice(0, 200)}`);
  }
  const ms = Date.now() - t0;
  const shot = join('screenshots', `${path.replace(/[^a-z0-9]+/gi, '_').replace(/^_|_$/g, '') || 'home'}.png`);
  await page.screenshot({ path: join(out, shot), fullPage: false }).catch(() => undefined);
  const row = { kind: 'page', method: 'GET', path, status, ms, outcome: 'pass', error_class: '', detail: '',
    extra: { screenshot: shot, errors: [...errors, ...failed], blocked_writes: [...new Set(blocked)] } };
  if (!ready) Object.assign(row, { outcome: 'fail', error_class: 'not_ready', detail: errors[0] });
  else if (failed.length) Object.assign(row, { outcome: 'fail', error_class: 'failed_requests', detail: failed[0] });
  else if (errors.length) Object.assign(row, { outcome: 'fail', error_class: 'console_errors', detail: errors[0] });
  rows.push(row);
  await page.close();
}
await browser.close();
writeFileSync(join(out, 'browser.json'), JSON.stringify(rows, null, 1));
