// SPDX-License-Identifier: Apache-2.0
// WO-115: an app that is installed but does not run is still installed. `installed` from the hub is true only while the
// app runs, so each place that lists or links an app is opened here, in the whole dashboard, with a stopped one.
import { buildPaletteCommands } from '@onemind/ui';
import { cleanup, fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { MockApi } from '../api/mock';
import type { CatalogApp } from '../api/types';
import { toPaletteApp } from '../data/adapters';
import { homeLayoutStore } from '../data/prefs';
import { renderApp } from '../test/helpers';
import { newSpacesDocument, spacesResponse } from '../test/spacesHub';
import { layoutModeStore } from './layoutMode';

const T = { timeout: 4000 };
const OWN_PAGE = '/installed/uptime-kuma';
let stopped: CatalogApp;
const original = Object.getOwnPropertyDescriptor(window, 'localStorage');

beforeEach(async () => {
  const m = new Map<string, string>(); // Node 25 shadows jsdom's localStorage (see test/setup.ts)
  Object.defineProperty(window, 'localStorage', { configurable: true, value: {
    getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v), removeItem: (k: string) => void m.delete(k),
    clear: () => m.clear(), key: (i: number) => [...m.keys()][i] ?? null, get length() { return m.size; } } });
  const all = (await new MockApi('owner-demo').apps()).map((a) => (a.id === 'uptime-kuma' ? { ...a, installed: false, status: 'stopped' as const } : a));
  stopped = all.find((a) => a.id === 'uptime-kuma')!;
  vi.spyOn(MockApi.prototype, 'apps').mockResolvedValue(all);
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  if (original) Object.defineProperty(window, 'localStorage', original);
  else delete (window as { localStorage?: Storage }).localStorage;
});

it('the launcher lists it under "Your apps" and leads to its own page', async () => {
  renderApp({ token: 'owner-demo' });
  await userEvent.click(await screen.findByRole('button', { name: /screens and apps/ }, T));
  const mine = within(await screen.findByRole('dialog', { name: 'Launcher' })).getByRole('region', { name: 'Your apps' });
  expect(within(mine).getByRole('link', { name: /Uptime Kuma/ })).toHaveAttribute('href', OWN_PAGE);
});

it('pinned on Home, it stays in the dock and leads to its own page', async () => {
  const home = homeLayoutStore();
  home.save('owner', { version: 1, widgets: [], pinned: ['uptime-kuma'] });
  renderApp({ token: 'owner-demo' });
  await screen.findByRole('button', { name: /screens and apps/ }, T);
  const dock = screen.getByRole('navigation', { name: 'Main' });
  await waitFor(() => expect(within(dock).getByRole('link', { name: /Uptime Kuma/ })).toHaveAttribute('href', OWN_PAGE));
});

it('Home in the Console view lists it and leads to its own page, not to the Market', async () => {
  layoutModeStore('owner').save('console');
  renderApp({ token: 'owner-demo' });
  const grid = await screen.findByRole('region', { name: 'Your apps' }, T);
  expect(await within(grid).findByRole('link', { name: /Uptime Kuma/ })).toHaveAttribute('href', OWN_PAGE);
});

it('"Recent" leads to its own page', async () => {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const path = new URL(url).pathname;
    // "Recent" is on the classic Home: the person's saved choice, which only the box can confirm.
    if (path === '/v1/me/spaces') return spacesResponse(newSpacesDocument({ classic_desktop: true }));
    if (path !== '/v1/me/home') return Response.json({}, { status: 404 });
    return Response.json({ version: 3, layout: 'classic', recent: ['app:uptime-kuma'] }, { headers: { ETag: '"1"' } });
  }));
  renderApp({ token: 'owner-demo', mock: false });
  const recent = (await screen.findByRole('heading', { name: 'Recent' }, T)).closest('.dash-recent') as HTMLElement;
  expect(await within(recent).findByRole('link', { name: 'Uptime Kuma' }, T)).toHaveAttribute('href', OWN_PAGE);
});

it('the number beside "Installed" in the Market is the number of apps in that list', async () => {
  renderApp({ token: 'owner-demo', route: '/market' });
  const link = within(await screen.findByRole('navigation', { name: 'Market' }, T)).getByRole('link', { name: /^Installed/ });
  const n = await within(link).findByLabelText(/^\d+$/);
  const shown = n.textContent;
  cleanup();
  renderApp({ token: 'owner-demo', route: '/installed' });
  const list = await screen.findByRole('list', { name: 'Installed apps' }, T);
  expect(within(list).getByRole('link', { name: 'Uptime Kuma' })).toBeInTheDocument();
  expect(shown).toBe(String(within(list).getAllByRole('listitem').length));
});

it('the command palette finds it as stopped, and offers neither to install nor to restart it', async () => {
  renderApp({ token: 'owner-demo' });
  await screen.findByRole('button', { name: /screens and apps/ }, T);
  fireEvent.keyDown(document.body, { key: 'k', ctrlKey: true });
  await userEvent.type(await screen.findByRole('combobox'), 'uptime');
  expect(await screen.findByRole('option', { name: /^Uptime Kuma.*Stopped/ })).toBeVisible();
  expect(screen.queryByRole('option', { name: /Request (install|restart) of Uptime Kuma/ })).toBeNull();
});

// What the hub takes: core/onemind_core/lifecycle.py, app.restart from installed, failed and unknown only.
it.each([
  ['installed', true, true], ['failed', false, true], ['unknown', false, true],
  ['stopped', false, false], ['starting', false, false], ['updating', false, false], ['rolling_back', false, false], ['removing', false, false],
])('the palette on an app that is %s offers a restart only when the hub takes one, and never an install', (status, installed, restart) => {
  const ids = buildPaletteCommands({ now: 0, apps: [toPaletteApp({ ...stopped, status, installed } as CatalogApp)], nodes: [], pending: [], canApprove: true }).map((c) => c.id);
  expect(ids).toContain('app:uptime-kuma');
  expect(ids).not.toContain('req:install:uptime-kuma');
  expect(ids.includes('req:restart:uptime-kuma')).toBe(restart);
});

it('an app that is not on the box is still offered for install', () => {
  const app = toPaletteApp({ ...stopped, status: 'not_installed' } as CatalogApp);
  expect(buildPaletteCommands({ now: 0, apps: [app], nodes: [], pending: [], canApprove: true }).map((c) => c.id)).toContain('req:install:uptime-kuma');
});
