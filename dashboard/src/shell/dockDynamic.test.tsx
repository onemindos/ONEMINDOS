// SPDX-License-Identifier: Apache-2.0
// The dynamic dock (pin, unpin, reorder and restore, remembered per person) and the menu bar.
import { act, cleanup, fireEvent, renderHook, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { renderApp } from '../test/helpers';
import { appDockId, useDockPins } from './useDockPins';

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

async function spacesDesktop(user: ReturnType<typeof userEvent.setup>, options = { token: 'owner-demo', mock: true }) {
  renderApp({ ...options, route: '/settings/desktop' });
  const toggle = await screen.findByRole<HTMLInputElement>('checkbox', { name: 'Spaces desktop' });
  if (!toggle.checked) await user.click(toggle);
  await user.click(await screen.findByRole('button', { name: 'Close Settings' }));
  return screen.findByRole('navigation', { name: 'Main' });
}
const pinned = (nav: HTMLElement) => Array.from(within(nav).getByRole('list', { name: 'Pinned screens' }).querySelectorAll('.dsk-dock-label'), (l) => l.textContent).slice(2);
const dynamic = (nav: HTMLElement) => Array.from(within(nav).getByRole('list', { name: 'Open apps' }).querySelectorAll('.dsk-dock-label'), (l) => l.textContent);

it('shares pin changes between mounted consumers for the same person', () => {
  const { result } = renderHook(() => ({
    dock: useDockPins('owner'), apps: useDockPins('owner'), otherPerson: useDockPins('other'),
  }));
  const app = appDockId('jellyfin');
  expect(appDockId(app)).toBe(app);
  expect(appDockId('app:notes')).toBe('notes');
  act(() => {
    result.current.apps.setPinned(app, true);
    result.current.dock.setPinned('files', false);
  });
  expect(result.current.dock.isPinned(app)).toBe(true);
  expect(result.current.apps.isPinned('files')).toBe(false);
  expect(result.current.otherPerson.isPinned(app)).toBe(false);
  expect(result.current.otherPerson.isPinned('files')).toBe(true);
  expect(JSON.parse(store.getItem('onemind.person.owner:dock.v1')!).pinned).toContain(app);
});

function notesGateway({ withLibrary = false, withLegacy = false, withCalendar = false } = {}) {
  const note = { id: '00000000-0000-4000-8000-000000000001', kind: 'note', title: 'Garden plan', body: 'Plant beans',
    deleted: false, author: 'owner', version: 1, tags: [], shared_roles: [], shared_agents: [],
    created_at: '2026-12-01T16:00:00Z', updated_at: '2026-12-01T16:00:00Z' };
  const records = '/v1/builtin-apps/notes/records';
  vi.stubGlobal('fetch', vi.fn(async (input: string) => {
    const path = new URL(input).pathname;
    if (path === '/v1/me/spaces') return Response.json({
      version: 1, classic_desktop: false, active_space_id: 'overview',
      spaces: [{ id: 'overview', name: 'Overview', kind: 'panels', layout: 'one', split: 0.5, wallpaper: 'default', slots: [] }],
    }, { headers: { etag: '"s1"' } });
    if (path === '/v1/builtin-apps') return Response.json([
      { id: 'notes', name: 'Notes', state: 'records', route: '/apps/notes' },
      ...(withLibrary ? [{ id: 'library', name: 'Library', state: 'records', route: '/apps/library' }] : []),
      ...(withLegacy ? [{ id: 'legacy', name: 'Legacy', state: 'records', route: '/apps/legacy' }] : []),
      ...(withCalendar ? [{ id: 'calendar', name: 'Calendar', state: 'records', route: '/apps/calendar' }] : []),
    ]);
    if (path === records) return Response.json([note]);
    if (path === `${records}/${note.id}`) return Response.json(note);
    if (withCalendar && path === '/v1/builtin-apps/calendar/records') return Response.json([]);
    return Response.json({ error: 'not_found' }, { status: 404 });
  }));
  return note;
}

it('focuses and restores Notes and Calendar independently from the dock', async () => {
  const user = userEvent.setup();
  notesGateway({ withCalendar: true });
  store.setItem('onemind.person.owner:dock.v1', JSON.stringify({ pinned: ['notes', 'app:calendar'], recent: [] }));
  const nav = within(await spacesDesktop(user, { token: 'owner-demo', mock: false }));
  const notes = await nav.findByRole('link', { name: 'Notes' });
  const calendar = await nav.findByRole('link', { name: 'Calendar' });
  await user.click(notes);
  expect(notes).toHaveAttribute('aria-current', 'page');
  await user.click(calendar);
  expect(calendar).toHaveAttribute('aria-current', 'page');
  expect(notes).toHaveAttribute('data-open', 'true');
  expect(notes).not.toHaveAttribute('aria-current');
  await user.click(screen.getByRole('button', { name: 'Minimise Calendar' }));
  expect(notes).toHaveAttribute('aria-current', 'page');
  await user.click(screen.getByRole('button', { name: 'Minimise Notes' }));
  await user.click(calendar);
  expect(calendar).toHaveAttribute('aria-current', 'page');
  await user.click(notes);
  expect(notes).toHaveAttribute('aria-current', 'page');
  expect(calendar).toHaveAttribute('data-open', 'true');
  expect(calendar).not.toHaveAttribute('aria-current');
});

it('uses the fixed Legacy tile for its running records window', async () => {
  notesGateway({ withLegacy: true });
  const path = '/apps/legacy/records/example';
  renderApp({ token: 'owner-demo', mock: false, route: path });
  const links = within(await screen.findByRole('navigation', { name: 'Main' }));
  await waitFor(() => expect(links.getByRole('link', { name: 'Legacy' })).toHaveAttribute('href', path));
  expect(links.getByRole('link', { name: 'Legacy' })).toHaveAttribute('data-open', 'true');
});

it.each([
  { withLibrary: true, path: '/apps/library' },
  { withLibrary: false, path: '/library' },
])('keeps the first saved Library pin and restores one window from $path', async ({ withLibrary, path }) => {
  const user = userEvent.setup();
  notesGateway({ withLibrary });
  store.setItem('onemind.person.owner:dock.v1', JSON.stringify({
    pinned: ['files', 'app:library', 'home', 'library'], recent: [],
  }));
  const nav = await spacesDesktop(user, { token: 'owner-demo', mock: false });
  const links = within(nav);
  await waitFor(() => expect(links.getByRole('link', { name: 'Library' })).toHaveAttribute('href', path));
  expect(pinned(nav)).toEqual(['Files', 'Library', 'Home']);
  await user.click(links.getByRole('link', { name: 'Library' }));
  await user.click(await screen.findByRole('button', { name: 'Minimise Library' }));
  expect(links.getByRole('link', { name: 'Library' })).toHaveAttribute('data-open', 'true');
  await user.click(links.getByRole('link', { name: 'Library' }));
  expect(await screen.findByRole('button', { name: 'Minimise Library' })).toBeVisible();
  expect(links.getAllByRole('link', { name: 'Library' })).toHaveLength(1);
});

it('opens real Notes, restores the same note from the pin, and opens the owner Terminal screen', async () => {
  const user = userEvent.setup();
  const note = notesGateway();
  const nav = within(await spacesDesktop(user, { token: 'owner-demo', mock: false }));
  const notes = await nav.findByRole('link', { name: 'Notes' });
  expect(notes).toHaveAttribute('href', '/apps/notes');
  await user.click(notes);
  await user.click(await screen.findByRole('link', { name: note.title }));
  expect(await screen.findByRole('textbox', { name: 'Title' })).toHaveValue(note.title);
  expect(notes).toHaveAttribute('aria-current', 'page');
  await user.click(nav.getByRole('link', { name: 'Files' }));
  expect(notes).toHaveAttribute('data-open', 'true');
  expect(notes).not.toHaveAttribute('aria-current');
  await user.click(notes);
  expect(await screen.findByRole('textbox', { name: 'Title' })).toHaveValue(note.title);
  await user.click(screen.getByRole('button', { name: 'Minimise Notes' }));
  expect(notes).toHaveAttribute('href', `/apps/notes/records/${note.id}`);
  await user.click(notes);
  expect(await screen.findByRole('textbox', { name: 'Title' })).toHaveValue(note.title);
  expect(nav.queryByRole('link', { name: 'App' })).not.toBeInTheDocument();

  const terminal = nav.getByRole('link', { name: 'Terminal' });
  expect(terminal).toHaveAttribute('href', '/terminal');
  await user.click(terminal);
  expect(await screen.findByRole('link', { name: 'Open the terminal' })).toBeVisible();
});

it('a window with text that is not saved asks before it closes', async () => {
  const user = userEvent.setup();
  const note = notesGateway();
  const nav = within(await spacesDesktop(user, { token: 'owner-demo', mock: false }));
  await user.click(await nav.findByRole('link', { name: 'Notes' }));
  await user.click(await screen.findByRole('link', { name: note.title }));
  await user.type(await screen.findByRole('textbox', { name: 'Title' }), ' two');
  const shut = () => user.click(screen.getByRole('button', { name: 'Close Notes' }));
  await shut();
  await user.click(within(await screen.findByRole('dialog', { name: 'Save your changes?' })).getByRole('button', { name: 'Keep writing' }));
  expect(screen.getByRole('textbox', { name: 'Title' })).toHaveValue('Garden plan two');
  await shut();
  await user.click(within(await screen.findByRole('dialog', { name: 'Save your changes?' })).getByRole('button', { name: 'Do not save' }));
  await waitFor(() => expect(screen.queryByRole('region', { name: 'Notes' })).toBeNull());
});

it('keeps an adult’s custom order and filters the Terminal pin', async () => {
  const user = userEvent.setup();
  notesGateway();
  store.setItem('onemind.person.alex:dock.v1', JSON.stringify({ pinned: ['files', 'notes', 'terminal', 'home'], recent: [] }));
  const nav = await spacesDesktop(user, { token: 'adult-demo', mock: false });
  expect(await within(nav).findByRole('link', { name: 'Notes' })).toBeVisible();
  expect(pinned(nav)).toEqual(['Files', 'Notes', 'Home']);
  expect(within(nav).queryByRole('link', { name: 'Terminal' })).not.toBeInTheDocument();
});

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
  within(nav).getByRole('link', { name: 'Files' }).focus();
  await user.keyboard('{Shift>}{F10}{/Shift}');
  await user.click(within(await screen.findByRole('menu')).getByRole('menuitem', { name: 'Move earlier' }));
  const after = pinned(nav);
  expect(after.indexOf('Files')).toBe(before.indexOf('Files') - 1);
  fireEvent.contextMenu(within(nav).getByRole('link', { name: 'Home' }));
  const end = within(await screen.findByRole('menu')).getByRole('menuitem', { name: 'Move earlier' });
  expect(end).toHaveAttribute('aria-disabled', 'true');
  await user.click(end);
  expect(pinned(nav)).toEqual(after);
});

