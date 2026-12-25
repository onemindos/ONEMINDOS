// SPDX-License-Identifier: Apache-2.0
// WO-78: a window, its menu, its dock tile and its buttons carry the name and icon of the app inside.
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import type { CatalogApp } from '../api/types';
import type { BuiltinApp } from '../apps/registry';
import { personStorage } from '../data/prefs';
import { openScreen, renderApp, seriousViolations } from '../test/helpers';
import { identifyWindow } from './windowIdentity';

const builtin = (id: string, name: string, icon: string, route = `/apps/${id}`, state = 'records') =>
  ({ id, name, icon, color: '#3166BA', route, state, roles: ['owner'], kinds: [], panels: [] }) as unknown as BuiltinApp;
const NOTES = builtin('notes', 'Notes', 'NotePencil');
const CALENDAR = builtin('calendar', 'Calendar', 'CalendarDots');
const LEGACY = builtin('legacy', 'Legacy', 'Sparkle');
const LIBRARY = builtin('library', 'Library', 'Books', '/apps/library', 'existing');
const BUILTINS = [NOTES, CALENDAR, LEGACY];
const NOTE = { id: '00000000-0000-4000-8000-000000000001', kind: 'note', title: 'Garden plan', body: 'Plant beans',
  deleted: false, author: 'owner', version: 1, tags: [], shared_roles: [], shared_agents: [],
  created_at: '2026-12-01T16:00:00Z', updated_at: '2026-12-01T16:00:00Z' };

const original = Object.getOwnPropertyDescriptor(window, 'localStorage');
// Node 25 shadows jsdom's localStorage (see test/setup.ts), so the test brings its own.
beforeEach(() => {
  const values = new Map<string, string>();
  Object.defineProperty(window, 'localStorage', { configurable: true, value: {
    getItem: (k: string) => values.get(k) ?? null, setItem: (k: string, v: string) => void values.set(k, v),
    removeItem: (k: string) => void values.delete(k), clear: () => values.clear(), key: (i: number) => [...values.keys()][i] ?? null,
    get length() { return values.size; },
  } });
});
afterEach(() => {
  vi.unstubAllGlobals();
  if (original) Object.defineProperty(window, 'localStorage', original);
  else delete (window as { localStorage?: Storage }).localStorage;
});

/** A hub with these built-in apps. `list` may answer late. Market apps come from the shared fixtures (Jellyfin and so on). */
function hub(list: () => BuiltinApp[] | Promise<BuiltinApp[]> = () => BUILTINS, spaces = true) {
  vi.stubGlobal('fetch', vi.fn(async (input: string) => {
    const path = new URL(input).pathname;
    if (path === '/v1/me/spaces' && spaces) return Response.json({
      version: 1, classic_desktop: false, active_space_id: 'overview',
      spaces: [{ id: 'overview', name: 'Overview', kind: 'panels', layout: 'one', split: 0.5, wallpaper: 'default', slots: [] }],
    }, { headers: { etag: '"s1"' } });
    if (path === '/v1/builtin-apps') return Response.json(await list());
    if (path === '/v1/builtin-apps/notes/records') return Response.json([NOTE]);
    if (path === `/v1/builtin-apps/notes/records/${NOTE.id}`) return Response.json(NOTE);
    if (path.endsWith('/records')) return Response.json([]);
    return Response.json({ error: 'not_found' }, { status: 404 });
  }));
}
const appWindow = () => waitFor(() => {
  const found = document.querySelector<HTMLElement>('[data-window-id="app"]');
  expect(found).not.toBeNull();
  return found!;
});
const dock = () => within(screen.getByRole('navigation', { name: 'Main' }));
/** Nothing the desktop draws around the page is called "App". */
function neverApp() {
  for (const node of document.querySelectorAll('.wm-title-text, .dsk-dock-label, .dsk-preview-app, [data-window-id] > .om-visually-hidden')) {
    expect(node.textContent).not.toMatch(/^App\b(?! not found)/);
  }
  expect(screen.queryByRole('button', { name: /\bApp( window menu)?$/ })).toBeNull();
}

