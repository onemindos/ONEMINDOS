// SPDX-License-Identifier: Apache-2.0
// WO-78: a window, its menu, its dock tile and its buttons carry the name and icon of the app inside.
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter } from 'react-router';
import { App } from '../App';
import { DEMO_TOKENS } from '../api/fixtures';
import { MockApi } from '../api/mock';
import { ApiError, type CatalogApp } from '../api/types';
import type { BuiltinApp } from '../apps/registry';
import { personStorage } from '../data/prefs';
import { SessionProvider, useSession } from '../session';
import { openScreen, renderApp, seriousViolations } from '../test/helpers';
import { withClassicDesktop } from '../test/spacesHub';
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
  vi.useRealTimers();
  vi.unstubAllGlobals();
  if (original) Object.defineProperty(window, 'localStorage', original);
  else delete (window as { localStorage?: Storage }).localStorage;
});

/** A hub with these built-in apps. `list` may answer late. Market apps come from the shared fixtures (Jellyfin and so on). */
function hub(list: (token: string) => BuiltinApp[] | Response | Promise<BuiltinApp[]> = () => BUILTINS, spaces = true) {
  const answer = vi.fn(async (input: string, init?: RequestInit) => {
    const path = new URL(input).pathname;
    if (path === '/v1/me/spaces') return Response.json({
      version: 1, classic_desktop: false, active_space_id: 'overview',
      spaces: [{ id: 'overview', name: 'Overview', kind: 'panels', layout: 'one', split: 0.5, wallpaper: 'default', slots: [] }],
    }, { headers: { etag: '"s1"' } });
    if (path === '/v1/builtin-apps') {
      const answer = await list(new Headers(init?.headers).get('authorization')?.replace(/^Bearer /, '') ?? '');
      return answer instanceof Response ? answer : Response.json(answer);
    }
    if (path === '/v1/builtin-apps/notes/records') return Response.json([NOTE]);
    if (path === `/v1/builtin-apps/notes/records/${NOTE.id}`) return Response.json(NOTE);
    if (path.endsWith('/records')) return Response.json([]);
    return Response.json({ error: 'not_found' }, { status: 404 });
  });
  vi.stubGlobal('fetch', spaces ? answer : withClassicDesktop(answer));
}
const appWindow = () => waitFor(() => {
  const found = document.querySelector<HTMLElement>('[data-window-id^="app:"]');
  expect(found).not.toBeNull();
  return found!;
});
const dock = () => within(screen.getByRole('navigation', { name: 'Main' }));
/** Nothing the desktop draws around the page is called "App". */
function neverApp() {
  for (const node of document.querySelectorAll('.wm-title-text, .dsk-dock-label, .bar-app-name, [data-window-id] > .om-visually-hidden')) {
    expect(node.textContent).not.toMatch(/^App\b(?! not found)/);
  }
  expect(screen.queryByRole('button', { name: /\bApp( menu)?$/ })).toBeNull();
}