it('shows running windows after the pins and keeps a pinned window after it closes', async () => {
  const user = userEvent.setup();
  renderApp({ token: 'owner-demo', route: '/settings/desktop' });
  await user.click(await screen.findByRole('checkbox', { name: 'Spaces desktop' }));
  const nav = await screen.findByRole('navigation', { name: 'Main' });
  expect(dynamic(nav)).toEqual(['Settings']);
  fireEvent.contextMenu(within(nav).getByRole('link', { name: 'Settings' }));
  await user.click(within(await screen.findByRole('menu')).getByRole('menuitem', { name: 'Keep in dock' }));
  expect(dynamic(nav)).toEqual([]);
  expect(pinned(nav).at(-1)).toBe('Settings');
  await user.click(await screen.findByRole('button', { name: 'Close Settings' }));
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

it('has one item for each thing in the menu bar, and the everyday switches in the control centre', async () => {
  const user = userEvent.setup();
  await spacesDesktop(user);
  const bar = within(screen.getByRole('banner'));
  for (const gone of ['Search', 'Voice', 'Ask', 'Spaces']) expect(bar.queryByRole('button', { name: gone })).not.toBeInTheDocument();
  expect(bar.queryByRole('button', { name: /^Mode/ })).not.toBeInTheDocument();
  expect(bar.getAllByRole('button').map(button => button.getAttribute('aria-label')?.replace(/^.*(?=Notifications)/, ''))).toEqual([
    'OneMind menu', 'Workspaces, current: Home', 'Desktop menu', 'Box health: demo data', 'Network: Unknown', 'Sound', 'Control centre',
    // The clock is last: the person is in the OneMind menu.
    expect.stringMatching(/^Notifications/),
  ]);
  expect(bar.getByText('STOP')).toBeInTheDocument();
  await user.click(bar.getByRole('button', { name: 'Control centre' }));
  const panel = within(screen.getByRole('group', { name: 'Control centre' }));
  for (const name of ['Network', 'Bluetooth', 'Do not disturb', 'Mode', 'Search', 'Ask']) expect(panel.getByRole('button', { name: new RegExp(`^${name}`) })).toBeVisible();
  // No list of links: the menu, the dock and the Space's name have them.
  expect(panel.queryAllByRole('link')).toEqual([]);
});

// An app's page can have a header of its own; the bar comes first.
const theBar = () => screen.getAllByRole('banner')[0]!;
const barNames = () => within(theBar()).getAllByRole('button').map(button => button.getAttribute('aria-label'));
it('gives Notes its own item in the bar until the person hides it, and back from the menu of Notes', async () => {
  const user = userEvent.setup();
  const note = notesGateway();
  await spacesDesktop(user, { token: 'owner-demo', mock: false });
  const bar = within(theBar());
  await user.click(await bar.findByRole('button', { name: 'Notes' }));
  const panel = within(theBar().querySelector<HTMLElement>('[data-bar-item="app-notes"] .bar-panel')!);
  expect(panel.getByRole('link', { name: 'New note' })).toHaveAttribute('href', '/apps/notes?new=1');
  expect(await panel.findByRole('link', { name: note.title })).toHaveAttribute('href', `/apps/notes/records/${note.id}`);
  await user.click(panel.getByRole('button', { name: 'Hide from the bar' }));
  expect(barNames()).not.toContain('Notes');
  expect(JSON.parse(store.getItem('onemind.person.owner:bar.apps')!)).toEqual({ notes: false });

  await user.click(within(screen.getByRole('navigation', { name: 'Main' })).getByRole('link', { name: 'Notes' }));
  await user.click(await bar.findByRole('button', { name: 'Notes menu' }));
  await user.click(screen.getByRole('switch', { name: 'Show in the bar' }));
  expect(barNames()).toContain('Notes');
});