it('names an app address after the app, and every other screen as before', () => {
  const catalogue = [{ id: 'jellyfin', name: 'Jellyfin', icon: '/icons/jellyfin.png' }, { id: 'bare', name: '' }] as CatalogApp[];
  const names = { builtins: BUILTINS, loading: false, catalogue };
  const title = (path: string, over = {}) => identifyWindow(path, { ...names, ...over }).title;

  expect(identifyWindow('/apps/calendar', names)).toEqual({ title: 'Calendar', icon: 'apps', app: CALENDAR });
  expect(title(`/apps/notes/records/${NOTE.id}?from=search#top`)).toBe('Notes');
  expect(identifyWindow('/apps/jellyfin/logs', names)).toEqual(
    { title: 'Jellyfin', icon: 'apps', app: { id: 'jellyfin', name: 'Jellyfin', icon: '/icons/jellyfin.png' } });
  expect(title('/apps/bare')).toBe('bare');
  expect(title('/apps/ghost')).toBe('App not found');

  // The hub leaves out an app this person may not see: the address gives nothing away.
  expect(title('/apps/calendar', { builtins: [NOTES] })).toBe('App not found');

  // Not known yet: empty, never "App" and never "not found".
  expect(title('/apps/calendar', { builtins: undefined, loading: true })).toBe('');
  expect(title('/apps/jellyfin', { loading: true })).toBe('');
  expect(title('/apps/jellyfin', { catalogue: undefined })).toBe('');

  // An address the page sends on to a screen of its own is called after that screen (pages/AppRoute.tsx).
  expect(title('/apps/files')).toBe('Files');
  expect(title('/apps/home')).toBe('Home');
  expect(title('/apps/legacy/records/1')).toBe('Legacy');
  expect(title('/apps/library')).toBe('Offline library');
  expect(title('/apps/library', { builtins: [LIBRARY] })).toBe('Library');

  expect(identifyWindow('/market/jellyfin', names)).toEqual({ title: 'Market', icon: expect.any(String) });
  expect(title('/settings/users')).toBe('Settings');
});

it.each([
  ['a built-in app', '/apps/calendar', 'Calendar'],
  ['an address below an app', `/apps/notes/records/${NOTE.id}`, 'Notes'],
  ['an installed app', '/apps/uptime-kuma', 'Uptime Kuma'],
  ['an app the box does not have', '/apps/ghost', 'App not found'],
])('%s: title bar, window menu, buttons and dock tile agree', async (_, route, name) => {
  hub();
  renderApp({ token: 'owner-demo', route, mock: false });
  const win = await screen.findByRole('region', { name });
  expect(win.querySelector('.wm-title-text')).toHaveTextContent(new RegExp(`^${name}$`));
  for (const button of [`Move ${name}`, `Minimise ${name}`, `Maximise ${name}`, `Close ${name}`, `Resize ${name} (SE)`]) {
    expect(within(win).getByRole('button', { name: button })).toBeInTheDocument();
  }
  expect(within(win).getByRole('button', { name: `Workspace 1: Send ${name} to workspace 2` })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: `${name} window menu` })).toHaveTextContent(name);
  const tile = dock().getByRole('link', { name });
  expect(tile).toHaveAttribute('aria-current', 'page');
  expect(tile).toHaveAttribute('href', route);
  neverApp();
  // The icon is the app's own, in the title bar and in the dock.
  const known = name !== 'App not found';
  expect(!!win.querySelector('.wm-title .om-app-icon')).toBe(known);
  expect(!!tile.querySelector('.om-app-icon')).toBe(known);
});

