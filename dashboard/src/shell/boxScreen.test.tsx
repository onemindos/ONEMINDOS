// SPDX-License-Identifier: Apache-2.0
// WO-75, points 5 and 6 in the whole app: what the dock and the Apps list have at the box's own screen, and only there.
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../api/types';
import { renderApp } from '../test/helpers';
import { ASK_ELSEWHERE_MS, ASK_MS, OPEN_TIMEOUT_MS, failureSentence } from './boxScreen';

type Hub = {
  /** What GET /v1/instance/screen says: a body, a status, or nothing yet. */
  screen: object | number | 'waiting';
  open: (program: string, signal?: AbortSignal | null) => Response | Promise<Response>;
  asked: number;
  countReads: number;
  count?: number;
  recoveryLocks: number;
  opened: { program: string; auth: string | null }[];
  /** The question whether the box's lock takes over after a sign-out: what was sent, and the answer. */
  seatAsked: unknown[];
  seat: () => Response | Promise<Response>;
};
let hub: Hub;
let store: Storage;
const original = Object.getOwnPropertyDescriptor(window, 'localStorage');
const AT_THE_BOX = { programs: ['browser', 'terminal', 'files'], battery: { percent: 82, charging: false }, network: 'wifi' };
const DOCK = 'onemind.person.owner:dock.v1';

function memory(): Storage {
  const m = new Map<string, string>();
  return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => void m.set(k, v), removeItem: (k) => void m.delete(k),
    clear: () => m.clear(), key: (i) => [...m.keys()][i] ?? null, get length() { return m.size; } };
}

beforeEach(() => {
  store = memory(); // Node 25 shadows jsdom's localStorage (see test/setup.ts)
  Object.defineProperty(window, 'localStorage', { value: store, configurable: true });
  hub = { screen: AT_THE_BOX, asked: 0, countReads: 0, recoveryLocks: 0, opened: [], seatAsked: [], seat: () => Response.json({ error: 'not_found' }, { status: 404 }), open: (program) => Response.json({ program, came_forward: false }) };
  vi.stubGlobal('fetch', vi.fn(async (input: string, init?: RequestInit) => {
    const { pathname: path, searchParams } = new URL(input, window.location.origin);
    if (path === '/v1/instance/screen') {
      if (searchParams.has('count_programs')) {
        hub.countReads += 1;
        return Response.json({ open_program_count: hub.count });
      }
      hub.asked += 1;
      if (hub.screen === 'waiting') return new Promise<Response>(() => undefined);
      return typeof hub.screen === 'number' ? Response.json({ error: 'x' }, { status: hub.screen }) : Response.json(hub.screen);
    }
    if (path === '/v1/instance/screen/open') {
      const { program } = JSON.parse(String(init?.body)) as { program: string };
      hub.opened.push({ program, auth: new Headers(init?.headers).get('Authorization') });
      return hub.open(program, init?.signal);
    }
    if (path === '/v1/auth/screen/handoff/idle') {
      hub.seatAsked.push(JSON.parse(String(init?.body)));
      return hub.seat();
    }
    if (path === '/v1/auth/screen/handoff/fallback-lock') {
      expect(init?.method).toBe('POST');
      hub.recoveryLocks += 1;
      return new Response(null, { status: 204 });
    }
    if (path === '/v1/me/spaces') return Response.json({
      version: 1, classic_desktop: false, active_space_id: 'overview',
      spaces: [{ id: 'overview', name: 'Overview', kind: 'panels', layout: 'one', split: 0.5, wallpaper: 'default', slots: [] }],
    }, { headers: { etag: '"s1"' } });
    if (path === '/v1/builtin-apps') return Response.json([{ id: 'terminal', name: 'Terminal', route: '/terminal', state: 'existing' }]);
    if (path === '/v1/system-apps' || path === '/v1/sites') return Response.json([]);
    return Response.json({ error: 'not_found' }, { status: 404 });
  }));
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  if (original) Object.defineProperty(window, 'localStorage', original);
  else delete (window as { localStorage?: Storage }).localStorage;
});