it('names an app address after the app, and every other screen as before', () => {
  const catalogue = [{ id: 'jellyfin', name: 'Jellyfin', icon: '/icons/jellyfin.png' }, { id: 'bare', name: '' }] as CatalogApp[];
  const names = { builtins: BUILTINS, loading: false, catalogue };
  const title = (path: string, over = {}) => identifyWindow(path, { ...names, ...over }).title;

  expect(identifyWindow('/apps/calendar', names)).toEqual({ title: 'Calendar', icon: 'apps', app: CALENDAR, source: 'onemind' });
  expect(title(`/apps/notes/records/${NOTE.id}?from=search#top`)).toBe('Notes');
  expect(identifyWindow('/apps/jellyfin/logs', names)).toEqual(
    { title: 'Jellyfin', icon: 'apps', source: 'self-hosted', app: { id: 'jellyfin', name: 'Jellyfin', icon: '/icons/jellyfin.png', category: undefined } });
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
  expect(title('/apps/onemap')).toBe('OneMap');
  expect(title('/apps/work')).toBe('Projects');
  expect(title('/library')).toBe('Library');
  expect(title('/apps/library')).toBe('Library');
  expect(title('/apps/library', { builtins: [LIBRARY] })).toBe('Library');

  expect(identifyWindow('/market/jellyfin', names)).toEqual({
    title: 'Market', icon: expect.any(String),
    screenApp: expect.objectContaining({ id: 'market', name: 'Market', icon: 'Storefront' }),
  });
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
  // Sending it to another workspace is in the window's menu, not a button that only says "1".
  expect(within(win).queryByRole('button', { name: /workspace/ })).toBeNull();
  expect(screen.getByRole('button', { name: `${name} menu` })).toHaveTextContent(name);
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
  expect(tile.querySelector('.dsk-dock-label')?.textContent).toBe('Open window');
  neverApp();
  expect(await seriousViolations()).toEqual([]);

  // The menu was opened before the name came: it stays open, and so does the focus.
  const user = userEvent.setup();
  await user.click(screen.getByRole('button', { name: 'Window menu' }));
  await act(async () => answer(BUILTINS));
  const trigger = await screen.findByRole('button', { name: 'Calendar menu' });
  expect(trigger).toHaveAttribute('aria-expanded', 'true');
  expect(screen.getByRole('group', { name: 'Calendar' })).toContainElement(document.activeElement as HTMLElement);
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

it('keeps an app in the dock under its own name after it closes, once the person pinned it', async () => {
  hub();
  const user = userEvent.setup();
  renderApp({ token: 'owner-demo', route: '/apps/calendar', mock: false });
  await screen.findByRole('button', { name: 'Close Calendar' });
  fireEvent.contextMenu(dock().getByRole('link', { name: 'Calendar' }));
  await user.click(within(await screen.findByRole('menu', { name: 'Dock options for Calendar' })).getByRole('menuitem', { name: 'Keep in dock' }));
  await user.click(screen.getByRole('button', { name: 'Close Calendar' }));
  await waitFor(() => expect(document.querySelector('[data-window-id^="app:"]')).toBeNull());
  const tile = dock().getByRole('link', { name: 'Calendar' });
  expect(tile).toHaveAttribute('href', '/apps/calendar');
  expect(tile).not.toHaveAttribute('data-open');
  const saved = JSON.parse(personStorage('owner')!.getItem('dock.v1')!) as { pinned: string[]; recent: string[] };
  expect(saved.pinned).toContain('app:calendar');
  expect(saved.pinned).toContain('notes');
  expect(saved.recent).not.toContain('app');
});

it('does not keep an app whose name is not known as recent', async () => {
  hub();
  const user = userEvent.setup();
  renderApp({ token: 'owner-demo', route: '/apps/ghost', mock: false });
  await user.click(await screen.findByRole('button', { name: 'Close App not found' }));
  await waitFor(() => expect(document.querySelector('[data-window-id^="app:"]')).toBeNull());
  expect(personStorage('owner')!.getItem('dock.v1') ?? '').not.toContain('app:ghost');
  expect(dock().queryByRole('link', { name: 'App not found' })).toBeNull();
});

it.each(['Close', 'Escape'])('closes with %s a window whose address holds a quote', async (way) => {
  hub();
  const user = userEvent.setup();
  renderApp({ token: 'owner-demo', route: '/apps/%22x', mock: false });
  const close = await screen.findByRole('button', { name: 'Close App not found' });
  if (way === 'Close') await user.click(close); else await user.keyboard('{Escape}');
  await waitFor(() => expect(document.querySelector('[data-window-id^="app:"]')).toBeNull());
});

it('tells the page of a window wholly behind another that nobody sees it', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] });
  hub(undefined, false);
  const asked = () => vi.mocked(fetch).mock.calls.filter(([url]) => new URL(String(url)).pathname === '/v1/storage/devices').length;
  const open = (path: string, x: number) => ({ path, rect: { x, y: 5, width: 50, height: 60 } });
  // Storage asks every 30 seconds.
  const inAMinute = async (market: number) => {
    personStorage('owner')!.setItem('shell.windows', JSON.stringify([open('/storage', 5), open('/market', market)]));
    const { unmount } = renderApp({ token: 'owner-demo', mock: false });
    await screen.findByRole('region', { name: 'Market' });
    await waitFor(() => expect(asked()).toBeGreaterThan(0));
    const before = asked();
    for (let i = 0; i < 6; i++) await act(async () => { await vi.advanceTimersByTimeAsync(10_000); });
    const more = asked() - before;
    unmount();
    vi.mocked(fetch).mockClear();
    return more;
  };
  expect(await inAMinute(40), 'beside it').toBe(2);
  expect(await inAMinute(5), 'behind it').toBe(1);
});

it('gives the classic dock the same name and icon', async () => {
  hub(undefined, false);
  renderApp({ token: 'owner-demo', route: '/apps/calendar', mock: false });
  await screen.findByRole('region', { name: 'Calendar' });
  const tile = dock().getByRole('link', { name: 'Calendar' });
  expect(tile.querySelector('.om-app-icon')).not.toBeNull();
  neverApp();
});

it('keeps the oldest window open and named when a ninth one opens', async () => {
  hub(undefined, false);
  const rect = { x: 0, y: 0, width: 50, height: 50 };
  personStorage('owner')!.setItem('shell.windows', JSON.stringify(
    ['/apps/calendar', '/approvals', '/files', '/backups', '/machines', '/updates', '/network', '/storage'].map((path) => ({ path, rect }))));
  const user = userEvent.setup();
  renderApp({ token: 'owner-demo', mock: false });
  await screen.findByRole('region', { name: 'Calendar' });
  await openScreen(user, /Market/);
  expect(await screen.findByRole('region', { name: 'Market' })).toBeInTheDocument();
  expect(screen.getByRole('region', { name: 'Calendar' })).toBeInTheDocument();
  expect(dock().getByRole('link', { name: 'Calendar' })).toBeInTheDocument();
  expect(screen.queryByText(/to make room/)).toBeNull();
  expect(screen.getByRole('region', { name: 'Storage' })).toBeInTheDocument();
});

