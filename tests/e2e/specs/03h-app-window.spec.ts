// SPDX-License-Identifier: Apache-2.0
/**
 * An installed app's window at the box's own screen, with the built dashboard and its service worker active.
 *
 * The hub gives the window's first page (/.onemind/open-app/<id>) only to a top-level page load of the dashboard
 * (core proxy.py, _open_screen), and only at http://localhost:8080 for the account of the box's screen. A test
 * browser is not that account. So a small server stands in front of the hub here: it hands on the hub's own
 * dashboard and service worker, and for the window's page alone it asks for the same three headers itself.
 */
import { createServer, type IncomingHttpHeaders, type Server } from 'node:http';
import type { AddressInfo } from 'node:net';
import { expect, test } from '@playwright/test';
import { hubEnv, type HubEnv } from '../lib/env';
import { skipUnlessExpected } from '../lib/expected';

const env = hubEnv();
const E = env as HubEnv;
skipUnlessExpected('missing' in env, 'missing' in env ? env.missing : '');

const APP_PAGE = '/.onemind/open-app/memos';
const FROM_DASHBOARD = { 'sec-fetch-site': 'same-origin', 'sec-fetch-mode': 'navigate', 'sec-fetch-dest': 'document' };
const PASSED_ON = ['content-type', 'content-security-policy', 'cache-control'];

let server: Server;
let origin: string;
let asked: IncomingHttpHeaders[];

test.beforeEach(async () => {
  asked = [];
  server = createServer((req, res) => {
    void (async () => {
      if (req.url === APP_PAGE) {
        asked.push(req.headers);
        const ok = Object.entries(FROM_DASHBOARD).every(([name, value]) => req.headers[name] === value);
        res.writeHead(ok ? 200 : 404, { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store' });
        return res.end(ok ? '<!doctype html><title>Memos</title><p>Opening app…</p>' : 'No such app.');
      }
      const answer = await fetch(`${E.url}${req.url}`, { method: req.method === 'HEAD' ? 'HEAD' : 'GET', redirect: 'manual' });
      const headers = PASSED_ON.flatMap((name) => (answer.headers.has(name) ? [[name, answer.headers.get(name)!]] : []));
      res.writeHead(answer.status, Object.fromEntries(headers));
      res.end(Buffer.from(await answer.arrayBuffer()));
    })().catch(() => res.destroy());
  });
  await new Promise<void>((done) => server.listen(0, '127.0.0.1', done));
  origin = `http://localhost:${(server.address() as AddressInfo).port}`;
});

test.afterEach(() => {
  server.closeAllConnections();
  server.close();
});

test("an app's window opens although the dashboard's service worker is active", async ({ page }) => {
  await page.goto(origin);
  await page.evaluate(() => navigator.serviceWorker.ready.then(() => undefined));
  await page.reload();
  expect(await page.evaluate(() => navigator.serviceWorker.controller?.scriptURL)).toBe(`${origin}/sw.js`);
  // The worker keeps the dashboard's start page for the time the box does not answer.
  const spare = () => page.evaluate(async () => (await (await caches.match('/'))?.text()) ?? '');
  await expect.poll(spare).toContain('<div id="root">');

  // The same steps as openScreenApp (dashboard/src/lib/openApp.ts), which itself runs at localhost:8080 only.
  const opened = page.waitForEvent('popup');
  await page.evaluate((path) => {
    const tab = window.open('about:blank', '_blank', 'popup')!;
    tab.opener = null;
    tab.location.replace(`${window.location.origin}${path}`);
  }, APP_PAGE);
  const app = await opened;
  await app.waitForURL(`${origin}${APP_PAGE}`);
  await expect(app.locator('body')).toHaveText('Opening app…');
  expect(asked).toHaveLength(1);
  expect(asked[0]).toMatchObject(FROM_DASHBOARD);
  expect(await spare()).toContain('<div id="root">');
});