async function dock(options: { token?: string; route?: string } = {}) {
  renderApp({ token: options.token ?? 'owner-demo', mock: false, route: options.route ?? '/' });
  const nav = await screen.findByRole('navigation', { name: 'Main' }, { timeout: 4000 });
  await within(nav).findByRole('list', { name: 'Pinned screens' }, { timeout: 4000 });
  await waitFor(() => expect(hub.asked).toBeGreaterThan(0));
  return nav;
}
const labels = (nav: HTMLElement, list: string) =>
  Array.from(within(nav).queryByRole('list', { name: list })?.querySelectorAll('.dsk-dock-label') ?? [], (l) => l.textContent);
const saved = () => JSON.parse(store.getItem(DOCK) ?? '{}') as { pinned?: string[]; removed?: string[] };

it('shows the exact program count once from the OneMind menu and Cancel leaves the desk open', async () => {
  const user = userEvent.setup();
  hub.count = 4;
  await dock();
  await user.click(screen.getByRole('button', { name: 'OneMind menu' }));
  const leave = within(screen.getByRole('group', { name: 'Leave' }));
  await user.click(leave.getByRole('button', { name: /^Sign out/ }));
  const question = await screen.findByRole('dialog', { name: 'Sign out of this screen?' });
  expect(question).toHaveTextContent('This closes 4 open programs on this screen.');
  expect(question).toHaveTextContent('Unsaved changes may be lost.');
  expect(within(question).getByRole('button', { name: 'Sign out' })).toBeVisible();
  await user.click(within(question).getByRole('button', { name: 'Cancel' }));
  expect(screen.queryByRole('dialog', { name: 'Sign out of this screen?' })).toBeNull();
  expect(screen.getByRole('navigation', { name: 'Main' })).toBeVisible();
  expect(hub.countReads).toBe(1);
});

it('uses the same single confirmation from the native bar and handles the singular', async () => {
  hub.count = 1;
  await dock({ route: '/?kiosk=1&open=sign-out' });
  const question = await screen.findByRole('dialog', { name: 'Sign out of this screen?' });
  expect(question).toHaveTextContent('This closes 1 open program on this screen.');
  expect(hub.countReads).toBe(1);
  await userEvent.click(within(question).getByRole('button', { name: 'Sign out' }));
  await waitFor(() => expect(screen.queryByRole('navigation', { name: 'Main' })).toBeNull());
});

it('asks before it signs out when the number of open programs is not known, and Cancel leaves the desk open', async () => {
  await dock({ route: '/?kiosk=1&open=sign-out' });
  const question = await screen.findByRole('dialog', { name: 'Sign out of this screen?' });
  expect(question).toHaveTextContent('This closes every program that is open on this screen.');
  expect(question).toHaveTextContent('Unsaved changes may be lost.');
  expect(question).not.toHaveTextContent(/unknown|undefined|\d/);
  await userEvent.click(within(question).getByRole('button', { name: 'Cancel' }));
  expect(screen.queryByRole('dialog', { name: 'Sign out of this screen?' })).toBeNull();
  expect(screen.getByRole('navigation', { name: 'Main' })).toBeVisible();
  // Asked again, and this time meant.
  await userEvent.click(screen.getByRole('button', { name: 'OneMind menu' }));
  await userEvent.click(within(screen.getByRole('group', { name: 'Leave' })).getByRole('button', { name: /^Sign out/ }));
  await userEvent.click(within(await screen.findByRole('dialog', { name: 'Sign out of this screen?' })).getByRole('button', { name: 'Sign out' }));
  await waitFor(() => expect(screen.queryByRole('navigation', { name: 'Main' })).toBeNull());
  expect(hub.countReads).toBe(2);
});

it('signs out without a dialog when no program is open', async () => {
  hub.count = 0;
  renderApp({ token: 'owner-demo', mock: false, route: '/?kiosk=1&open=sign-out' });
  await waitFor(() => expect(hub.countReads).toBe(1));
  await waitFor(() => expect(screen.queryByRole('navigation', { name: 'Main' })).toBeNull());
  expect(screen.queryByRole('dialog', { name: 'Sign out of this screen?' })).toBeNull();
});