it('asks for the built-in list on the classic desktop only while an app window is open', async () => {
  hub(undefined, false);
  const asked = () => vi.mocked(fetch).mock.calls.filter(([url]) => new URL(String(url)).pathname === '/v1/builtin-apps').length;
  const user = userEvent.setup();
  renderApp({ token: 'owner-demo', route: '/approvals', mock: false });
  await screen.findByRole('region', { name: 'Approvals' });
  await openScreen(user, /Market/);
  await screen.findByRole('region', { name: 'Market' });
  expect(asked()).toBe(0);
  const link = document.createElement('a');
  link.href = '/apps/calendar';
  screen.getByRole('main').append(link);
  fireEvent.click(link);
  expect(await screen.findByRole('region', { name: 'Calendar' })).toBeInTheDocument();
  expect(asked()).toBeGreaterThan(0);
});

/** Nothing around the page names this app: not in the bar, a title bar, a button, the dock or a label. What the page itself keeps is not the window's to say. */
function neverNamed(name: string) {
  for (const node of document.querySelectorAll('.dsk-preview-bar, .wm-title, [aria-label="Main"]')) expect(node).not.toHaveTextContent(name);
  for (const attribute of ['title', 'aria-label']) {
    const labelled = [...document.querySelectorAll(`[${attribute}*="${name}"]`)].filter((node) => !node.closest('.dsk-window-body'));
    expect(labelled).toEqual([]);
  }
  expect(screen.queryByRole('region', { name })).toBeNull();
}

type Answer = 'list' | 'shorter' | 403 | 500 | 'disconnected';
/** The hub answers the first read with the whole list, then each refresh with the next of `answers`. Which names show is checked after each. */
const REFRESHES: [string, [Answer, 'named' | 'gone'][]][] = [
  ['a shorter list', [['shorter', 'gone']]],
  ['a refusal, then a fault, a lost connection and the list again', [[403, 'gone'], [500, 'gone'], ['disconnected', 'gone'], ['list', 'named']]],
  ['a refusal, then a lost connection and a fault', [[403, 'gone'], ['disconnected', 'gone'], [500, 'gone']]],
  ['a fault or a lost connection with no refusal before it', [[500, 'named'], ['disconnected', 'named']]],
];
const failure = (answer: Answer) => answer === 'disconnected' ? new TypeError('Failed to fetch')
  : new ApiError(answer as number, answer === 403 ? 'permission_denied' : 'unknown', 'No.');

describe.each([
  ['a built-in app', '/apps/calendar', 'Calendar'],
  ['a Market app', '/apps/uptime-kuma', 'Uptime Kuma'],
])('the name of %s in its open window', (_, route, name) => {
  it.each(REFRESHES)('follows %s', async (_, answers) => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] });
    const market = name !== 'Calendar';
    let answer: Answer = 'list';
    hub(() => {
      if (market || answer === 'list') return BUILTINS;
      if (answer === 'shorter') return [NOTES];
      if (answer === 'disconnected') throw failure(answer);
      return Response.json({ error: answer === 403 ? 'permission_denied' : 'internal', message: 'No.' }, { status: answer });
    });
    const { getApi } = renderApp({ token: 'owner-demo', route, mock: false });
    await screen.findByRole('region', { name });
    expect(dock().getByRole('link', { name })).toBeInTheDocument();
    const whole = await getApi().apps();
    if (market) getApi().apps = async () => {
      if (answer === 'list') return whole;
      if (answer === 'shorter') return whole.filter((app) => app.name !== name);
      throw failure(answer);
    };
    for (const [next, shown] of answers) {
      answer = next;
      await act(async () => { await vi.advanceTimersByTimeAsync(31_000); });
      if (shown === 'gone') await waitFor(() => neverNamed(name));
      else {
        await screen.findByRole('region', { name });
        expect(screen.getByRole('button', { name: `${name} menu` })).toBeInTheDocument();
        expect(dock().getByRole('link', { name })).toBeInTheDocument();
      }
      neverApp();
    }
  });
});

it('keeps nothing of the last person when someone else signs in on the same address', async () => {
  // The window and the page inside it each ask.
  const waiting: ((apps: BuiltinApp[]) => void)[] = [];
  hub((token) => (token === 'owner-demo' ? BUILTINS : new Promise((resolve) => { waiting.push(resolve); })));
  let signIn: (token: string) => Promise<void> = async () => undefined;
  const Probe = () => { signIn = useSession().signIn; return null; };
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  render(<MemoryRouter initialEntries={['/apps/calendar']}>
    <SessionProvider deps={{ mock: false, makeApi: (token) => new MockApi(token), knownPrincipal: (token) => DEMO_TOKENS[token] }}>
      <Probe /><App mock={false} />
    </SessionProvider>
  </MemoryRouter>);
  await screen.findByRole('region', { name: 'Calendar' });
  await act(() => signIn('child-demo'));
  // Before the hub has answered for the new person, and after.
  const win = await appWindow();
  await waitFor(() => expect(within(win).getByRole('button', { name: 'Close window' })).toBeInTheDocument());
  neverNamed('Calendar');
  await act(async () => waiting.forEach((resolve) => resolve([NOTES])));
  await screen.findByRole('region', { name: 'App not found' });
  neverNamed('Calendar');
});