it('stays empty until the names are loaded, with buttons that still say what they do', async () => {
  let answer: (apps: BuiltinApp[]) => void = () => undefined;
  hub(() => new Promise((resolve) => { answer = resolve; }));
  renderApp({ token: 'owner-demo', route: '/apps/calendar', mock: false });
  const win = await appWindow();
  expect(win.querySelector('.wm-title-text')).toBeEmptyDOMElement();
  expect(within(win).getByRole('button', { name: 'Close window' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Window menu' })).toHaveTextContent('');
  const tile = dock().getByRole('link', { name: 'Open window' });
  expect(tile.querySelector('.dsk-dock-label')).toBeEmptyDOMElement();
  neverApp();
  expect(await seriousViolations()).toEqual([]);

  // The menu was opened before the name came: it stays open, and so does the focus.
  const user = userEvent.setup();
  await user.click(screen.getByRole('button', { name: 'Window menu' }));
  await act(async () => answer(BUILTINS));
  const trigger = await screen.findByRole('button', { name: 'Calendar window menu' });
  expect(trigger).toHaveAttribute('aria-expanded', 'true');
  expect(trigger).toHaveFocus();
  expect(win.querySelector('.wm-title-text')).toHaveTextContent('Calendar');
  expect(dock().getByRole('link', { name: 'Calendar' })).toBeInTheDocument();
  expect(dock().queryByRole('link', { name: 'Open window' })).toBeNull();
});

it('never shows the name of an app the hub leaves out for this person', async () => {
  hub(() => [NOTES]);
  personStorage('kai')!.setItem('dock.v1', JSON.stringify({ pinned: ['files', 'app:calendar'], recent: ['app:calendar'] }));
  renderApp({ token: 'child-demo', route: '/apps/calendar', mock: false });
  await screen.findByRole('region', { name: 'App not found' });
  expect(document.body).not.toHaveTextContent('Calendar');
  expect(document.querySelector('[title*="Calendar"], [aria-label*="Calendar"]')).toBeNull();
});

it('asks for the list again when an app that was just switched on is opened', async () => {
  let on = false;
  hub(() => (on ? BUILTINS : [NOTES]));
  renderApp({ token: 'owner-demo', route: '/apps/notes', mock: false });
  expect(await screen.findByRole('region', { name: 'Notes' })).toBeInTheDocument();
  on = true;
  const link = document.createElement('a');
  link.href = '/apps/calendar';
  screen.getByRole('main').append(link);
  fireEvent.click(link);
  expect(await screen.findByRole('region', { name: 'Calendar' })).toBeInTheDocument();
});

it('keeps an app in the dock under its own name: recent after it closes, and pinned for good', async () => {
  hub();
  const user = userEvent.setup();
  renderApp({ token: 'owner-demo', route: '/apps/calendar', mock: false });
  await user.click(await screen.findByRole('button', { name: 'Close Calendar' }));
  await waitFor(() => expect(document.querySelector('[data-window-id="app"]')).toBeNull());
  const tile = dock().getByRole('link', { name: 'Calendar' });
  expect(tile).toHaveAttribute('href', '/apps/calendar');
  expect(tile).not.toHaveAttribute('data-open');
  fireEvent.contextMenu(tile);
  await user.click(within(await screen.findByRole('menu', { name: 'Dock options for Calendar' })).getByRole('menuitem', { name: 'Keep in dock' }));
  const saved = JSON.parse(personStorage('owner')!.getItem('dock.v1')!) as { pinned: string[]; recent: string[] };
  expect(saved.pinned).toContain('app:calendar');
  expect(saved.pinned).toContain('notes');
  expect(saved.recent).not.toContain('app');
});

it('gives the classic dock the same name and icon', async () => {
  hub(undefined, false);
  renderApp({ token: 'owner-demo', route: '/apps/calendar', mock: false });
  await screen.findByRole('region', { name: 'Calendar' });
  const tile = dock().getByRole('link', { name: 'Calendar' });
  expect(tile.querySelector('.om-app-icon')).not.toBeNull();
  neverApp();
});

it('says which app it closed to make room', async () => {
  hub(undefined, false);
  const rect = { x: 0, y: 0, width: 50, height: 50 };
  personStorage('owner')!.setItem('shell.windows', JSON.stringify(
    ['/apps/calendar', '/approvals', '/files', '/backups', '/machines', '/updates', '/network', '/storage'].map((path) => ({ path, rect }))));
  const user = userEvent.setup();
  renderApp({ token: 'owner-demo', mock: false });
  await screen.findByRole('region', { name: 'Calendar' });
  await openScreen(user, /Market/);
  expect(await screen.findByText('Closed Calendar to make room')).toBeInTheDocument();
});