it('signs out on another device without requesting the box program count', async () => {
  hub.screen = 404;
  await dock();
  await userEvent.click(screen.getByRole('button', { name: 'OneMind menu' }));
  const leave = within(screen.getByRole('group', { name: 'Leave' }));
  await userEvent.click(leave.getByRole('button', { name: /^Sign out/ }));
  await waitFor(() => expect(screen.queryByRole('navigation', { name: 'Main' })).toBeNull());
  expect(hub.countReads).toBe(0);
  expect(hub.seatAsked).toEqual([]);
  expect(screen.queryByRole('dialog', { name: 'Sign out of this screen?' })).toBeNull();
});

describe('"Switch person" in the OneMind menu', () => {
  const HOME = window.location.href; // http://localhost: the address of the box's own screen, and of these tests
  const { jsdom } = globalThis as unknown as { jsdom: { reconfigure(to: { url: string }): void } };
  afterEach(() => { sessionStorage.clear(); jsdom.reconfigure({ url: HOME }); });

  /** What the menu offers under "Leave". */
  async function leaveRows() {
    renderApp({ token: 'owner-demo', mock: false, route: '/' });
    await screen.findByRole('navigation', { name: 'Main' }, { timeout: 4000 });
    await waitFor(() => expect(hub.asked).toBeGreaterThan(0));
    await userEvent.click(screen.getByRole('button', { name: 'OneMind menu' }));
    return within(screen.getByRole('group', { name: 'Leave' })).getAllByRole('button').map((row) => row.textContent?.split(' ').slice(0, 2).join(' '));
  }

  it.each([
    ['says that it is', AT_THE_BOX],
    ['has not answered', 'waiting'],
    ['does not know this window', 404],
  ] as const)('is not offered at the address of the box\'s own screen, also when the hub %s', async (_, answer) => {
    hub.screen = answer;
    expect(await leaveRows()).toEqual(['Lock screen', 'Sign out']);
  });

  it('is not offered in a window of the box\'s own launcher, whatever its address', async () => {
    jsdom.reconfigure({ url: 'https://onemind.local/' });
    sessionStorage.setItem('onemind.kiosk', '1');
    hub.screen = 404;
    expect(await leaveRows()).toEqual(['Lock screen', 'Sign out']);
  });

  it('is offered on another device, and opens the sign-in for somebody else', async () => {
    jsdom.reconfigure({ url: 'https://onemind.local/' });
    hub.screen = 404;
    expect(await leaveRows()).toEqual(['Switch person', 'Lock screen', 'Sign out']);
    await userEvent.click(screen.getByRole('button', { name: 'Switch person' }));
    expect(await screen.findByRole('heading', { level: 1, name: 'Switch person' })).toBeVisible();
  });
});

