// SPDX-License-Identifier: Apache-2.0
// The sign-in page (WO-77): a name and a password. The second step opens on the hub's own word only; everything else a
// person needs now and then is under "Need help?". The page is the real App over a small hub that answers by path.
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import axe from 'axe-core';
import { MemoryRouter, useNavigate } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from '../App';
import * as webauthn from '../lib/webauthn';
import { takeInvite } from '../lib/invite';
import { readLastUse, readRecord, writeLastUse, writeRecord } from '../lib/browserSession';
import { SessionProvider } from '../session';
import { saveIdleLock, type IdleMinutes } from '../shell/lock/state';

interface Sent { method: string; path: string; body: Record<string, unknown> }
type Answer = Response | (() => Response | Promise<Response>) | 'down';
const no = (status: number, error: string, reason?: string, message = 'the hub said no', headers?: Record<string, string>) =>
  Response.json({ error, message, ...(reason ? { reason } : {}) }, { status, headers });

let sent: Sent[];
let hub: { setup: object; signedIn: boolean; down: boolean; screenLocked: boolean; answers: Record<string, Answer[]> };
const of = (path: string) => sent.filter((s) => s.path === path);

/** What a right sign-in, invite or rescue code gets: the browser's cookie and its CSRF value. */
const comeIn = () => {
  hub.signedIn = true;
  document.cookie = 'onemind_csrf=csrf-1; path=/';
  return Response.json({ expires_at: '2030-01-01T00:00:00Z', csrf_token: 'csrf-1', principal: { id: 'u-bea', kind: 'person' }, session: { id: 's', expires_at: '2030-01-01T00:00:00Z' } });
};

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  document.cookie = 'onemind_csrf=; path=/; max-age=0';
  sent = [];
  hub = { setup: { state: 'ready', screen: true }, signedIn: false, down: false, screenLocked: false, answers: {} };
  vi.stubGlobal('fetch', vi.fn(async (input: string, init?: RequestInit) => {
    const path = new URL(String(input), window.location.origin).pathname;
    const method = init?.method ?? 'GET';
    sent.push({ method, path, body: typeof init?.body === 'string' ? JSON.parse(init.body) : {} });
    if (hub.down) throw new TypeError('Failed to fetch');
    const next = hub.answers[path]?.shift();
    if (next === 'down') throw new TypeError('Failed to fetch');
    if (next) return typeof next === 'function' ? next() : next;
    if (path === '/v1/instance/name') return Response.json({ name: 'Home Hub' });
    if (path === '/v1/auth/setup/status') return Response.json(hub.setup);
    if (path === '/v1/auth/logout') { hub.signedIn = false; document.cookie = 'onemind_csrf=; path=/; max-age=0'; return new Response(null, { status: 204 }); }
    if (!hub.signedIn) return no(401, 'unauthenticated');
    if (path === '/v1/me') return Response.json({ principal: { id: 'u-bea', kind: 'person', role: 'adult', username: 'bea', display_name: 'Bea' }, token: null, session: null, passkeys: 0, scopes: ['*'], capabilities: [], step_up: {} });
    if (path === '/v1/onboarding/state') return Response.json({ complete: true });
    return no(404, 'not_found');
  }));
});
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, '', '/');
  document.cookie = 'onemind_csrf=; path=/; max-age=0';
});

