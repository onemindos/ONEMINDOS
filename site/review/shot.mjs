// SPDX-License-Identifier: Apache-2.0
// Run from site/ with the locked tests/e2e dependencies installed.
import { createRequire } from 'node:module';
import { mkdir } from 'node:fs/promises';
import path from 'node:path';

const require = createRequire(new URL('../../tests/e2e/package.json', import.meta.url));
const { chromium } = require('@playwright/test');
const [origin, out, ...args] = process.argv.slice(2);
const routes = args.filter(arg => !arg.startsWith('--'));
const flags = args.filter(arg => arg.startsWith('--'));
const option = name => flags.find(arg => arg.startsWith(name + '='))?.slice(name.length + 1);
const mobile = flags.includes('--mobile');
const click = option('--click');
const look = option('--look');
const height = Number(option('--height') ?? (mobile ? 844 : 900));
const single = flags.includes('--file');
const fullPage = !single && !click && !flags.includes('--top');

if (!origin || !out || !routes.length || (single && routes.length !== 1) ||
    !Number.isInteger(height) || height < 1 || height > 8192 ||
    flags.some(arg => !/^(?:--mobile|--top|--file|--click=.+|--height=\d+|--look=[\w-]+)$/.test(arg))) {
  throw new Error('Usage: node review/shot.mjs <origin> <directory> / [paths] [--mobile] [--top] [--click=selector] [--look=name]');
}
const base = new URL(origin);
if (!['http:', 'https:'].includes(base.protocol) || base.username || base.password ||
    base.pathname !== '/' || base.search || base.hash) throw new Error('Provide a plain website origin.');
const outputs = new Set();
const jobs = routes.map(route => {
  const url = new URL(route, base);
  if (!route.startsWith('/') || url.origin !== base.origin || url.search || url.username || url.password) {
    throw new Error('Use same-site paths without credentials or query strings.');
  }
  const name = url.pathname.replace(/[^a-z0-9_-]+/gi, '_').replace(/^_+|_+$/g, '') || 'home';
  const suffix = (mobile ? '-mobile' : '') + (click ? '-clicked' : '') + (look ? '-' + look : '');
  const file = single ? out : path.join(out, name + suffix + '.png');
  if (outputs.has(file)) throw new Error('Two routes would save the same image.');
  outputs.add(file);
  return { url, file };
});

await mkdir(single ? path.dirname(out) : out, { recursive: true });
const executablePath = process.env.REVIEW_CHROMIUM;
const browser = await chromium.launch(executablePath ? { executablePath } : {});
let problems = 0;
try {
  const context = await browser.newContext({
    viewport: { width: mobile ? 390 : 1440, height },
    deviceScaleFactor: mobile ? 2 : 1, colorScheme: 'dark',
  });
  // Only the early design prototypes read this preference.
  if (look) await context.addInitScript(id => localStorage.setItem('onemind-site-look', id), look);
  for (const { url, file } of jobs) {
    const page = await context.newPage();
    const report = reason => { problems++; console.error(url.pathname, reason); };
    page.on('console', message => { if (message.type() === 'error') report('console error'); });
    page.on('pageerror', () => report('page exception'));
    page.on('requestfailed', request => report('failed ' + request.resourceType() + ' request'));
    const res = await page.goto(url.href, { waitUntil: 'networkidle' });
    if (!res?.ok()) report('HTTP ' + (res?.status() ?? 'unknown'));
    await page.evaluate(() => document.fonts.ready);
    if (click) {
      await page.locator(click).first().click();
      await page.waitForLoadState('networkidle');
    } else if (fullPage) {
      await page.evaluate(async () => {
        const bottom = document.documentElement.scrollHeight;
        for (let y = 0; y < bottom; y += 600) {
          window.scrollTo(0, y);
          await new Promise(resolve => setTimeout(resolve, 60));
        }
        window.scrollTo(0, 0);
      });
      await page.waitForLoadState('networkidle');
    }
    if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) report('horizontal overflow');
    await page.screenshot({ path: file, type: 'png', fullPage, animations: 'disabled' });
    await page.close();
  }
} finally {
  await browser.close();
}
console.log(`Captured ${jobs.length} page(s). Found ${problems} problem(s).`);
if (problems) process.exitCode = 1;
