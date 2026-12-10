// SPDX-License-Identifier: Apache-2.0
// The dynamic dock (pin, unpin, reorder, running and recent, remembered per person) and the decluttered menu bar.
import { cleanup, fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { renderApp } from '../test/helpers';
import { DEFAULT_PINS, saveDockPrefs } from './dockPrefs';

function memory(): Storage {
  const m = new Map<string, string>();
  return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => void m.set(k, v), removeItem: (k) => void m.delete(k),
    clear: () => m.clear(), key: (i) => [...m.keys()][i] ?? null, get length() { return m.size; } };
}
let store: Storage;
const original = Object.getOwnPropertyDescriptor(window, 'localStorage');
// Node 25 shadows jsdom's localStorage (see test/setup.ts), so the test brings its own.
beforeEach(() => { store = memory(); Object.defineProperty(window, 'localStorage', { value: store, configurable: true }); });
afterEach(() => {
  vi.unstubAllGlobals();
  if (original) Object.defineProperty(window, 'localStorage', original);
  else delete (window as { localStorage?: Storage }).localStorage;
});

async function spacesDesktop(user: ReturnType<typeof userEvent.setup>) {
  renderApp({ token: 'owner-demo', route: '/settings/desktop' });
  await user.click(await screen.findByRole('checkbox', { name: 'Spaces desktop' }));
  await user.click(await screen.findByRole('button', { name: 'Close Settings' }));
  return screen.findByRole('navigation', { name: 'Main' });
}
const pinned = (nav: HTMLElement) => Array.from(within(nav).getByRole('list', { name: 'Pinned screens' }).querySelectorAll('.dsk-dock-label'), (l) => l.textContent);
const dynamic = (nav: HTMLElement) => Array.from(within(nav).queryByRole('list', { name: 'Running and recent' })?.querySelectorAll('.dsk-dock-label') ?? [], (l) => l.textContent);

it('opens dock options on a right click and unpins a place, which leaves the launcher but not the person', async () => {
  const user = userEvent.setup();
  const nav = await spacesDesktop(user);
  expect(pinned(nav)).toContain('Market');
  fireEvent.contextMenu(within(nav).getByRole('link', { name: 'Market' }));
  const menu = await screen.findByRole('menu', { name: 'Dock options for Market' });
  await user.click(within(menu).getByRole('menuitem', { name: 'Remove from dock' }));
  expect(screen.queryByRole('menu')).not.toBeInTheDocument();
  expect(pinned(nav)).not.toContain('Market');
  expect(pinned(nav)).toContain('Files');
  // Saved for this person only.
  const keys = Array.from({ length: store.length }, (_, i) => store.key(i)!).filter((k) => k.endsWith(':dock.v1'));
  expect(keys).toEqual(['onemind.person.owner:dock.v1']);
  expect(JSON.parse(store.getItem(keys[0]!)!).pinned).not.toContain('market');
});

it('moves a pinned place earlier or later, and the ends cannot move past the edge', async () => {
  const user = userEvent.setup();
  const nav = await spacesDesktop(user);
  const before = pinned(nav);
  expect(before.slice(0, 2)).toEqual(['Home', 'OneMap']);
  fireEvent.contextMenu(within(nav).getByRole('link', { name: 'Files' }));
  await user.click(within(await screen.findByRole('menu')).getByRole('menuitem', { name: 'Move earlier' }));
  const after = pinned(nav);
  expect(after.indexOf('Files')).toBe(before.indexOf('Files') - 1);
  fireEvent.contextMenu(within(nav).getByRole('link', { name: 'Home' }));
  expect(within(await screen.findByRole('menu')).getByRole('menuitem', { name: 'Move earlier' })).toBeDisabled();
});

it('shows what is running or was opened last after the pins, and a click on keep pins it', async () => {
  const user = userEvent.setup();
  renderApp({ token: 'owner-demo', route: '/settings/desktop' });
  await user.click(await screen.findByRole('checkbox', { name: 'Spaces desktop' }));
  const nav = await screen.findByRole('navigation', { name: 'Main' });
  expect(dynamic(nav)).toEqual(['Settings']);
  await user.click(await screen.findByRole('button', { name: 'Close Settings' }));
  expect(dynamic(nav)).toEqual(['Settings']); // closed, still recent
  fireEvent.contextMenu(within(nav).getByRole('link', { name: 'Settings' }));
  await user.click(within(await screen.findByRole('menu')).getByRole('menuitem', { name: 'Keep in dock' }));
  expect(dynamic(nav)).toEqual([]);
  expect(pinned(nav).at(-1)).toBe('Settings');
});