const open = () => render(<MemoryRouter><SessionProvider deps={{ mock: false }}><App mock={false} /></SessionProvider></MemoryRouter>);
const press = (name: string | RegExp) => fireEvent.click(screen.getByRole('button', { name }));
const type = (label: string | RegExp, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const title = (name: string) => screen.findByRole('heading', { level: 1, name });
const desktop = () => screen.findByRole('navigation', { name: 'Main' }, { timeout: 8_000 });
async function tryPassword(...answers: Answer[]) {
  hub.answers['/v1/auth/login'] = answers;
  open();
  await title('Sign in to OneMind');
  type('Name', 'bea');
  type('Password', 'a long passphrase');
  press('Sign in');
}
const violations = async () => (await axe.run(document.querySelector('main')!, { runOnly: ['wcag2a', 'wcag2aa', 'wcag21aa'] })).violations.map((v) => v.id);

it('counts a fresh authenticated desktop arrival without a stored last-use time', async () => {
  window.history.replaceState(null, '', '/?kiosk=1&desktop=1');
  hub.signedIn = true; // the first same-origin API read sees the new cookie
  hub.answers['/v1/auth/screen/handoff/idle'] = [Response.json({ fresh: true, lease_ms: 0, covered: false })];
  open();
  await waitFor(() => expect(of('/v1/auth/screen/handoff/idle').at(0)?.body).toEqual({ minutes: 0, arrival: true }));
  await desktop();
  expect(screen.queryByRole('heading', { name: 'Sign in to OneMind' })).toBeNull();
  expect(of('/v1/auth/session/lock')).toHaveLength(0);
});

function openPanel(path: string, probe?: React.ReactNode, limit: IdleMinutes | null = 15, minutesAgo = 16) {
  window.history.replaceState(null, '', path);
  comeIn();
  if (limit !== null) saveIdleLock('u-bea', limit);
  const last = Date.now() - minutesAgo * 60_000;
  writeLastUse(last);
  render(<MemoryRouter initialEntries={[path]}>{probe}<SessionProvider deps={{ mock: false }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return last;
}

const nativeIdlePath = '/v1/auth/screen/handoff/idle';
const activeSeat = () => Response.json({ fresh: false, lease_ms: 7000, covered: false, idle_seconds: 300 });

const waybarSignOut = '/?kiosk=1&open=sign-out&waybar=1';
const screenPath = '/v1/instance/screen';

function openWaybarSignOut(count?: number) {
  hub.answers[screenPath] = [
    Response.json({ programs: ['files'], battery: null, network: null }),
    count === undefined ? no(503, 'unavailable') : Response.json({ open_program_count: count }),
  ];
  return openPanel(waybarSignOut);
}

it.each([1, 0, undefined])('confirms Waybar sign-out on a watched native seat after stale web input (count %s)', async count => {
  hub.answers[nativeIdlePath] = Array.from({ length: 6 }, activeSeat);
  const last = openWaybarSignOut(count);
  const dialog = await screen.findByRole('dialog', { name: 'Sign out of this screen?' });
  expect(dialog).toBeVisible();
  expect(of(nativeIdlePath).length).toBeGreaterThan(0);
  expect(of(nativeIdlePath).every(request => request.body.arrival === true && request.body.minutes === 0)).toBe(true);
  expect(of('/v1/auth/session/lock')).toHaveLength(0);
  expect(of('/v1/auth/logout')).toHaveLength(0);
  expect(readLastUse()).toBe(last);
  fireEvent.keyDown(dialog, { key: 'Escape' });
  await waitFor(() => expect(dialog).not.toBeInTheDocument());
  expect(of('/v1/auth/logout')).toHaveLength(0);
});

it.each([
  ['expired', () => Response.json({ lease_ms: 0, covered: false, idle_seconds: 300 })],
  ['wrong user', () => no(404, 'not_found')],
  ['covered', () => Response.json({ lease_ms: 7000, covered: true })],
  ['switching', () => no(404, 'not_found')],
  ['ended', () => no(401, 'unauthenticated')],
  ['unacknowledged', () => Response.json({ lease_ms: 0, covered: false })],
  ['ordinary web peer', () => no(404, 'not_found')],
  ['looser policy', () => Response.json({ lease_ms: 7000, covered: false, idle_seconds: 3600 })],
] as const)('keeps stale Waybar sign-out closed when native verification is %s', async (_, verify) => {
  hub.answers[nativeIdlePath] = [verify];
  openWaybarSignOut(1);
  await waitFor(() => expect(of('/v1/auth/session/lock')).toHaveLength(1));
  expect(screen.queryByRole('dialog', { name: 'Sign out of this screen?' })).toBeNull();
  expect(of('/v1/auth/logout')).toHaveLength(0);
  expect(of(screenPath)).toHaveLength(0);
});

it.each(['/?kiosk=1&waybar=1', '/?kiosk=1&open=launchpad&waybar=1', '/settings?kiosk=1&open=sign-out&waybar=1'])(
  'does not seek a native lease for another dashboard address (%s)', async address => {
    hub.answers[nativeIdlePath] = [activeSeat];
    openPanel(address);
    await waitFor(() => expect(of('/v1/auth/session/lock')).toHaveLength(1));
    expect(of(nativeIdlePath)).toHaveLength(0);
  },
);

it('ends the Waybar session only after explicit confirmation', async () => {
  hub.answers[nativeIdlePath] = Array.from({ length: 6 }, activeSeat);
  openWaybarSignOut(1);
  const dialog = await screen.findByRole('dialog', { name: 'Sign out of this screen?' });
  expect(of('/v1/auth/logout')).toHaveLength(0);
  fireEvent.click(within(dialog).getByRole('button', { name: 'Sign out' }));
  await waitFor(() => expect(of('/v1/auth/logout')).toHaveLength(1));
  expect(hub.signedIn).toBe(false);
});

it.each(['before confirmation', 'during the final seat check'])(
  'does not sign out the replacement browser session when the cookie changes %s', async when => {
    let finish!: (answer: Response) => void;
    const delayed = new Promise<Response>(resolve => { finish = resolve; });
    hub.answers[nativeIdlePath] = [activeSeat, activeSeat, () => delayed];
    openWaybarSignOut(1);
    const dialog = await screen.findByRole('dialog', { name: 'Sign out of this screen?' });
    const confirm = () => fireEvent.click(within(dialog).getByRole('button', { name: 'Sign out' }));
    if (when === 'during the final seat check') {
      await waitFor(() => expect(of(nativeIdlePath)).toHaveLength(2));
      confirm();
      await waitFor(() => expect(of(nativeIdlePath)).toHaveLength(3));
    }
    document.cookie = 'onemind_csrf=new-synthetic-session; path=/';
    if (when === 'before confirmation') confirm();
    await act(async () => finish(activeSeat()));
    expect(screen.queryByRole('dialog', { name: 'Sign out of this screen?' })).toBeNull();
    expect(of('/v1/auth/logout')).toHaveLength(0);
    expect(hub.signedIn).toBe(true);
  },
);

describe('Waybar sign-out for a person without a saved idle limit', () => {
  const seat = (seconds: number) => () => Response.json({ fresh: false, lease_ms: 7000, covered: false, idle_seconds: seconds });
  const household = seat(600);
  const question = { name: 'Sign out of this screen?' };
  function openQuestion(answers: Answer[], limit: IdleMinutes | null = null) {
    hub.answers[nativeIdlePath] = answers;
    hub.answers[screenPath] = [Response.json({ programs: ['files'], battery: null, network: null }), Response.json({ open_program_count: 1 })];
    return openPanel(waybarSignOut, undefined, limit);
  }

  it('keeps the question usable through renewals of the household lease', async () => {
    const last = openQuestion(Array.from({ length: 12 }, () => household));
    const dialog = await screen.findByRole('dialog', question);
    await waitFor(() => expect(of(nativeIdlePath).length).toBeGreaterThanOrEqual(3), { timeout: 4_000 });
    expect(dialog).toBeVisible();
    expect(of(nativeIdlePath).every(request => request.body.arrival === true && request.body.minutes === 0)).toBe(true);
    expect(readLastUse()).toBe(last);
    expect(of('/v1/auth/session/lock')).toHaveLength(0);
    expect(of('/v1/auth/logout')).toHaveLength(0);
    const confirm = within(dialog).getByRole('button', { name: 'Sign out' });
    fireEvent.click(confirm);
    fireEvent.click(confirm);
    await waitFor(() => expect(of('/v1/auth/logout')).toHaveLength(1));
    await act(async () => { await Promise.resolve(); });
    expect(of('/v1/auth/logout')).toHaveLength(1);
  });

  it.each([
    ['a stricter saved limit', 5, seat(300), household],
    ['an expired lease', null, household, () => Response.json({ lease_ms: 0, covered: false, idle_seconds: 600 })],
    ['another person on the seat', null, household, () => no(404, 'not_found')],
  ] as const)('locks without a logout on arrival and on renewal with %s', async (_, limit, good, refused) => {
    openQuestion([refused], limit);
    await waitFor(() => expect(of('/v1/auth/session/lock')).toHaveLength(1));
    expect(of(screenPath)).toHaveLength(0);
    cleanup();
    localStorage.clear();
    sessionStorage.clear();
    sent = [];

    openQuestion([good, good, refused], limit);
    await screen.findByRole('dialog', question);
    expect(of('/v1/auth/session/lock')).toHaveLength(0);
    await waitFor(() => expect(of('/v1/auth/session/lock')).toHaveLength(1), { timeout: 4_000 });
    expect(of(nativeIdlePath)).toHaveLength(3);
    expect(screen.queryByRole('dialog', question)).toBeNull();
    expect(of('/v1/auth/logout')).toHaveLength(0);
  });

  it.each(['the page goes away', 'the cookie changes'])('does not sign out when %s before confirmation', async change => {
    openQuestion(Array.from({ length: 6 }, () => household));
    const dialog = await screen.findByRole('dialog', question);
    const confirm = within(dialog).getByRole('button', { name: 'Sign out' });
    if (change === 'the page goes away') cleanup();
    else document.cookie = 'onemind_csrf=new-synthetic-session; path=/';
    fireEvent.click(confirm);
    await act(async () => { await Promise.resolve(); });
    expect(of('/v1/auth/logout')).toHaveLength(0);
    expect(hub.signedIn).toBe(true);
  });

  it.each([['/?kiosk=1', 0], [waybarSignOut, 1]])('keeps the 5 minute stale-web rule for %s', async (address, asked) => {
    hub.answers[nativeIdlePath] = [() => no(404, 'not_found')];
    openPanel(address, undefined, null, 6);
    await waitFor(() => expect(of('/v1/auth/session/lock')).toHaveLength(1));
    expect(of(nativeIdlePath)).toHaveLength(asked);
  });
});

it.each([['/desktop-panel', 'Control centre'], ['/desktop-stop', 'Stop']])(
  'opens %s after 16 minutes of web inactivity when the local seat still owns the idle policy', async (path, heading) => {
    hub.answers[nativeIdlePath] = [activeSeat, activeSeat];
    const last = openPanel(path);
    await title(heading);
    expect(of(nativeIdlePath)[0]?.body).toEqual({ minutes: 0, arrival: true });
    expect(of('/v1/auth/session/lock')).toHaveLength(0);
    expect(readLastUse()).toBe(last);
    expect(document.querySelector('.dsk-bar')).toBeNull();
  },
);

it.each([
  ['an expired lease', () => Response.json({ lease_ms: 0, idle_seconds: 300 })],
  ['a looser policy', () => Response.json({ lease_ms: 7000, idle_seconds: 3600 })],
  ['a non-seat cookie', () => no(404, 'not_found')],
] as const)('still locks a stale detached tab with %s', async (_, answer) => {
  hub.answers[nativeIdlePath] = [answer];
  openPanel('/desktop-panel');
  await screen.findByText('Sign in on this screen to open this panel.');
  await waitFor(() => expect(of('/v1/auth/session/lock')).toHaveLength(1));
  expect(screen.queryByRole('heading', { name: 'Control centre' })).toBeNull();
});

it('keeps a detached window out of the dashboard after a child changes the route', async () => {
  function Result() {
    const go = useNavigate();
    return <button onClick={() => go('/settings')}>Choose result</button>;
  }
  const close = vi.spyOn(window, 'close').mockImplementation(() => undefined);
  hub.answers[nativeIdlePath] = [activeSeat, activeSeat];
  openPanel('/desktop-panel', <Result />);
  await title('Control centre');
  press('Choose result');
  await screen.findByText(/This result opens in the OneMind desktop/);
  expect(document.querySelector('.dsk-bar')).toBeNull();
  press('Close');
  expect(close).toHaveBeenCalledOnce();
});

it('offers a safe return after choosing an Ask result from the detached panel', async () => {
  hub.answers[nativeIdlePath] = [activeSeat, activeSeat];
  const close = vi.spyOn(window, 'close').mockImplementation(() => undefined);
  openPanel('/desktop-panel');
  await title('Control centre');
  press('Ask');
  type('Ask Legacy or open anything', 'settings');
  const results = await screen.findByRole('list', { name: 'Ask results' });
  fireEvent.click(within(results).getByRole('button', { name: /Settings/ }));
  expect(await screen.findByText(/This result opens in the OneMind desktop/)).toBeVisible();
  expect(screen.getByRole('button', { name: 'Close' })).toHaveFocus();
  expect(document.querySelector('.dsk-bar')).toBeNull();
  press('Close');
  expect(close).toHaveBeenCalledOnce();
});

it.each(['keyboard', 'touch'])('preserves the browser Lock action on the managed desktop with %s', async kind => {
  window.history.replaceState(null, '', '/?kiosk=1&waybar=1');
  comeIn();
  writeLastUse(Date.now());
  hub.answers['/v1/auth/session/lock'] = [new Response(null, { status: 204 })];
  open();
  const user = userEvent.setup();
  const menu = await screen.findByRole('button', { name: 'Desktop menu' });
  if (kind === 'keyboard') {
    menu.focus();
    await user.keyboard('{Enter}');
  } else await user.pointer({ target: menu, keys: '[TouchA]' });
  expect(menu).toHaveAttribute('aria-expanded', 'true');
  const oneMind = screen.queryByRole('button', { name: 'OneMind menu' });
  if (oneMind) await user.click(oneMind);
  const lock = screen.getByRole('button', { name: 'Lock screen' });
  if (kind === 'keyboard') {
    lock.focus();
    await user.keyboard('{Enter}');
  } else await user.pointer({ target: lock, keys: '[TouchA]' });
  await waitFor(() => expect(of('/v1/auth/session/lock')).toHaveLength(1));
  expect(of('/v1/auth/screen/lock')).toHaveLength(0);
});

describe('after a sign-out', () => {
  const idle = '/v1/auth/screen/handoff/idle';
  /** The box's own sign-in screen opened this session and watches it; `lease_ms` is 0 for a person who chose never to lock. */
  const watched = () => Response.json({ lease_ms: 0, covered: false });
  /** Signs out and keeps every title and every form field that was on the page at any moment since. */
  async function signOut(address: string, answer: Answer) {
    window.history.replaceState(null, '', address);
    hub.signedIn = true;
    document.cookie = 'onemind_csrf=csrf-1; path=/';
    writeLastUse(Date.now());
    hub.answers[idle] = Array.from({ length: 20 }, () => answer);
    open();
    await desktop();
    if (address === box) {
      await waitFor(() => expect(of(idle)).not.toHaveLength(0));
      press('Desktop menu');
    }
    fireEvent.click(screen.getAllByRole('button', { name: /^(Account|OneMind menu)/ })[0]!);
    const leave = await screen.findByRole('button', { name: /^Sign out/ });
    const seen = { fields: 0, titles: new Set<string>() };
    const look = () => {
      seen.fields += document.querySelectorAll('.dash-signin input, .dash-signin form').length;
      const now = document.querySelector('.dash-signin h1')?.textContent;
      if (now) seen.titles.add(now);
    };
    const watch = new MutationObserver(look);
    watch.observe(document.body, { childList: true, subtree: true });
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'performance', 'Date'] });
    fireEvent.click(leave);
    look();
    return { seen, pass: (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms)), stop: () => watch.disconnect() };
  }
  const box = '/?kiosk=1&desktop=1';

  it('shows no form on the box\'s own screen while its lock takes over, and the form when the lock has not come', async () => {
    const { seen, pass, stop } = await signOut(box, watched);
    expect(screen.getByRole('heading', { level: 1, name: 'Signing out…' })).toBeVisible();
    await pass(9_900);
    expect(seen).toEqual({ fields: 0, titles: new Set(['Signing out…']) });
    await pass(200);
    expect(screen.getByRole('heading', { level: 1, name: 'Sign in to OneMind' })).toBeVisible();
    expect(screen.getByLabelText('Password')).toBeVisible();
    stop();
  });

  it.each([
    ['a box whose own screen has no such lock', box, () => no(404, 'not_found')],
    ['a plain kiosk', '/?kiosk=1', watched],
    ['a browser on another computer', '/', watched],
  ] as const)('shows the form at once on %s', async (_, address, answer) => {
    const { seen, stop } = await signOut(address, answer);
    expect(screen.getByRole('heading', { level: 1, name: 'Sign in to OneMind' })).toBeVisible();
    expect(screen.getByLabelText('Password')).toBeVisible();
    expect(seen.titles).not.toContain('Signing out…');
    stop();
  });

  // The hub answers 401 when the session itself is over, and 404 on a box without the lock or away from its screen.
  const over = () => no(401, 'unauthenticated');
  /** Opens the box's own screen with a lock that answers, and keeps what shows of the sign-in page from `from()` on. */
  async function atTheBox() {
    vi.useFakeTimers({ shouldAdvanceTime: true, toFake: ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval', 'performance', 'Date'] });
    window.history.replaceState(null, '', box);
    hub.signedIn = true;
    document.cookie = 'onemind_csrf=csrf-1; path=/';
    writeLastUse(Date.now());
    hub.answers[idle] = [watched(), watched()]; // the first says that the desktop has just arrived
    open();
    await desktop();
    await waitFor(() => expect(of(idle)).toHaveLength(2));
    const seen = { fields: 0, titles: new Set<string>() };
    const watch = new MutationObserver(() => {
      seen.fields += document.querySelectorAll('.dash-signin input, .dash-signin form').length;
      const now = document.querySelector('.dash-signin h1')?.textContent;
      if (now) seen.titles.add(now);
    });
    watch.observe(document.body, { childList: true, subtree: true });
    const pass = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));
    return { seen, pass, stop: () => watch.disconnect(), refused: async (answer: () => Response) => {
      const before = of(idle).length;
      hub.answers[idle] = Array.from({ length: 20 }, () => answer);
      await pass(1_600);
      expect(of(idle).length).toBeGreaterThan(before);
    } };
  }
  const leaveHere = async () => {
    press('Desktop menu');
    fireEvent.click(screen.getAllByRole('button', { name: /^(Account|OneMind menu)/ })[0]!);
    fireEvent.click(await screen.findByRole('button', { name: /^Sign out/ }));
  };
  const leaveInAnotherWindow = () => act(() => {
    window.dispatchEvent(new StorageEvent('storage', { key: 'onemind.sign-in', newValue: JSON.stringify({ state: 'out', at: Date.now(), told: true, left: true }) }));
  });

  it.each([
    ['here', leaveHere],
    ['in another window', leaveInAnotherWindow],
  ] as const)('shows no form when the idle question is refused just before the sign-out %s is known', async (_, leave) => {
    const { seen, pass, stop, refused } = await atTheBox();
    await refused(over);
    await leave();
    expect(await screen.findByRole('heading', { level: 1, name: 'Signing out…' })).toBeVisible();
    await pass(9_000);
    expect(seen).toEqual({ fields: 0, titles: new Set(['Signing out…']) });
    await pass(1_100);
    expect(screen.getByLabelText('Password')).toBeVisible();
    stop();
  });

  it('shows no form until the limit when the session was ended from another device', async () => {
    const { seen, pass, stop, refused } = await atTheBox();
    hub.signedIn = false;
    await refused(over);
    act(() => { window.dispatchEvent(new Event('focus')); });
    await screen.findByRole('heading', { level: 1, name: 'Signing out…' }, { timeout: 8_000 });
    await pass(9_000);
    expect(seen).toEqual({ fields: 0, titles: new Set(['Signing out…']) });
    await pass(1_100);
    expect(screen.getByLabelText('Password')).toBeVisible();
    stop();
  });

  it('shows the form at once when the box has said since that it has no such lock', async () => {
    const { seen, stop, refused } = await atTheBox();
    await refused(() => no(404, 'not_found'));
    await leaveHere();
    expect(await screen.findByLabelText('Password')).toBeVisible();
    expect(seen.titles).not.toContain('Signing out…');
    stop();
  });

  it('does not lengthen the last good answer while the refusals go on', async () => {
    const { seen, pass, stop, refused } = await atTheBox();
    await refused(over);
    await pass(6_000);
    await leaveHere();
    expect(await screen.findByLabelText('Password')).toBeVisible();
    expect(seen.titles).not.toContain('Signing out…');
    stop();
  });

  /** A window without the desktop mark, open beside the one that signs out: it asks nothing and only hears the record. */
  async function otherWindow(lockComing: object) {
    window.history.replaceState(null, '', '/?kiosk=1');
    hub.signedIn = true;
    document.cookie = 'onemind_csrf=csrf-1; path=/';
    writeLastUse(Date.now());
    open();
    await desktop();
    let fields = 0;
    const watch = new MutationObserver(() => { fields += document.querySelectorAll('.dash-signin input, .dash-signin form').length; });
    watch.observe(document.body, { childList: true, subtree: true });
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'Date'] });
    // An hour later on the page's clock, so nothing that a test before this one heard about the lock still counts.
    const now = performance.now.bind(performance);
    vi.spyOn(performance, 'now').mockImplementation(() => now() + 3_600_000);
    act(() => {
      window.dispatchEvent(new StorageEvent('storage', { key: 'onemind.sign-in',
        newValue: JSON.stringify({ state: 'out', at: Date.now(), told: true, left: true, ...lockComing }) }));
    });
    expect(of(idle)).toHaveLength(0);
    return { fields: () => fields, stop: () => watch.disconnect() };
  }

  it('shows no form in another window that only hears that the box\'s lock is coming', async () => {
    const { fields, stop } = await otherWindow({ lockComing: true });
    expect(screen.getByRole('heading', { level: 1, name: 'Signing out…' })).toBeVisible();
    await act(() => vi.advanceTimersByTimeAsync(9_900));
    expect(screen.getByRole('heading', { level: 1, name: 'Signing out…' })).toBeVisible();
    expect(fields()).toBe(0);
    await act(() => vi.advanceTimersByTimeAsync(200));
    expect(screen.getByLabelText('Password')).toBeVisible();
    stop();
  });

  it.each([[{}], [{ lockComing: 'true' }], [{ lockComing: 1 }], [{ lockComing: false }]])('shows the form at once in another window when the record says %j', async (field) => {
    const { stop } = await otherWindow(field);
    expect(screen.getByLabelText('Password')).toBeVisible();
    expect(screen.queryByRole('heading', { level: 1, name: 'Signing out…' })).toBeNull();
    stop();
  });

  it.each([
    ['a box whose lock takes over', watched, true],
    ['a box without that lock', () => no(404, 'not_found'), undefined],
  ] as const)('tells the other windows about the lock on %s only', async (_, answer, said) => {
    const { stop } = await signOut(box, answer);
    await act(() => vi.advanceTimersByTimeAsync(100)); // the hub has heard the sign-out too, and the word is still there
    expect(readRecord()).toMatchObject({ state: 'out', told: true, left: true });
    expect((readRecord() as { lockComing?: true }).lockComing).toBe(said);
    stop();
  });

  it('keeps the work behind the lock, without a form, when the session has only run out of time', async () => {
    const { seen, pass, stop, refused } = await atTheBox();
    hub.answers['/v1/me'] = Array.from({ length: 20 }, () => () => no(401, 'unauthenticated', 'screen_locked'));
    await refused(() => no(401, 'unauthenticated', 'screen_locked'));
    await pass(12_000);
    expect(seen.fields).toBe(0);
    expect(seen.titles).not.toContain('Sign in to OneMind');
    stop();
  });
});