describe('the window that the box\'s own bar opens to sign out', () => {
  const address = '/?kiosk=1&open=sign-out'; // without desktop=1, so nothing has asked about the lock before
  const watched = () => Response.json({ lease_ms: 0, covered: false, fresh: false });
  const never = () => new Promise<Response>(() => undefined);
  const formTitle = () => screen.findByRole('heading', { level: 1, name: 'Sign in to OneMind' });
  let watch: MutationObserver | undefined;
  beforeEach(() => window.history.replaceState(null, '', address));
  afterEach(() => {
    watch?.disconnect();
    window.history.replaceState(null, '', '/');
    sessionStorage.removeItem('onemind.kiosk');
  });

  /** Opens the window and keeps every field and title of the sign-in page that was drawn at any moment. */
  function openWindow() {
    const seen = { fields: 0, titles: new Set<string>() };
    watch = new MutationObserver(() => {
      seen.fields += document.querySelectorAll('.dash-signin input, .dash-signin form').length;
      const title = document.querySelector('.dash-signin h1')?.textContent;
      if (title) seen.titles.add(title);
    });
    watch.observe(document.body, { childList: true, subtree: true });
    return { seen, app: renderApp({ token: 'owner-demo', mock: false, route: address }) };
  }
  const question = () => screen.findByRole('dialog', { name: 'Sign out of this screen?' }, { timeout: 4_000 });
  const confirm = async () => fireEvent.click(within(await question()).getByRole('button', { name: 'Sign out' }));

  it.each([0, 1])('shows "Signing out…" and never the form, with %i open programs', async (count) => {
    hub.count = count;
    hub.seat = watched;
    const { seen } = openWindow();
    if (count) await confirm();
    expect(await screen.findByRole('heading', { level: 1, name: 'Signing out…' }, { timeout: 4_000 })).toBeVisible();
    expect(seen).toEqual({ fields: 0, titles: new Set(['Signing out…']) });
    // With a dialog the lock is asked about again when the button is pressed, however long the dialog was open.
    expect(hub.seatAsked).toEqual(Array.from({ length: count + 1 }, () => ({ minutes: 0, arrival: true })));
  });

  it('shows no form after a dialog that was open for longer than an answer is good for', async () => {
    hub.count = 1;
    hub.seat = watched;
    const { seen } = openWindow();
    await question();
    const now = performance.now();
    vi.spyOn(performance, 'now').mockImplementation(() => now + 60_000);
    await confirm();
    expect(await screen.findByRole('heading', { level: 1, name: 'Signing out…' })).toBeVisible();
    expect(seen.fields).toBe(0);
    vi.mocked(performance.now).mockRestore();
  });

  it.each([0, 1])('shows the form at once on a box without that lock, with %i open programs', async (count) => {
    hub.count = count;
    const { seen } = openWindow();
    if (count) await confirm();
    expect(await formTitle()).toBeVisible();
    expect(seen.titles).not.toContain('Signing out…');
    expect(hub.seatAsked).toHaveLength(count + 1);
  });

  it.each([
    ['fails', 0, () => Promise.reject(new TypeError('Failed to fetch')), 0],
    ['fails', 1, () => Promise.reject(new TypeError('Failed to fetch')), 0],
    ['is refused as too many', 0, () => Response.json({ error: 'rate_limited' }, { status: 429 }), 0],
    ['meets an error of the hub', 1, () => Response.json({ error: 'x' }, { status: 503 }), 0],
    ['hangs', 0, never, 900],
    ['hangs', 1, never, 900],
  ] as const)('signs out all the same, without a form, when the question %s, with %i open programs', async (_, count, seat, least) => {
    hub.count = count;
    hub.seat = seat;
    const { seen } = openWindow();
    if (count) await question();
    await waitFor(() => expect(hub.seatAsked).toHaveLength(1), { timeout: 4_000 });
    const from = performance.now();
    if (count) await confirm();
    await waitFor(() => expect(screen.queryByRole('navigation', { name: 'Main' })).toBeNull(), { timeout: 2_000 });
    expect(await screen.findByRole('heading', { level: 1, name: 'Signing out…' })).toBeVisible();
    expect(seen).toEqual({ fields: 0, titles: new Set(['Signing out…']) });
    expect(performance.now() - from).toBeGreaterThanOrEqual(least);
    expect(hub.seatAsked).toHaveLength(count + 1);
  });

  it('signs out once when Sign out is pressed again while it waits, also when the page goes away meanwhile', async () => {
    hub.count = 1;
    hub.seat = never;
    const { app } = openWindow();
    const logout = vi.spyOn(app.getApi(), 'logout');
    await confirm();
    expect(screen.queryByRole('button', { name: 'Desktop menu' })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'OneMind menu' }));
    fireEvent.click(within(screen.getByRole('group', { name: 'Leave' })).getByRole('button', { name: /^Sign out/ }));
    expect(logout).not.toHaveBeenCalled();
    app.unmount();
    await waitFor(() => expect(logout).toHaveBeenCalledOnce(), { timeout: 2_000 });
    expect(hub.countReads).toBe(1);
    expect(hub.seatAsked).toHaveLength(2);
  });
});

it('asks the person to lock manually after the gateway confirms a lost handoff', async () => {
  const user = userEvent.setup();
  hub.open = () => Response.json({ error: 'permission_denied', reason: 'native_unlock_required' }, { status: 403 });
  const nav = await dock();
  await user.click(await within(nav).findByRole('button', { name: 'Browser' }));
  const warning = await screen.findByRole('alert');
  expect(warning).toHaveTextContent('Unsaved text will be lost.');
  expect(hub.recoveryLocks).toBe(0);
  await user.click(within(warning).getByRole('button', { name: 'Lock the screen' }));
  await waitFor(() => expect(hub.recoveryLocks).toBe(1));
  expect(hub.opened.map(({ program }) => program)).toEqual(['browser']);
});