it('is still there after a reload for the same person', async () => {
  const user = userEvent.setup();
  renderApp({ token: 'owner-demo', route: '/settings/desktop' });
  await user.click(await screen.findByRole('checkbox', { name: 'Spaces desktop' }));
  await user.click(await screen.findByRole('button', { name: 'Close Settings' }));
  const nav = await screen.findByRole('navigation', { name: 'Main' });
  fireEvent.contextMenu(within(nav).getByRole('link', { name: 'Backups' }));
  await user.click(within(await screen.findByRole('menu')).getByRole('menuitem', { name: 'Remove from dock' }));
  expect(pinned(nav)).not.toContain('Backups');
  cleanup(); // a reload: the page is gone, only this browser's storage stays
  renderApp({ token: 'owner-demo', route: '/' });
  const again = await screen.findByRole('navigation', { name: 'Main' });
  expect(pinned(again)).not.toContain('Backups');
  expect(pinned(again)).toContain('Files');
});

it('lets an owner remove legacy pins one by one and saves once the dock fits the hub limit', async () => {
  saveDockPrefs('owner', { pinned: [...DEFAULT_PINS, 'activity', 'settings'], recent: [] });
  const writes: string[][] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url).pathname;
    if (path === '/v1/me/spaces') return Response.json({ version: 1, classic_desktop: false, active_space_id: 'overview', spaces: [] });
    if (path === '/v1/me/home') {
      if (init?.method === 'PUT') {
        const body = JSON.parse(String(init.body));
        writes.push(body.dock);
        return Response.json(body, { headers: { etag: '"2"' } });
      }
      return Response.json({ version: 3, layout: 'desktop', dock: ['sys:approvals'] }, { headers: { etag: '"1"' } });
    }
    return Response.json({ error: 'not_found' }, { status: 404 });
  }));
  renderApp({ token: 'owner-demo', mock: false });
  const user = userEvent.setup();
  const nav = await screen.findByRole('navigation', { name: 'Main' });
  fireEvent.contextMenu(within(nav).getByRole('link', { name: 'Backups' }));
  await user.click(within(await screen.findByRole('menu')).getByRole('menuitem', { name: 'Remove from dock' }));
  expect(pinned(nav)).not.toContain('Backups');
  expect(writes).toEqual([]);
  fireEvent.contextMenu(within(nav).getByRole('link', { name: 'Market' }));
  await user.click(within(await screen.findByRole('menu')).getByRole('menuitem', { name: 'Remove from dock' }));
  await waitFor(() => expect(writes).toHaveLength(1));
  expect(writes[0]).toHaveLength(8);
  expect(writes[0]?.[0]).toBe('sys:approvals');
  expect(writes[0]).not.toContain('sys:backups');
  expect(writes[0]).not.toContain('sys:market');
});

it('keeps only the time, the network, alerts, STOP and the person in the menu bar; the rest is in the control centre', async () => {
  const user = userEvent.setup();
  await spacesDesktop(user);
  const bar = screen.getByRole('banner');
  for (const gone of ['Search', 'Voice', 'Ask', 'Spaces']) expect(within(bar).queryByRole('button', { name: gone })).not.toBeInTheDocument();
  expect(within(bar).queryByRole('link', { name: /^Mode/ })).not.toBeInTheDocument();
  expect(within(bar).queryByRole('link', { name: /Current space/ })).not.toBeInTheDocument();
  expect(within(bar).getByRole('group', { name: 'Your place' })).toBeInTheDocument();
  expect(within(bar).getByRole('group', { name: 'Alerts' })).toBeInTheDocument();
  expect(within(bar).getByRole('button', { name: /^Account/ })).toBeInTheDocument();
  expect(within(bar).getByText('STOP')).toBeInTheDocument();
  await user.click(within(bar).getByRole('button', { name: 'Control centre' }));
  const panel = await screen.findByRole('region', { name: 'Quick settings' });
  for (const name of ['Search', 'Voice', 'Ask']) expect(within(panel).getByText(name)).toBeVisible();
  expect(within(panel).getByText(/^Spaces: /)).toBeVisible();
  expect(within(panel).getByText(/^Mode/)).toBeVisible();
});