describe('a failed sign-in carry-over on the box', () => {
  const path = '/v1/auth/screen/handoff/fallback-lock';
  const marker = '/?kiosk=1&desktop-fallback=1';
  const message = 'Your sign-in did not carry over. Lock the screen and sign in there once. Unsaved text will be lost.';

  it('shows the warning and lock button above ordinary sign-in even when the old cookie is locked', async () => {
    window.history.replaceState(null, '', marker);
    document.cookie = 'onemind_csrf=csrf-1; path=/';
    hub.answers['/v1/me'] = [no(401, 'unauthenticated', 'screen_locked')];
    hub.answers[path] = [new Response(null, { status: 204 }), new Response(null, { status: 204 })];
    open();
    expect(await screen.findByText(message)).toBeVisible();
    expect(screen.getByText(/Unsaved text will be lost/)).toBeVisible();
    const button = screen.getByRole('button', { name: 'Lock the screen' });
    const form = screen.getByRole('button', { name: 'Sign in' });
    expect(button.compareDocumentPosition(form) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.getByLabelText('Password')).toBeVisible();
    fireEvent.click(button);
    await waitFor(() => expect(of(path).map(({ method }) => method)).toEqual(['GET', 'POST']));
  });

  it('treats a stale address marker without gateway confirmation as ordinary sign-in', async () => {
    window.history.replaceState(null, '', marker);
    hub.answers[path] = [no(404, 'not_found')];
    open();
    await waitFor(() => expect(of(path)).toHaveLength(1));
    expect(await screen.findByRole('button', { name: 'Sign in' })).toBeVisible();
    expect(screen.queryByText(message)).toBeNull();
    expect(screen.queryByRole('button', { name: 'Lock the screen' })).toBeNull();
  });
});