it('has the Browser in the dock from the start and opens the browser and the terminal of the box itself', async () => {
  const user = userEvent.setup();
  const nav = await dock();
  await user.click(await within(nav).findByRole('button', { name: 'Browser' }));
  await user.click(within(nav).getByRole('button', { name: 'Terminal' }));
  await waitFor(() => expect(hub.opened.map((o) => o.program)).toEqual(['browser', 'terminal']));
  expect(hub.opened[0]!.auth).toBe('Bearer owner-demo');
  expect(within(nav).queryByRole('link', { name: 'Terminal' })).toBeNull();
  expect(screen.queryByRole('alert')).toBeNull();
});

it('adds nothing on any other device, also with kiosk=1 in the address', async () => {
  hub.screen = 404;
  const nav = await dock({ route: '/?kiosk=1' });
  expect(await within(nav).findByRole('link', { name: 'Terminal' })).toHaveAttribute('href', '/terminal');
  expect(within(nav).queryByText('Browser')).toBeNull();
  const place = within(screen.getByRole('group', { name: 'Your box' }));
  await waitFor(() => expect(place.getByRole('button', { name: /^Box health: / })).toBeInTheDocument());
  // What the box's own screen reports (its battery, how it is connected) is not claimed anywhere else.
  expect(place.getByRole('button', { name: 'Network: Unknown' })).toBeInTheDocument();
  expect(place.queryByRole('button', { name: /^Battery/ })).toBeNull();
});

it('adds nothing before the hub has answered', async () => {
  hub.screen = 'waiting';
  const nav = await dock();
  expect(within(nav).getByRole('link', { name: 'Terminal' })).toBeInTheDocument();
  expect(within(nav).queryByText('Browser')).toBeNull();
  const place = within(screen.getByRole('group', { name: 'Your box' }));
  expect(place.getByRole('button', { name: 'Network: Unknown' })).toBeInTheDocument();
  expect(place.queryByRole('button', { name: /^Battery/ })).toBeNull();
});

it('puts the Browser into a dock that was arranged before, and keeps it out once it is removed', async () => {
  store.setItem(DOCK, JSON.stringify({ pinned: ['files', 'home'], recent: [] }));
  const nav = await dock();
  const browser = await within(nav).findByRole('button', { name: 'Browser' });
  expect(labels(nav, 'Pinned screens')).toEqual(['Legacy', 'Apps', 'Files', 'Home', 'Browser']);
  fireEvent.contextMenu(browser);
  fireEvent.click(await screen.findByRole('menuitem', { name: 'Remove from dock' }));
  expect(labels(nav, 'Pinned screens')).toEqual(['Legacy', 'Apps', 'Files', 'Home']);
  expect(saved()).toMatchObject({ pinned: ['files', 'home'], removed: ['box-browser'] });
  expect(within(nav).queryByText('Browser')).toBeNull();
});

it('gives OneMind\'s own Terminal page a tile of its own while it is open, so it can be brought back', async () => {
  const user = userEvent.setup();
  const nav = await dock({ route: '/terminal' });
  const page = await within(nav).findByRole('link', { name: 'Terminal page' });
  expect(page).toHaveAttribute('aria-current', 'page');
  await user.click(await screen.findByRole('button', { name: 'Minimise Terminal' }));
  expect(within(nav).getByRole('link', { name: 'Terminal page' })).toHaveAttribute('href', '/terminal');
  expect(within(nav).getByRole('button', { name: 'Terminal' })).toBeInTheDocument(); // the box's own
  await user.click(within(nav).getByRole('link', { name: 'Terminal page' }));
  await user.click(await screen.findByRole('button', { name: 'Close Terminal' }));
  await waitFor(() => expect(within(nav).queryByText('Terminal page')).toBeNull());
  expect(store.getItem(DOCK) ?? '').not.toContain('terminal-page');
  expect(hub.opened).toEqual([]);
});

it('calls that page simply Terminal on another device', async () => {
  hub.screen = 404;
  const nav = await dock({ route: '/terminal' });
  expect(await within(nav).findByRole('link', { name: 'Terminal' })).toHaveAttribute('data-open', 'true');
  expect(within(nav).queryByText('Terminal page')).toBeNull();
});

it('leaves the terminal to owners even when someone visits its address directly', async () => {
  const nav = await dock({ token: 'adult-demo', route: '/terminal' });
  expect(await within(nav).findByRole('button', { name: 'Browser' })).toBeInTheDocument();
  expect(within(nav).queryByText('Terminal')).toBeNull();
});

