// SPDX-License-Identifier: Apache-2.0
// public/sw.js: static files and the shell only. API answers, authenticated requests, other
// origins and non-GET requests are never touched, never cached.
import { afterEach, describe, expect, it, vi } from 'vitest';

import SCREEN from '../public/sw-screen.js?raw';
import SRC from '../public/sw.js?raw';
import { registerServiceWorker } from './pwa';

interface Ev {
  request: { method: string; url: string; mode: string; headers: Headers };
  responded: boolean;
  respondWith(p: Promise<unknown>): void;
}

function boot() {
  const listeners: Record<string, (e: unknown) => void> = {};
  const puts: string[] = [];
  const store = new Map<string, unknown>();
  const cache = { put: async (k: unknown, v: unknown) => void (puts.push(typeof k === 'string' ? k : (k as { url: string }).url), store.set(typeof k === 'string' ? k : (k as { url: string }).url, v)) };
  const caches = { open: async () => cache, match: async (k: unknown) => store.get(typeof k === 'string' ? k : (k as { url: string }).url), keys: async () => [], delete: async () => true };
  const fetched: string[] = [];
  const fetchFn = async (r: { url: string }) => {
    fetched.push(r.url);
    return { ok: true, type: 'basic', clone() { return this; } };
  };
  const self = { location: { origin: 'https://box.local' }, addEventListener: (n: string, f: (e: unknown) => void) => void (listeners[n] = f), skipWaiting() {}, clients: { claim() {} } };
  new Function('self', 'caches', 'fetch', 'URL', 'Response', SRC)(self, caches, fetchFn, URL, { error: () => 'err' });
  const fire = (url: string, o: { method?: string; mode?: string; headers?: Record<string, string> } = {}) => {
    const ev: Ev = { request: { method: o.method ?? 'GET', url, mode: o.mode ?? 'cors', headers: new Headers(o.headers) }, responded: false, respondWith(p) { this.responded = true; void p; } };
    listeners.fetch!(ev);
    return ev.responded;
  };
  return { fire, puts, fetched };
}

describe('service worker', () => {
  it('never handles the API, health, MCP or OpenAPI paths', () => {
    const { fire } = boot();
    for (const p of ['/v1/actions', '/v1/me', '/v1/notifications?limit=100', '/healthz', '/mcp', '/openapi.json']) expect(fire(`https://box.local${p}`)).toBe(false);
  });

  it('never handles requests with credentials, other origins or non-GET', () => {
    const { fire } = boot();
    expect(fire('https://box.local/assets/app.js', { headers: { Authorization: 'Bearer x' } })).toBe(false);
    expect(fire('https://evil.example/assets/app.js')).toBe(false);
    expect(fire('https://box.local/assets/app.js', { method: 'POST' })).toBe(false);
    expect(fire('https://box.local/v1/actions', { mode: 'navigate' })).toBe(false);
  });

  it('handles static assets and navigations, and caches only those', async () => {
    const { fire, puts } = boot();
    expect(fire('https://box.local/assets/app-123.js')).toBe(true);
    expect(fire('https://box.local/brand/favicon.svg')).toBe(true);
    expect(fire('https://box.local/approvals', { mode: 'navigate' })).toBe(true);
    await new Promise((r) => setTimeout(r, 10));
    expect(puts.every((u) => !u.includes('/v1/'))).toBe(true);
    expect(puts.length).toBeGreaterThan(0);
  });

  it("never handles the hub's own pages, an installed app's window among them", () => {
    const { fire } = boot();
    const own = ['/.onemind/open-app/memos', '/.onemind/screen-app', '/.onemind', '/v1', '/v1/me', '/healthz', '/mcp', '/openapi.json',
      '/signin', '/dav', '/dav/Photos/', '/pim-dav/', '/.well-known/caldav', '/.well-known/carddav'];
    for (const p of own) expect(fire(`https://box.local${p}`, { mode: 'navigate' }), p).toBe(false);
    // Only whole names: a page of the dashboard that merely begins alike stays the worker's.
    for (const p of ['/davis', '/signing', '/v10', '/files', '/apps/notes']) expect(fire(`https://box.local${p}`, { mode: 'navigate' }), p).toBe(true);
  });

  it("keeps only the dashboard's own start page as the spare one", async () => {
    const { fire, puts } = boot();
    for (const p of ['/apps/memos/', '/licenses/font.html', '/brand/favicon.svg', '/approvals', '/%2eonemind/open-app/memos']) fire(`https://box.local${p}`, { mode: 'navigate' });
    await new Promise((r) => setTimeout(r, 10));
    expect(puts).toEqual([]);
    expect(fire('https://box.local/?kiosk=1', { mode: 'navigate' })).toBe(true);
    await new Promise((r) => setTimeout(r, 10));
    expect(puts).toEqual(['/']);
  });
});

describe('the box\'s own screen', () => {
  afterEach(() => { window.history.replaceState(null, '', '/'); window.sessionStorage.clear(); Reflect.deleteProperty(navigator, 'serviceWorker'); });
  const registered = async (address: string) => {
    window.history.replaceState(null, '', address);
    const register = vi.fn(async () => undefined);
    Object.defineProperty(navigator, 'serviceWorker', { configurable: true, value: { register } });
    registerServiceWorker(true);
    window.dispatchEvent(new Event('load'));
    return register.mock.calls as unknown[][];
  };

  it('has a second worker for its STOP and control windows only there', async () => {
    expect(await registered('/')).toEqual([['/sw.js', { scope: '/' }]]);
    expect(await registered('/?kiosk=1&desktop=1')).toContainEqual(['/sw-screen.js', { scope: '/desktop-' }]);
  });

  it('answers no request in that worker: the browser asks the box itself', () => {
    expect(SCREEN).not.toMatch(/addEventListener\(\s*['"]fetch|onfetch|respondWith/);
  });
});