describe('a name and a password', () => {
  it('is all the page asks for, under the box\'s name, in fields a password manager knows', async () => {
    open();
    await title('Sign in to OneMind');
    expect(await screen.findByText('Home Hub')).toBeVisible();
    const fields = [...document.querySelectorAll('input')];
    expect(fields.map((f) => [f.name, f.type, f.autocomplete])).toEqual([['username', 'text', 'username'], ['password', 'password', 'current-password']]);
    expect(screen.getByRole('button', { name: 'Sign in' })).toHaveAttribute('type', 'submit');
    expect(fields[0]!.form).toBe(screen.getByRole<HTMLButtonElement>('button', { name: 'Sign in' }).form);
    expect(screen.getAllByRole('button').map((b) => b.textContent)).toEqual(['Sign in', 'Need help?']); // no passkey here: this browser has none
    expect(await violations()).toEqual([]);
  });

  it('opens the desktop, with no word about a code', async () => {
    await tryPassword(comeIn);
    expect(await desktop()).toBeVisible();
    expect(of('/v1/auth/login')).toHaveLength(1);
    expect(of('/v1/auth/login')[0]!.body).toEqual({ username: 'bea', password: 'a long passphrase', client: 'browser', client_name: 'dashboard' });
  });

  it('a wrong name and a wrong password get the same sentence, whatever the hub says', async () => {
    await tryPassword(no(401, 'unauthenticated', 'bad_credentials', 'no such user'), no(401, 'unauthenticated', undefined, 'wrong password'));
    expect(await screen.findByRole('alert')).toHaveTextContent(/^That name and password do not match\. Try again\.$/);
    press('Sign in');
    await waitFor(() => expect(of('/v1/auth/login')).toHaveLength(2));
    expect(await screen.findByRole('alert')).toHaveTextContent(/^That name and password do not match\. Try again\.$/);
    expect(screen.getByLabelText('Password')).toHaveAccessibleDescription('That name and password do not match. Try again.');
  });

  it('a passkey prompt that was closed is no fault of the hub', async () => {
    vi.spyOn(webauthn, 'webauthnSupported').mockReturnValue(true);
    vi.spyOn(webauthn, 'getPasskey').mockRejectedValue(new DOMException('closed', 'NotAllowedError'));
    hub.answers['/v1/auth/login/options'] = [Response.json({ challenge_id: 'c', expires_at: '2030-01-01T00:00:00Z', publicKey: {} })];
    open();
    fireEvent.click(await screen.findByRole('button', { name: 'Use a passkey' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('No passkey was used. Try again, or use your name and password.');
  });

  it('a passkey the hub refuses on the sign-in page points to the name and password', async () => {
    vi.spyOn(webauthn, 'webauthnSupported').mockReturnValue(true);
    vi.spyOn(webauthn, 'getPasskey').mockResolvedValue({} as Awaited<ReturnType<typeof webauthn.getPasskey>>);
    hub.answers['/v1/auth/login/options'] = [Response.json({ challenge_id: 'c', expires_at: '2030-01-01T00:00:00Z', publicKey: {} })];
    hub.answers['/v1/auth/login'] = [no(401, 'unauthenticated')];
    open();
    fireEvent.click(await screen.findByRole('button', { name: 'Use a passkey' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(/^That passkey does not open this box\. Use your name and password\.$/);
    expect(screen.getByLabelText('Password')).toBeVisible();
  });
});

describe('the second step', () => {
  const steps = ['Enter the code from your phone', 'You are away from home'];
  const onStep = () => steps.filter((name) => screen.queryByRole('heading', { name }));

  it('asks for the code alone, and signs in with the password typed before', async () => {
    await tryPassword(no(401, 'unauthenticated', 'totp_required'), comeIn);
    await title('Enter the code from your phone');
    expect(screen.queryByRole('alert')).toBeNull(); // nothing went wrong
    const field = screen.getByLabelText('Code from your phone');
    expect([...document.querySelectorAll('input')]).toEqual([field]);
    await waitFor(() => expect(field).toHaveFocus());
    expect(field).toHaveAttribute('autocomplete', 'one-time-code');
    expect(await violations()).toEqual([]);
    type('Code from your phone', '012345');
    press('Continue');
    expect(await desktop()).toBeVisible();
    expect(of('/v1/auth/login')[1]!.body).toEqual({ username: 'bea', password: 'a long passphrase', totp: '012345', client: 'browser', client_name: 'dashboard' });
  });

  it('a wrong code says so and stays; the password is not asked again', async () => {
    await tryPassword(no(401, 'unauthenticated', 'totp_required'), no(401, 'unauthenticated', 'totp_invalid'), comeIn);
    await title('Enter the code from your phone');
    type('Code from your phone', '000000');
    press('Continue');
    expect(await screen.findByRole('alert')).toHaveTextContent('That code is not right, or it was used already.');
    expect(onStep()).toEqual([steps[0]]);
    expect(screen.queryByLabelText('Password')).toBeNull();
    expect(screen.getByLabelText('Code from your phone')).toHaveValue('');
    await waitFor(() => expect(screen.getByLabelText('Code from your phone')).toHaveFocus());
    type('Code from your phone', '012345');
    press('Continue');
    expect(await desktop()).toBeVisible();
  });

  it('takes a saved recovery code when the phone is not there', async () => {
    await tryPassword(no(401, 'unauthenticated', 'totp_required'), no(401, 'unauthenticated', 'totp_invalid'), comeIn);
    await title('Enter the code from your phone');
    press('I do not have my phone');
    await title('Enter a recovery code');
    type('Recovery code', 'made-up-code');
    press('Continue');
    expect(await screen.findByRole('alert')).toHaveTextContent('That recovery code is not right, or it was used already.');
    type('Recovery code', 'made-up-spare');
    press('Continue');
    expect(await desktop()).toBeVisible();
    expect(of('/v1/auth/login')[2]!.body).toMatchObject({ totp: 'made-up-spare' });
  });

  it('away from home without an authenticator there is no code to ask for: it says what does work', async () => {
    vi.spyOn(webauthn, 'webauthnSupported').mockReturnValue(true);
    await tryPassword(no(401, 'unauthenticated', 'remote_factor_required', 'Away from home, use an authenticator or passkey.'));
    await title('You are away from home');
    expect(screen.queryByRole('alert')).toBeNull();
    expect(screen.getByText(/^Your password alone opens this box at home only\./)).toBeVisible();
    expect(document.querySelectorAll('input')).toHaveLength(0);
    expect(screen.getByRole('button', { name: 'Use a passkey' })).toBeVisible();
    expect(await violations()).toEqual([]);
    press('Back to sign in');
    expect(await screen.findByLabelText('Password')).toHaveValue('');
  });

  it('a passkey the hub refuses there still says so', async () => {
    vi.spyOn(webauthn, 'webauthnSupported').mockReturnValue(true);
    vi.spyOn(webauthn, 'getPasskey').mockResolvedValue({} as Awaited<ReturnType<typeof webauthn.getPasskey>>);
    hub.answers['/v1/auth/login/options'] = [Response.json({ challenge_id: 'c', expires_at: '2030-01-01T00:00:00Z', publicKey: {} })];
    await tryPassword(no(401, 'unauthenticated', 'remote_factor_required'), no(401, 'unauthenticated'));
    await title('You are away from home');
    press('Use a passkey');
    expect(await screen.findByRole('alert')).toHaveTextContent(/^That passkey does not open this box\.$/);
    expect(screen.getByRole('heading', { level: 1, name: 'You are away from home' })).toBeVisible();
  });

  it('a passkey prompt closed there does not send the person to the password', async () => {
    vi.spyOn(webauthn, 'webauthnSupported').mockReturnValue(true);
    vi.spyOn(webauthn, 'getPasskey').mockRejectedValue(new DOMException('closed', 'NotAllowedError'));
    hub.answers['/v1/auth/login/options'] = [Response.json({ challenge_id: 'c', expires_at: '2030-01-01T00:00:00Z', publicKey: {} })];
    await tryPassword(no(401, 'unauthenticated', 'remote_factor_required'));
    await title('You are away from home');
    press('Use a passkey');
    expect(await screen.findByRole('alert')).toHaveTextContent(/^No passkey was used\. Try again, or sign in at home\.$/);
    expect(screen.getByRole('heading', { level: 1, name: 'You are away from home' })).toBeVisible();
  });

  it('offers no passkey there in a browser that has none', async () => {
    await tryPassword(no(401, 'unauthenticated', 'remote_factor_required'));
    await title('You are away from home');
    expect(screen.queryByRole('button', { name: 'Use a passkey' })).toBeNull();
  });

  it('going back forgets the password and the code', async () => {
    await tryPassword(no(401, 'unauthenticated', 'totp_required'), no(401, 'unauthenticated', 'totp_required'));
    await title('Enter the code from your phone');
    type('Code from your phone', '012345');
    press('Back to sign in');
    expect(await screen.findByLabelText('Password')).toHaveValue('');
    expect(screen.getByLabelText('Name')).toHaveValue('bea');
    press('Sign in');
    expect(await screen.findByRole('alert')).toHaveTextContent('Enter your name and your password.');
    expect(of('/v1/auth/login')).toHaveLength(1);
    type('Password', 'a long passphrase');
    press('Sign in');
    expect(await screen.findByLabelText('Code from your phone')).toHaveValue('');
  });

  it('a password that is not right any more leads back to it', async () => {
    await tryPassword(no(401, 'unauthenticated', 'totp_required'), no(401, 'unauthenticated', 'bad_credentials'));
    await title('Enter the code from your phone');
    type('Code from your phone', '012345');
    press('Continue');
    await title('Sign in to OneMind');
    expect(screen.getByRole('alert')).toHaveTextContent('That name and password do not match. Try again.');
    expect(screen.getByLabelText('Password')).toHaveValue('');
  });

  const others: Array<[string, () => Answer]> = [
    ['a wrong password', () => no(401, 'unauthenticated')],
    ['a wrong password, with its reason', () => no(401, 'unauthenticated', 'bad_credentials')],
    ['a reason this page does not know', () => no(401, 'unauthenticated', 'something_new')],
    ['too many wrong tries', () => no(429, 'rate_limited', 'too_many_failures', 'wait', { 'Retry-After': '300' })],
    ['too many tries from this address', () => no(429, 'rate_limited', 'auth_backoff', 'wait', { 'Retry-After': '30' })],
    ['too many requests', () => no(429, 'rate_limited', 'rate')],
    ['too many sign-ins at once', () => no(429, 'rate_limited', 'too_many_pending')],
    ['a request the hub cannot read', () => no(422, 'invalid_request')],
    ['a refusal', () => no(403, 'permission_denied')],
    ['a fault in the hub', () => no(500, 'internal')],
    ['no answer', () => 'down'],
  ];
  it.each(others)('never opens on %s', async (_, answer) => {
    await tryPassword(answer());
    expect(await screen.findByRole('alert')).toBeVisible();
    expect(onStep()).toEqual([]);
    expect(screen.getByLabelText('Password')).toBeVisible();
  });
});

describe('when the hub makes a person wait, or does not answer', () => {
  it('says how long after too many tries, counts it down, and stops saying it', async () => {
    vi.useFakeTimers();
    const settle = (ms = 0) => act(() => vi.advanceTimersByTimeAsync(ms));
    hub.answers['/v1/auth/login'] = [no(429, 'rate_limited', 'too_many_failures', 'wait', { 'Retry-After': '300' })];
    open();
    await settle();
    type('Name', 'bea');
    type('Password', 'a long passphrase');
    press('Sign in');
    await settle();
    expect(screen.getByRole('alert')).toHaveTextContent('Too many tries. Wait 5 minutes.');
    await settle(241_000);
    expect(screen.getByRole('alert')).toHaveTextContent('Too many tries. Wait 1 minute.');
    await settle(60_000);
    expect(screen.queryByRole('alert')).toBeNull();
    expect(of('/v1/auth/login')).toHaveLength(1);
  });

  it('a busy hub is nobody\'s mistake', async () => {
    await tryPassword(no(429, 'rate_limited', 'rate'));
    expect(await screen.findByRole('alert')).toHaveTextContent('OneMind is busy. Try again in a moment.');
  });

  it('no answer: says so, asks again by itself, never sends the password by itself, and keeps what was typed', async () => {
    vi.useFakeTimers();
    const settle = (ms = 0) => act(() => vi.advanceTimersByTimeAsync(ms));
    open();
    await settle();
    type('Name', 'bea');
    type('Password', 'a long passphrase');
    hub.down = true;
    press('Sign in');
    await settle();
    expect(screen.getByRole('alert')).toHaveTextContent('OneMind does not answer. This page tries again by itself.');
    const asked = of('/v1/instance/name').length;
    await settle(60_000);
    expect(of('/v1/instance/name').length).toBeGreaterThan(asked + 3);
    expect(of('/v1/instance/name').length).toBeLessThan(asked + 12); // not a storm
    expect(of('/v1/auth/login')).toHaveLength(1);
    hub.down = false;
    await settle(10_000);
    expect(screen.queryByRole('alert')).toBeNull();
    expect(screen.getByText(/^OneMind answers again\./)).toHaveAttribute('role', 'status');
    expect(screen.getByLabelText('Password')).toHaveValue('a long passphrase');
    expect(of('/v1/auth/login')).toHaveLength(1);
    const heard = of('/v1/instance/name').length;
    await settle(60_000);
    expect(of('/v1/instance/name')).toHaveLength(heard); // and it stops asking
  });

  it('a hub that was away when the page opened still tells the page what it offers', async () => {
    vi.useFakeTimers();
    const settle = (ms = 0) => act(() => vi.advanceTimersByTimeAsync(ms));
    hub.down = true;
    hub.setup = { state: 'unclaimed', screen: true };
    open();
    await settle();
    expect(screen.getByRole('alert')).toHaveTextContent('OneMind does not answer.');
    hub.down = false;
    await settle(5_000);
    expect(screen.getByRole('heading', { name: 'Set up this box' })).toBeVisible();
  });
});

describe('Need help?', () => {
  const rows = () => within(screen.getByRole('list')).getAllByRole('button').map((b) => {
    expect(b).toHaveAccessibleDescription(/\.$/); // each says in one line when to use it
    return document.getElementById(b.getAttribute('aria-labelledby')!)!.textContent;
  });

  it('holds everything that was on the page, each with one line that says when', async () => {
    open();
    await title('Sign in to OneMind');
    await screen.findByText('Home Hub');
    press('Need help?');
    const help = await title('Need help?');
    await waitFor(() => expect(help).toHaveFocus());
    await screen.findByRole('button', { name: 'I forgot my password' });
    expect(rows()).toEqual(['I forgot my password', 'I am locked out', 'I have a code from the box', 'I have an invite code', 'Trust this box', 'Sign in with an access token']);
    expect(await violations()).toEqual([]);
  });

  it.each([
    ['I forgot my password', 'Reset your password at the box'],
    ['I am locked out', 'Recover your account'],
    ['I have a code from the box', 'Use the code from the box'],
    ['I have an invite code', 'Welcome to OneMind'],
    ['Trust this box', 'Trust this box'],
    ['Sign in with an access token', 'Sign in with an access token'],
  ])('%s opens its page and has a way back', async (row, heading) => {
    open();
    await title('Sign in to OneMind');
    press('Need help?');
    fireEvent.click(await screen.findByRole('button', { name: row }));
    expect(await title(heading)).toBeVisible();
    expect(await violations()).toEqual([]);
    press(/^Back/);
    expect(await title('Sign in to OneMind')).toBeVisible();
  });

  it('a password typed before is gone afterwards', async () => {
    open();
    await title('Sign in to OneMind');
    type('Password', 'a long passphrase');
    press('Need help?');
    press('Back to sign in');
    expect(await screen.findByLabelText('Password')).toHaveValue('');
  });

  it('on a locked page the only other way in is an access token', async () => {
    writeRecord({ state: 'locked', at: Date.now(), told: true, summary: { boxName: 'Home Hub', waiting: 0 } });
    open();
    fireEvent.click(await screen.findByRole('button', { name: 'Unlock' }));
    await title('Unlock Home Hub');
    press('Need help?');
    await title('Need help?');
    expect(rows()).toEqual(['Sign in with an access token']);
  });

  it('offers first setup only while nobody owns the box, and no reset where there is no screen', async () => {
    hub.setup = { state: 'unclaimed', screen: false };
    open();
    await title('Sign in to OneMind');
    press('Need help?');
    expect(await screen.findByRole('button', { name: 'First time on this box' })).toBeVisible();
    expect(rows()).not.toContain('I forgot my password');
    press('First time on this box');
    expect(await title('Set up this box')).toBeVisible();
    expect(screen.getByLabelText('Setup token')).toBeVisible();
  });
});

describe('an invite', () => {
  const invited = async () => {
    window.history.replaceState(null, '', '/#enrol=made-up-invite');
    const view = open();
    return view;
  };

  it('from the link to the desktop: welcome, a name and a password, and the code is seen nowhere', async () => {
    hub.answers['/v1/auth/enrol'] = [comeIn];
    await invited();
    expect(window.location.href).not.toContain('made-up-invite');
    await title('Welcome to OneMind');
    expect([...document.querySelectorAll('input')].map((f) => [f.name, f.autocomplete])).toEqual([['username', 'username'], ['password', 'new-password']]);
    expect(document.documentElement.outerHTML).not.toContain('made-up-invite');
    expect(await violations()).toEqual([]);
    type('Name', 'Bea Example');
    expect(screen.getByText('You will sign in as bea-example.')).toBeVisible();
    type(/^Password/, 'a long passphrase');
    press('Join');
    await title('Set up your sign-in methods');
    expect(of('/v1/auth/enrol')[0]!.body).toEqual({ code: 'made-up-invite', username: 'bea-example', password: 'a long passphrase', client: 'browser' });
    expect(await screen.findByText('You sign in with the name bea.')).toBeVisible();
    expect(screen.getByText(/your password does not sign you in away from home/)).toBeVisible();
    press('Go to your dashboard'); // one press, nothing else to do first
    expect(await desktop()).toBeVisible();
    expect(JSON.stringify([{ ...localStorage }, { ...sessionStorage }])).not.toContain('made-up-invite');
  });

  it('a code typed by hand has its field, and the same page', async () => {
    hub.answers['/v1/auth/enrol'] = [comeIn];
    open();
    await title('Sign in to OneMind');
    press('Need help?');
    press('I have an invite code');
    type('Invite code', ' made-up-invite ');
    type('Name', 'bea');
    type(/^Password/, 'a long passphrase');
    press('Join');
    await title('Set up your sign-in methods');
    expect(of('/v1/auth/enrol')[0]!.body).toMatchObject({ code: 'made-up-invite', username: 'bea' });
  });

  it.each([
    ['a used code', no(401, 'unauthenticated', 'code_used'), 'This invite is not valid any more, or was used already.'],
    ['a name somebody has', no(409, 'conflict', 'username_taken'), 'Somebody here has that name already.'],
    ['a name the hub cannot use', no(422, 'invalid_request'), 'Choose a name of 2 to 32 letters'],
    ['a place outside the home network', no(403, 'permission_denied', 'home_network_required'), 'Open this invite on the home network of the box.'],
  ])('%s is said in plain words, and the page stays', async (_, answer, words) => {
    hub.answers['/v1/auth/enrol'] = [answer];
    await invited();
    await title('Welcome to OneMind');
    type('Name', 'bea');
    type(/^Password/, 'a long passphrase');
    press('Join');
    expect(await screen.findByRole('alert')).toHaveTextContent(words);
    expect(screen.getByRole('heading', { name: 'Welcome to OneMind' })).toBeVisible();
  });

  it('opened where somebody is signed in: it asks, and the invite is not lost', async () => {
    comeIn();
    writeLastUse(Date.now());
    await invited();
    await title('This browser is signed in already');
    expect(screen.getByText(/You are signed in as Bea/)).toBeVisible();
    expect(await violations()).toEqual([]);
    press('Sign out and use the invite');
    await title('Welcome to OneMind');
    expect(of('/v1/auth/logout')).toHaveLength(1);
    expect(screen.queryByLabelText('Invite code')).toBeNull();
  });

  it('and staying signed in goes on to the desktop', async () => {
    comeIn();
    writeLastUse(Date.now());
    await invited();
    await title('This browser is signed in already');
    press('Stay signed in');
    expect(await desktop()).toBeVisible();
    expect(of('/v1/auth/logout')).toHaveLength(0);
  });

  it('the address keeps everything else it had', () => {
    window.history.replaceState(null, '', '/files?x=1#a=b&enrol=made-up-invite');
    expect(takeInvite()).toBe('made-up-invite');
    expect(window.location.pathname + window.location.search + window.location.hash).toBe('/files?x=1#a=b');
    expect(takeInvite()).toBe('');
    expect(window.location.hash).toBe('#a=b');
  });
});

describe('the code from the box\'s rescue screen', () => {
  const useCode = async (answer: Answer) => {
    hub.answers['/v1/auth/recovery/kit/redeem'] = [answer];
    open();
    await title('Sign in to OneMind');
    press('Need help?');
    press('I have a code from the box');
    type('Code from the box', ' made-up-rescue ');
    press('Sign in');
  };

  it('signs the owner in and asks for a new passkey', async () => {
    await useCode(comeIn);
    await title('Set up your sign-in methods');
    expect(screen.getByText(/Add a passkey now/)).toBeVisible();
    expect(of('/v1/auth/recovery/kit/redeem')[0]!.body).toEqual({ code: 'made-up-rescue', client: 'browser' });
    press('Go to your dashboard');
    expect(await desktop()).toBeVisible();
  });

  it('is refused away from home, in the hub\'s own words', async () => {
    await useCode(no(401, 'unauthenticated', 'home_network_required', 'Use this code on the box\'s home network.'));
    expect(await screen.findByRole('alert')).toHaveTextContent(/^Use this code on the box's home network\.$/);
    expect(screen.getByRole('heading', { name: 'Use the code from the box' })).toBeVisible();
  });
});

it('the whole way in works with the keyboard alone', async () => {
  hub.answers['/v1/auth/login'] = [no(401, 'unauthenticated', 'totp_required'), comeIn];
  open();
  await title('Sign in to OneMind');
  const u = userEvent.setup();
  await u.tab();
  expect(screen.getByLabelText('Name')).toHaveFocus();
  await u.keyboard('bea');
  await u.tab();
  await u.keyboard('a long passphrase{Enter}');
  await title('Enter the code from your phone');
  await u.keyboard('012345{Enter}');
  expect(await desktop()).toBeVisible();
});

describe('the page\'s own lock', () => {
  const HOME = window.location.href; // http://localhost: the address of the box's own screen, and of these tests
  const { jsdom } = globalThis as unknown as { jsdom: { reconfigure(to: { url: string }): void } };
  afterEach(() => jsdom.reconfigure({ url: HOME }));

  /** Bea is signed in and locks the page from the menu. */
  async function lockPage() {
    hub.signedIn = true;
    document.cookie = 'onemind_csrf=csrf-1; path=/';
    writeLastUse(Date.now());
    open();
    await desktop();
    fireEvent.click(screen.getAllByRole('button', { name: /^(Account|OneMind menu)/ })[0]!);
    fireEvent.click(await screen.findByRole('button', { name: /^Lock/ }));
    await title('Welcome back, Bea');
  }
  const buttons = () => screen.getAllByRole('button').map((b) => b.textContent);
  const logins = () => of('/v1/auth/login').map((s) => s.body.username);

  it('opens at the box\'s own screen only for the person who locked it; anybody else signs out first', async () => {
    vi.spyOn(webauthn, 'webauthnSupported').mockReturnValue(true);
    await lockPage();
    expect(buttons()).toEqual(['Unlock', 'Sign out']);
    press('Unlock');
    await title('Unlock OneMind');
    expect(buttons()).toEqual(['Sign in', 'Back to lock screen']);
    type('Name', 'sam');
    type('Password', 'another long passphrase');
    press('Sign in');
    expect(await screen.findByRole('alert')).toHaveTextContent('Only the person who locked this screen can unlock it here.');
    expect(logins()).toEqual([]);
    expect(await violations()).toEqual([]);

    hub.answers['/v1/auth/login'] = [comeIn];
    type('Name', ' Bea ');
    type('Password', 'a long passphrase');
    press('Sign in');
    await desktop();
    expect(logins()).toEqual(['Bea']); // the hub takes a name in any case, so this form does too
  });

  it('keeps that rule in every window of the box and after a reload', async () => {
    writeRecord({ state: 'locked', at: Date.now(), told: true, summary: { boxName: 'Home Hub', person: 'Bea', username: 'bea' } });
    open();
    await title('Welcome back, Bea');
    expect(buttons()).toEqual(['Unlock', 'Sign out']);
    press('Unlock');
    await title('Unlock Home Hub');
    type('Name', 'sam');
    type('Password', 'another long passphrase');
    press('Sign in');
    expect(await screen.findByRole('alert')).toHaveTextContent('Only the person who locked this screen');
    expect(logins()).toEqual([]);
  });

  it('on another device lets somebody else in as before, and keeps no name', async () => {
    jsdom.reconfigure({ url: 'https://onemind.local/' });
    await lockPage();
    expect(readRecord()).toMatchObject({ state: 'locked', summary: { person: 'Bea' } });
    expect(JSON.stringify(readRecord())).not.toContain('username');
    expect(buttons()).toEqual(['Unlock', 'Switch person', 'Sign out']);
    press('Switch person');
    await title('Switch person');
    hub.answers['/v1/auth/login'] = [comeIn];
    type('Name', 'sam');
    type('Password', 'another long passphrase');
    press('Sign in');
    await desktop();
    expect(logins()).toEqual(['sam']);
  });
});