it('lists the three programs under "On this computer", and a removed Browser comes back from there', async () => {
  const user = userEvent.setup();
  store.setItem(DOCK, JSON.stringify({ pinned: ['home'], removed: ['box-browser'], recent: [] }));
  const nav = await dock({ route: '/spaces-apps' });
  const group = await screen.findByRole('list', { name: 'On this computer' }, { timeout: 4000 });
  expect(within(group).getAllByRole('button').map((b) => b.querySelector('strong')!.textContent)).toEqual(['Browser', 'Terminal', 'Files on this computer']);
  // The page "Terminal" would be a second entry with the same name. It is in the hub's list, so wait for that.
  await waitFor(() => expect(screen.queryByText('Checking available apps…')).toBeNull());
  expect(within(screen.getByRole('region', { name: 'OneMind apps' })).queryByText('Terminal')).toBeNull();
  await user.click(within(group).getByRole('button', { name: /^Files on this computer/ }));
  await user.click(within(group).getByRole('button', { name: 'Browser' }));
  await waitFor(() => expect(labels(nav, 'Open apps')).toContain('Browser'));
  expect(hub.opened.map((o) => o.program)).toEqual(['files', 'browser']);
  fireEvent.contextMenu(within(nav).getByRole('button', { name: 'Browser' }));
  await user.click(await screen.findByRole('menuitem', { name: 'Keep in dock' }));
  expect(saved()).toMatchObject({ pinned: ['home', 'box-browser'], removed: [] });
});

it('has no such group in the Apps list on another device', async () => {
  hub.screen = 404;
  await dock({ route: '/spaces-apps' });
  const apps = await screen.findByRole('region', { name: 'OneMind apps' }, { timeout: 4000 });
  expect(await within(apps).findByRole('link', { name: 'Terminal' })).toHaveAttribute('href', '/terminal');
  expect(screen.queryByRole('list', { name: 'On this computer' })).toBeNull();
});

it('opens an installed Debian entry with its theme icon from the same Apps group', async () => {
  const user = userEvent.setup();
  const icon_png = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jGrsAAAAASUVORK5CYII=';
  hub.screen = { ...AT_THE_BOX, desktop_apps: [{ id: 'xarchiver', name: 'Archive Manager', icon_png }] };
  await dock({ route: '/spaces-apps' });
  const group = await screen.findByRole('list', { name: 'On this computer' });
  const archive = within(group).getByRole('button', { name: 'Archive Manager' });
  expect(archive.querySelector('img')).toHaveAttribute('src', `data:image/png;base64,${icon_png}`);
  await user.click(archive);
  await waitFor(() => expect(hub.opened.map((item) => item.program)).toEqual(['desktop:xarchiver']));
});

it('says in one sentence that a program did not open, and a second press while it opens asks nothing', async () => {
  let answer: (r: Response) => void = () => undefined;
  hub.open = () => new Promise((resolve) => { answer = resolve; });
  const nav = await dock();
  const browser = await within(nav).findByRole('button', { name: 'Browser' });
  fireEvent.click(browser);
  fireEvent.click(browser);
  expect(browser).toHaveAttribute('aria-busy', 'true');
  await waitFor(() => expect(hub.opened).toHaveLength(1));
  await act(async () => answer(Response.json({ error: 'unavailable', message: 'x', reason: 'did_not_open' }, { status: 503 })));
  expect(await screen.findByRole('alert')).toHaveTextContent(/^The browser did not open\.$/);
  expect(browser).not.toHaveAttribute('aria-busy');
  expect(hub.opened).toHaveLength(1);
});

it('says so within five seconds also when the hub says nothing at all', async () => {
  expect(OPEN_TIMEOUT_MS).toBeLessThan(5000);
  hub.open = (_program, signal) => new Promise((_resolve, reject) => {
    signal?.addEventListener('abort', () => reject(new DOMException('aborted', 'AbortError')));
  });
  const nav = await dock();
  const terminal = await within(nav).findByRole('button', { name: 'Terminal' });
  vi.useFakeTimers();
  fireEvent.click(terminal);
  await act(() => vi.advanceTimersByTimeAsync(OPEN_TIMEOUT_MS - 200));
  expect(screen.queryByRole('alert')).toBeNull();
  await act(() => vi.advanceTimersByTimeAsync(399)); // 4,999 ms after the press
  expect(screen.getByRole('alert')).toHaveTextContent('The terminal did not open.');
});

it('gives the reason a person can act on, always as one sentence', () => {
  const said = (status: number, reason?: string) => failureSentence('files', new ApiError(status, 'unknown', 'x', reason));
  const all = [said(403, 'not_signed_in_here'), said(403, 'owner_only'), said(401, 'screen_locked'), said(409, 'not_offered'), said(429), said(503, 'did_not_open'), failureSentence('files', new Error('x'))];
  expect(all[0]).toBe('Files on this computer did not open because you are not signed in on this screen.');
  for (const sentence of all) expect(sentence).toMatch(/^Files on this computer did not open[^.]*\.$/);
  expect(new Set(all).size).toBe(6);
});

it('asks again while the page is visible, and not while it is hidden', async () => {
  let visible: DocumentVisibilityState = 'visible';
  const state = vi.spyOn(document, 'visibilityState', 'get').mockImplementation(() => visible);
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const nav = await dock();
  await within(nav).findByRole('button', { name: 'Browser' });
  const first = hub.asked;
  hub.screen = { programs: [], battery: null, network: 'offline' };
  await act(() => vi.advanceTimersByTimeAsync(ASK_MS + 100));
  expect(hub.asked).toBe(first + 1);
  expect(within(nav).queryByText('Browser')).toBeNull();
  visible = 'hidden';
  await act(() => vi.advanceTimersByTimeAsync(ASK_MS * 4));
  expect(hub.asked).toBe(first + 1);
  visible = 'visible';
  hub.screen = AT_THE_BOX;
  await act(async () => { document.dispatchEvent(new Event('visibilitychange')); await vi.advanceTimersByTimeAsync(50); });
  expect(within(nav).getByRole('button', { name: 'Browser' })).toBeInTheDocument();
  state.mockRestore();
});

it('drops battery and network when the hub stops answering, and the tiles when it says the page is elsewhere', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const nav = await dock();
  await within(nav).findByRole('button', { name: 'Browser' });
  const place = screen.getByRole('group', { name: 'Your box' });
  expect(within(place).queryByRole('button', { name: 'Network: Unknown' })).toBeNull();
  hub.screen = 503;
  await act(() => vi.advanceTimersByTimeAsync(ASK_MS * 2 + 1000));
  expect(place).toHaveTextContent('82%');
  await act(() => vi.advanceTimersByTimeAsync(ASK_MS * 2)); // 61 seconds: it looks only when it asks
  expect(place).not.toHaveTextContent('82%');
  expect(within(place).queryByRole('button', { name: /^Battery/ })).toBeNull();
  expect(within(place).getByRole('button', { name: 'Network: Unknown' })).toBeInTheDocument();
  expect(within(nav).getByRole('button', { name: 'Browser' })).toBeInTheDocument();
  hub.screen = 404;
  await act(() => vi.advanceTimersByTimeAsync(ASK_MS));
  expect(within(nav).queryByText('Browser')).toBeNull();
});

it('asks only every five minutes on another device', async () => {
  hub.screen = 404;
  vi.useFakeTimers({ shouldAdvanceTime: true });
  await dock();
  const first = hub.asked;
  await act(() => vi.advanceTimersByTimeAsync(ASK_ELSEWHERE_MS - 5000));
  expect(hub.asked).toBe(first);
  await act(() => vi.advanceTimersByTimeAsync(6000));
  expect(hub.asked).toBe(first + 1);
});

it('signs out when a press finds that the sign-in has ended', async () => {
  hub.open = () => Response.json({ error: 'unauthenticated', message: 'x' }, { status: 401 });
  const nav = await dock();
  fireEvent.click(await within(nav).findByRole('button', { name: 'Browser' }));
  await waitFor(() => expect(screen.queryByRole('navigation', { name: 'Main' })).toBeNull());
  expect(screen.queryByText(/did not open/)).toBeNull();
  expect(screen.queryByRole('dialog', { name: 'Sign out of this screen?' })).toBeNull();
  expect(hub.countReads).toBe(0);
});
