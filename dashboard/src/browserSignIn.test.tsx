// SPDX-License-Identifier: Apache-2.0
// WO-79: a person's sign-in is the browser's. A small hub in memory keeps the rules of core/onemind_core/identity: the
// cookie names the session, every change must repeat its CSRF value, a locked session answers 401 session_locked, the
// box's locked screen 401 screen_locked. The page is the real SessionProvider with the real HttpApi.
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { readFileSync } from 'node:fs';
import { useEffect } from 'react';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, onTestFinished, vi } from 'vitest';
import { ApiError } from './api/types';
import { App } from './App';
import { forgetOthers, keep, keptText } from './apps/notes/kept';
import { preferenceStores } from './data/prefs';
import { FilesApi } from './files/api';
import { askBoxCode } from './lib/boxcode';
import { csrfToken, heardScreenLocked, readAppSession, readRecord, withBrowserSession, writeAppSession, writeLastUse, writeRecord } from './lib/browserSession';
import { useGateway } from './lib/gateway';
import { usePoll } from './lib/hooks';
import { SignIn } from './pages/SignIn';
import { SessionProvider, useSession, useSignedIn, type Session } from './session';
import { LockScreen } from './shell/lock/LockScreen';
import { readIdleLock, saveIdleLock, useIdleLock } from './shell/lock/state';

const MIN = 60_000;
interface Sent { method: string; path: string; csrf: string | null; auth: string | null; body: unknown }

function memoryHub() {
  const hub = {
    down: false, silent: '', role: 'owner', screenLocked: false, claimed: true, sent: [] as Sent[], refusedCsrf: 0, apps: 0, n: 0,
    session: null as null | { csrf: string; person: string; locked: boolean; seen: number; idle?: boolean },
    desktop: false, // answer the real page's own reads: first-run setup is done, and this small hub has none of the rest
    onScreen: false, // the browser is the box's own: 10 minutes without a request lock the sign-in (ScreenLock.refuse_if_locked)
    hold: null as null | { path: string; until: Promise<void>; snapshot?: boolean },
    signIn(person = 'u-owner') {
      hub.session = { csrf: `csrf-${++hub.n}`, person, locked: false, seen: Date.now() };
      document.cookie = `onemind_csrf=${hub.session.csrf}; path=/`;
    },
    end() {
      hub.session = null;
      document.cookie = 'onemind_csrf=; path=/; max-age=0';
    },
    of: (path: string) => hub.sent.filter((s) => s.path === path),
  };
  const no = (status: number, error: string, reason?: string) => Response.json({ error, message: 'no', ...(reason ? { reason } : {}) }, { status });
  const answer = (method: string, path: string, headers: Headers): Response => {
    if (path === '/v1/instance/name') return Response.json({ name: 'Home Hub' });
    if (path === '/v1/auth/setup/status') return Response.json({ state: hub.claimed ? 'ready' : 'unclaimed', screen: true });
    if (path === '/v1/auth/setup/options') return Response.json({ challenge_id: 'c', expires_at: '2030-01-01T00:00:00Z' });
    if (path === '/v1/auth/recovery/requests/rec_1') return Response.json({ id: 'rec_1', path: 'contact', state: 'waiting', not_before: '2020-01-01T00:00:00Z' });
    if (/^\/v1\/auth\/(login|setup|enrol|recovery\/requests\/rec_1\/complete)$/.test(path)) {
      hub.signIn();
      return Response.json({ expires_at: '2030-01-01T00:00:00Z', csrf_token: hub.session!.csrf, principal: { id: 'u-owner', kind: 'person' }, session: { id: 's', expires_at: '2030-01-01T00:00:00Z' } });
    }
    const auth = headers.get('Authorization');
    if (auth) return auth === 'Bearer owner-token' ? Response.json(path === '/v1/me' ? me('u-token') : {}) : no(401, 'unauthenticated');
    const s = hub.session;
    if (!s) return no(401, 'unauthenticated');
    const always = path === '/v1/auth/logout' || path === '/v1/auth/session/lock';
    if (hub.onScreen && !always && Date.now() - s.seen >= 10 * MIN) s.idle = true;
    if ((hub.screenLocked || s.idle) && !always) return no(401, 'unauthenticated', 'screen_locked');
    s.seen = Date.now();
    if (s.locked && !always) return no(401, 'unauthenticated', 'session_locked');
    if (method !== 'GET' && method !== 'HEAD' && headers.get('OneMind-CSRF') !== s.csrf) {
      hub.refusedCsrf++;
      return no(403, 'permission_denied', 'csrf');
    }
    if (path === '/v1/auth/session/lock') s.locked = true;
    if (path === '/v1/auth/logout') hub.end();
    if (path === '/v1/auth/app-session') hub.apps++;
    if (always || path === '/v1/auth/app-session') return new Response(null, { status: 204 });
    if (hub.desktop && path !== '/v1/me') return path === '/v1/onboarding/state' ? Response.json({ complete: true }) : no(404, 'not_found');
    return path === '/v1/me' ? Response.json(me(s.person)) : Response.json({ ok: true });
  };
  const me = (id: string) => ({ principal: { id, kind: 'person', role: hub.role, display_name: 'Sam Rivera' }, token: null, session: null, passkeys: 0, scopes: ['*'], capabilities: ['can_approve'], step_up: {} });
  vi.stubGlobal('fetch', vi.fn(async (input: string, init?: RequestInit) => {
    const path = new URL(String(input), window.location.origin).pathname;
    const headers = new Headers(init?.headers);
    const method = init?.method ?? 'GET';
    hub.sent.push({ method, path, csrf: headers.get('OneMind-CSRF'), auth: headers.get('Authorization'), body: typeof init?.body === 'string' ? JSON.parse(init.body) : init?.body });
    if (hub.down) throw new TypeError('Failed to fetch');
    if (hub.silent === path) return new Promise<Response>(() => {}); // no answer, for ever
    if (hub.hold?.path === path) {
      const held = hub.hold;
      const response = held.snapshot ? answer(method, path, headers) : undefined;
      await held.until;
      if (response) return response;
    }
    return answer(method, path, headers);
  }));
  return hub;
}

let ctx: ReturnType<typeof useSession>;
let current: Session | null;
let desktops = 0; // how often anything private was drawn, even for a moment
function Desktop() {
  desktops++;
  const { token, person, principal, lock, signOut } = useSignedIn();
  useIdleLock(readIdleLock(person, principal?.role === 'owner'), () => lock({ boxName: 'Home Hub', waiting: 2, person: 'Sam Rivera' }), !token);
  return <>
    <p>Private window title</p>
    <button onClick={() => lock({ boxName: 'Home Hub', waiting: 2, person: 'Sam Rivera' })}>Lock now</button>
    <button onClick={signOut}>Sign out here</button>
  </>;
}
function View() {
  ctx = useSession();
  current = ctx.session;
  return <>
    {ctx.waiting && <p>waiting: {ctx.waiting}</p>}
    {ctx.locked ? <LockScreen summary={ctx.locked} mock={false} onSignOut={ctx.leaveLock} /> : ctx.session ? <Desktop key={ctx.session.key} /> : !ctx.waiting && <p>sign-in page</p>}
  </>;
}
const page = () => render(<SessionProvider deps={deps}><View /></SessionProvider>);
const deps = { mock: false };
const work = () => screen.queryByText('Private window title');
const settle = (ms = 0) => act(() => vi.advanceTimersByTimeAsync(ms));
/** What another tab of this browser hears when this one writes: jsdom has one window, so the event is sent by hand. */
const otherTabWrote = () => act(async () => {
  window.dispatchEvent(new StorageEvent('storage', { key: 'onemind.sign-in', newValue: localStorage.getItem('onemind.sign-in') }));
  await vi.advanceTimersByTimeAsync(0);
});

let hub: ReturnType<typeof memoryHub>;
beforeEach(() => {
  vi.useFakeTimers();
  localStorage.clear();
  sessionStorage.clear();
  document.cookie = 'onemind_csrf=; path=/; max-age=0';
  hub = memoryHub();
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  localStorage.clear();
  sessionStorage.clear();
  document.cookie = 'onemind_csrf=; path=/; max-age=0';
});

async function signedIn() {
  const view = page();
  await settle();
  await act(async () => { await ctx.signedIn(await ctx.anon.loginPassword({ username: 'owner', password: 'a long passphrase' })); });
  expect(work()).toBeVisible();
  return view;
}

describe('signing in', () => {
  const ways: Array<[string, () => Promise<object>]> = [
    ['a password', () => ctx.anon.loginPassword({ username: 'owner', password: 'p' })],
    ['a passkey', () => ctx.anon.loginPasskey({ id: 'key' })],
    ['first setup at the box', () => ctx.anon.setupAtBox!({ challenge_id: 'c', box_code: '012345', username: 'o', display_name: 'O', password: 'p' })],
    ['first setup with the install token', () => ctx.anon.setup('install-token', { username: 'o', display_name: 'O', password: 'p' })],
    ['an invite', () => ctx.anon.enrol({ code: 'c', password: 'p' })],
  ];
  it.each(ways)('with %s is a browser sign-in: nothing a script can use as a credential is kept', async (_, way) => {
    page();
    await settle();
    expect(screen.getByText('sign-in page')).toBeVisible();
    expect(hub.sent).toEqual([]); // no sign-in cookie, so there is nothing to ask the hub
    await act(async () => { await ctx.signedIn(await way()); });
    expect(work()).toBeVisible();
    expect(hub.sent.find((s) => s.method === 'POST')!.body).toMatchObject({ client: 'browser' });
    expect(current!.token).toBe('');
    expect(sessionStorage.length).toBe(0);
    expect(JSON.stringify({ ...localStorage })).not.toMatch(/csrf-|token/);
    expect(hub.sent.filter((s) => s.path === '/v1/me').every((s) => s.auth === null)).toBe(true);
  });

  it('holds after a reload and in a second tab, long after an hour, without a password', async () => {
    const view = await signedIn();
    for (let i = 0; i < 12; i++) { // two hours of work, a touch every ten minutes
      await settle(10 * MIN);
      fireEvent.keyDown(window, { key: 'a' });
    }
    expect(work()).toBeVisible();
    page();
    await settle();
    expect(screen.getAllByText('Private window title')).toHaveLength(2);
    view.unmount();
    expect(hub.of('/v1/auth/login')).toHaveLength(1);
    expect(current).toMatchObject({ person: 'u-owner', canDecide: 'yes', principal: { role: 'owner' }, setupPending: false });
  });

  it('says so when the browser keeps no cookie, instead of blaming the password', async () => {
    page();
    await settle();
    await act(async () => { await expect(ctx.signedIn({})).rejects.toThrow(/did not keep the sign-in/); });
    expect(work()).toBeNull();
  });

  it('waits for a hub that does not answer, and opens by itself', async () => {
    hub.signIn();
    writeLastUse(Date.now());
    hub.down = true;
    page();
    await settle();
    expect(screen.getByText('waiting: unreachable')).toBeVisible();
    hub.down = false;
    await settle(2_000);
    expect(work()).toBeVisible();
  });

  it('an access token stays this tab\'s own, and the browser\'s lock leaves it alone', async () => {
    page();
    await settle();
    await act(() => ctx.signIn('owner-token'));
    expect(sessionStorage.getItem('onemind.token')).toBe('owner-token');
    localStorage.setItem('onemind.sign-in', JSON.stringify({ state: 'locked', at: 1, told: true, summary: { boxName: 'Home Hub', waiting: 0 } }));
    await otherTabWrote();
    expect(work()).toBeVisible();
    fireEvent.click(screen.getByText('Lock now'));
    expect(sessionStorage.getItem('onemind.token')).toBeNull();
    expect(JSON.parse(sessionStorage.getItem('onemind.locked')!)).toMatchObject({ boxName: 'Home Hub' });
    expect(hub.of('/v1/auth/session/lock')).toEqual([]);
    expect(hub.of('/v1/auth/logout')[0]!.auth).toBe('Bearer owner-token');
  });
});

describe('through the real sign-in page', () => {
  const real = () => render(<MemoryRouter><SessionProvider deps={deps}><View /><Door /></SessionProvider></MemoryRouter>);
  function Door() {
    const { session, locked, waiting } = useSession();
    return session || locked || waiting ? null : <SignIn mock={false} />;
  }
  const type = (label: string | RegExp, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
  /** Signed in, nothing kept that a script could use, and still signed in after a reload with no second sign-in. */
  async function holds(view: ReturnType<typeof real>, path: string) {
    expect(await screen.findByText('Private window title')).toBeVisible();
    const post = hub.of(path);
    expect(post).toHaveLength(1);
    expect(post[0]!.body).toMatchObject({ client: 'browser' });
    expect(current!.token).toBe('');
    expect(sessionStorage.length).toBe(0);
    expect(JSON.stringify({ ...localStorage })).not.toMatch(/csrf-|token|omr_/);
    view.unmount();
    real();
    expect(await screen.findByText('Private window title')).toBeVisible();
    expect(hub.of(path)).toHaveLength(1);
  }
  beforeEach(() => { vi.useRealTimers(); });

  it('first setup at the box signs the owner in, and it holds after a reload', async () => {
    hub.claimed = false;
    const view = real();
    fireEvent.click(await screen.findByRole('button', { name: 'Show a code on the box' }));
    await screen.findByLabelText(/Code on the box/);
    type(/Code on the box/, '012345');
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }));
    type('Your name', 'Sam Rivera');
    type(/^Password/, 'a long passphrase');
    fireEvent.click(screen.getByRole('button', { name: 'Create the owner' }));
    await holds(view, '/v1/auth/setup');
  });

  it('a finished recovery signs the locked-out person in, and it holds after a reload', async () => {
    localStorage.setItem('onemind.recovery', JSON.stringify({ id: 'rec_1', token: 'omr_secret', path: 'contact' }));
    const view = real();
    await screen.findByLabelText('Your current password');
    type('Your current password', 'old password here');
    type(/A new password/, 'a brand new passphrase');
    type('The new password again', 'a brand new passphrase');
    fireEvent.click(screen.getByRole('button', { name: 'Set the new password and sign in' }));
    await holds(view, '/v1/auth/recovery/requests/rec_1/complete');
    expect(hub.of('/v1/auth/recovery/requests/rec_1/complete')[0]!.auth).toBe('Bearer omr_secret');
  });
});

describe('every change carries the header', () => {
  it('from the shared client, the SDK, uploads and preferences; a read and a token request do not', async () => {
    let sdk: ReturnType<typeof useGateway>;
    let asOther: ReturnType<typeof useGateway>;
    function Senders() {
      sdk = useGateway(useSignedIn().token);
      asOther = useGateway('owner-token');
      return null;
    }
    await signedIn();
    render(<SessionProvider deps={deps}><Inside><Senders /></Inside></SessionProvider>);
    await settle();
    hub.sent.length = 0;
    await sdk!.call({ method: 'PUT', path: '/v1/instance/kiosk', body: { enabled: true } });
    await sdk!.call({ method: 'DELETE', path: '/v1/domains/x' });
    await current!.api.openAppSession!();
    const files = new FilesApi('');
    await files.cancelUpload('upl_1');
    await files.upload(new File(['x'], 'x.txt'), 'home', '/', () => undefined).catch(() => undefined);
    await preferenceStores('u-owner', { features: ['me.preferences'], token: '' }).store.saveWallpaperImage(null);
    const changes = hub.sent.filter((s) => s.method !== 'GET');
    expect(changes.length).toBeGreaterThanOrEqual(6);
    expect(changes.every((s) => s.csrf === csrfToken() && s.auth === null)).toBe(true);
    expect(hub.refusedCsrf).toBe(0);
    await sdk!.call({ method: 'GET', path: '/v1/instance' });
    await asOther!.call({ method: 'PUT', path: '/v1/instance/kiosk', body: { enabled: true } });
    expect(hub.sent.slice(-2)).toMatchObject([{ method: 'GET', csrf: null }, { auth: 'Bearer owner-token', csrf: null }]);
    // And the hub refuses the same change without it.
    const bare = await fetch('/v1/instance/kiosk', { method: 'PUT' });
    expect(bare.status).toBe(403);
  });
});

it('the CSRF value goes to this hub only', async () => {
  hub.signIn();
  const sent = vi.fn<(input: string, init?: RequestInit) => Promise<Response>>(async () => new Response(null, { status: 204 }));
  const send = withBrowserSession(sent);
  const csrf = (n: number) => new Headers(sent.mock.calls[n]![1]?.headers).get('OneMind-CSRF');
  await send('/v1/instance/kiosk', { method: 'PUT' });
  await send(`${window.location.origin}/v1/instance/kiosk`, { method: 'PUT' });
  expect([csrf(0), csrf(1)]).toEqual(['csrf-1', 'csrf-1']);
  for (const elsewhere of ['https://elsewhere.example/v1/x', '//elsewhere.example/v1/x', `http://${window.location.hostname}:8443/v1/x`]) {
    sent.mockClear();
    await send(elsewhere, { method: 'POST', headers: { Accept: 'application/json' } });
    expect(csrf(0)).toBeNull();
    expect(JSON.stringify(sent.mock.calls)).not.toContain('csrf-1');
  }
});
function Inside({ children }: { children: React.ReactNode }) { return useSession().session ? children : null; }

describe('the box\'s screen lock', () => {
  it('is not a sign-out: the work stays open behind it and comes back by itself', async () => {
    let mounts = 0;
    function Poller() {
      useEffect(() => { mounts++; }, []);
      const { api } = useSignedIn();
      usePoll(() => api.me(), 5_000);
      // Some screens pass a refusal on without its reason: still not a sign-out.
      usePoll(() => api.me().catch((e: ApiError) => { throw new ApiError(e.status, e.code, e.message); }), 5_000);
      return null;
    }
    await signedIn();
    render(<SessionProvider deps={deps}><Inside><Poller /></Inside><Waits /></SessionProvider>);
    await settle();
    hub.screenLocked = true;
    await settle(10_000);
    expect(screen.getByText('over the work: screen_locked')).toBeVisible();
    expect(mounts).toBe(1);
    hub.screenLocked = false;
    await settle(3_000);
    expect(screen.queryByText('over the work: screen_locked')).toBeNull();
    expect(mounts).toBe(1);
    expect(hub.session).not.toBeNull();
    expect(hub.of('/v1/auth/logout')).toEqual([]);
  });

  it('replaces the screen session when the unlock belongs to a different person', async () => {
    await signedIn();
    const before = current?.key;
    act(heardScreenLocked);
    expect(ctx.waiting).toBe('screen_locked');
    let release!: () => void;
    hub.hold = { path: '/v1/me', until: new Promise<void>(resolve => { release = resolve; }), snapshot: true };
    await settle(3_000); // The previous person's successful answer is delayed in transit.
    hub.signIn('u-second');
    hub.hold = null;
    await act(async () => release());
    expect(ctx.waiting).toBe('screen_locked');
    await settle(3_000);
    expect(current?.person).toBe('u-second');
    expect(current?.key).not.toBe(before);
    expect(ctx.waiting).toBeNull();
  });

  it('a delayed screen read does not reopen a session after sign-out', async () => {
    await signedIn();
    let release!: () => void;
    hub.hold = { path: '/v1/me', until: new Promise<void>(resolve => { release = resolve; }) };
    act(heardScreenLocked);
    await settle(3_000);
    act(() => ctx.leave());
    await settle();
    await act(async () => release());
    expect(current).toBeNull();
    expect(work()).not.toBeInTheDocument();
  });

  it('on opening the page, waits for the unlock; that unlock counts as a use', async () => {
    hub.signIn();
    hub.screenLocked = true;
    writeLastUse(Date.now() - 60 * MIN);
    page();
    await settle(30_000);
    expect(screen.getByText('waiting: screen_locked')).toBeVisible();
    hub.screenLocked = false;
    await settle(3_000);
    expect(work()).toBeVisible();
  });

  it('any other refusal still ends at the sign-in page', async () => {
    await signedIn();
    render(<SessionProvider deps={deps}><Inside><Reader /></Inside></SessionProvider>);
    await settle();
    hub.session = null; // revoked from another device
    await settle(10_000);
    expect(readRecord()).toMatchObject({ state: 'out' });
  });
});

describe('the real page while the hub says the screen is locked', () => {
  const app = () => render(<MemoryRouter><SessionProvider deps={deps}><App mock={false} /></SessionProvider></MemoryRouter>);
  const again = () => screen.queryByRole('button', { name: 'Sign in again' });

  it('opened after the lock time with no lock on the screen: signing in again is offered, and ends the old sign-in', async () => {
    hub.onScreen = true;
    hub.signIn();
    writeLastUse(Date.now());
    await settle(11 * MIN); // the tab was closed: within the page's own 15 minutes, past the screen's 10
    app();
    await settle();
    expect(screen.getByRole('heading', { name: 'This page is locked' })).toBeVisible();
    await settle(60 * MIN); // nobody is asked for an unlock anywhere, so none comes
    expect(hub.session).not.toBeNull();
    fireEvent.click(again()!);
    await settle();
    expect(screen.getByLabelText('Name')).toBeVisible();
    expect(again()).toBeNull();
    expect(hub.of('/v1/auth/logout')).toMatchObject([{ method: 'POST', csrf: 'csrf-1' }]);
    expect(hub.session).toBeNull();
    expect(readRecord()).toMatchObject({ state: 'out', told: true });
    await settle(MIN);
    expect(screen.getByLabelText('Name')).toBeVisible();
  });

  it('hides the open work, brings it back after an unlock, and closes it on signing in again', async () => {
    // The page's own rule for what is drawn beside the work: dialogs next to #root, and messages.
    const rule = /body\[data-waiting\] > :not\(#root\)[^}]*}/.exec(readFileSync('src/app.css', 'utf8'))![0];
    const style = document.head.appendChild(document.createElement('style'));
    style.textContent = rule;
    onTestFinished(() => style.remove());
    hub.desktop = true;
    hub.signIn();
    writeLastUse(Date.now());
    render(<MemoryRouter><SessionProvider deps={deps}><App mock={false} /></SessionProvider></MemoryRouter>, { container: document.body.appendChild(Object.assign(document.createElement('div'), { id: 'root' })) });
    await settle(2_000);
    const work = document.querySelector<HTMLElement>('.dash-root')!;
    expect(work).toBeVisible();
    act(() => { askBoxCode('approve app.remove').catch(() => undefined); });
    const dialog = screen.getByText(/To confirm this change/);
    const messages = document.querySelector('.om-toasts')!;
    expect(dialog).toBeVisible();
    expect(messages).toBeVisible();
    expect(again()).toBeNull();
    hub.screenLocked = true;
    await settle(60_000);
    expect(screen.getByRole('heading', { name: 'This page is locked' })).toBeVisible();
    expect(again()).toBeVisible();
    expect(document.contains(work)).toBe(true);
    for (const hidden of [work, dialog, messages]) expect(hidden).not.toBeVisible();
    hub.screenLocked = false;
    await settle(3_000);
    expect(again()).toBeNull();
    for (const back of [work, dialog, messages]) expect(back).toBeVisible();
    hub.screenLocked = true;
    await settle(60_000);
    expect(work).not.toBeVisible();
    fireEvent.click(again()!);
    await settle();
    expect(document.contains(work)).toBe(false);
    expect(document.contains(dialog)).toBe(false);
    expect(screen.getByLabelText('Name')).toBeVisible();
    expect(hub.session).toBeNull();
  });

  /** Time in small steps: an effect of the page runs at the end of each one, and its own wait begins only then. */
  const steps = async (ms: number) => { for (let done = 0; done < ms; done += 100) await settle(100); };
  /** The address the box's own window opens with; the window keeps its mark when the page changes the address. */
  const boxWindow = (address = '/?kiosk=1&desktop=1') => {
    window.history.replaceState(null, '', address);
    onTestFinished(() => window.history.replaceState(null, '', '/'));
  };
  it('tells the box\'s lock that it can be seen: when the desktop is there, and within about a second of each unlock', async () => {
    const told = () => hub.of('/v1/auth/screen/handoff/shown');
    boxWindow();
    hub.desktop = true;
    hub.signIn();
    writeLastUse(Date.now());
    let answer!: () => void;
    hub.hold = { path: '/v1/onboarding/state', until: new Promise<void>((resolve) => { answer = resolve; }) };
    app();
    await settle(2_000);
    expect(screen.getByText('Checking first-run setup\u2026')).toBeVisible(); // signed in, and nothing to work with yet
    expect(told()).toEqual([]);
    hub.hold = null;
    await act(async () => answer());
    await settle(1_000);
    expect(document.querySelector('.dash-root')).toBeVisible();
    expect(told()).toMatchObject([{ method: 'POST', csrf: hub.session!.csrf }]);
    window.history.replaceState(null, '', '/'); // the address is clean by now; the window's own mark is what counts
    hub.screenLocked = true;
    await steps(60_000);
    expect(again()).toBeVisible();
    expect(told()).toHaveLength(1); // a page that waits says nothing
    hub.screenLocked = false;
    await steps(1_400);
    expect(again()).toBeNull();
    expect(told()).toHaveLength(2);
    await settle(60_000);
    expect(told()).toHaveLength(2);
  });

  it('on the desktop of the box it does not draw that it is locked while the lock covers it, and does when no lock came', async () => {
    window.history.replaceState(null, '', '/?kiosk=1&desktop=1');
    onTestFinished(() => window.history.replaceState(null, '', '/'));
    hub.desktop = true;
    hub.signIn();
    writeLastUse(Date.now());
    app();
    await steps(1_000);
    const frames = vi.spyOn(window, 'requestAnimationFrame').mockImplementation(() => 0); // covered: no frame is ever shown
    act(heardScreenLocked);
    hub.screenLocked = true;
    await steps(30_000);
    expect(document.body.dataset.waiting).toBe('screen_locked');
    expect(document.querySelector('.dash-root')).not.toBeVisible();
    expect(again()).toBeNull();
    hub.screenLocked = false;
    await steps(1_200);
    expect(document.querySelector('.dash-root')).toBeVisible();
    frames.mockRestore();
    act(heardScreenLocked);
    hub.screenLocked = true;
    await steps(5_500);
    expect(again()).toBeNull();
    await steps(1_000);
    expect(again()).toBeVisible(); // nothing covers it: the person gets a way on
  });

  it('asks again when the hub does not answer, and a page that nobody is signed in to says nothing', async () => {
    const told = () => hub.of('/v1/auth/screen/handoff/shown');
    boxWindow();
    const view = app();
    await settle(5_000);
    expect(told()).toEqual([]);
    view.unmount();
    hub.desktop = true;
    hub.signIn();
    writeLastUse(Date.now());
    const answers = vi.mocked(fetch).getMockImplementation()!;
    let left = 2;
    vi.mocked(fetch).mockImplementation(async (input, init) => {
      if (String(input).endsWith('/handoff/shown') && left-- > 0) { await answers(input, init); throw new TypeError('Failed to fetch'); }
      return answers(input, init);
    });
    app();
    await steps(3_000);
    expect(told()).toHaveLength(3);
  });

  it('says so too when it asks for the code from the phone', async () => {
    boxWindow('/?screen-factor=1&kiosk=1');
    app();
    await steps(1_000);
    expect(hub.of('/v1/auth/screen/handoff/shown')).toHaveLength(1);
  });

  it.each([
    ['an ordinary page on the box\'s own address', 'http://localhost:3000/', false],
    ['a page on another address, also with the mark of the box\'s own window,', 'https://onemind.local/', true],
  ])('%s says nothing, also after it heard that the screen is locked', async (_, url, marked) => {
    const { jsdom } = globalThis as unknown as { jsdom: { reconfigure(to: { url: string }): void } };
    const home = window.location.href;
    jsdom.reconfigure({ url });
    onTestFinished(() => { window.sessionStorage.clear(); jsdom.reconfigure({ url: home }); });
    if (marked) window.sessionStorage.setItem('onemind.kiosk', '1');
    hub.desktop = true;
    hub.signIn();
    writeLastUse(Date.now());
    app();
    await steps(2_000);
    expect(document.querySelector('.dash-root')).toBeVisible();
    act(heardScreenLocked);
    hub.screenLocked = true;
    await settle(60_000);
    expect(document.body.dataset.waiting).toBe('screen_locked');
    hub.screenLocked = false;
    await steps(3_000);
    expect(document.querySelector('.dash-root')).toBeVisible();
    expect(hub.of('/v1/auth/screen/handoff/shown')).toEqual([]);
  });
});
function Waits() { const { waiting } = useSession(); return waiting ? <p>over the work: {waiting}</p> : null; }
function Reader() { const { api } = useSignedIn(); usePoll(() => api.me(), 5_000); return null; }

describe('the page\'s own lock', () => {
  it('closes the page and locks the session at the hub; only a new sign-in opens it', async () => {
    const view = await signedIn();
    fireEvent.click(screen.getByText('Lock now'));
    expect(work()).toBeNull();
    expect(screen.getByRole('heading', { name: 'Welcome back, Sam Rivera' })).toBeVisible();
    await settle();
    expect(hub.session!.locked).toBe(true);
    expect(readRecord()).toMatchObject({ state: 'locked', told: true });
    view.unmount();
    page();
    await settle(60_000);
    expect(work()).toBeNull();
    expect(screen.getByRole('heading', { name: 'Welcome back, Sam Rivera' })).toBeVisible();
    await act(async () => { await ctx.signedIn(await ctx.anon.loginPassword({ username: 'owner', password: 'p' })); });
    expect(work()).toBeVisible();
  });

  it('holds with a hub that does not answer, and keeps telling it until it has heard, also after a reload', async () => {
    const view = await signedIn();
    hub.down = true;
    fireEvent.click(screen.getByText('Lock now'));
    expect(work()).toBeNull();
    await settle(20_000);
    expect(hub.of('/v1/auth/session/lock').length).toBeGreaterThan(2);
    expect(hub.session!.locked).toBe(false);
    view.unmount();
    page();
    await settle();
    expect(work()).toBeNull();
    hub.down = false; // it answers again: the session is still good there, and the page does not open
    await settle(30_000);
    expect(hub.session!.locked).toBe(true);
    expect(work()).toBeNull();
    const told = hub.of('/v1/auth/session/lock').length;
    await settle(10 * MIN);
    expect(hub.of('/v1/auth/session/lock')).toHaveLength(told);
  });

  it('a late try never locks the sign-in that replaced the locked one', async () => {
    await signedIn();
    hub.down = true;
    fireEvent.click(screen.getByText('Lock now'));
    await settle(500);
    hub.down = false;
    hub.signIn(); // another tab signed in again before this one heard of it
    await settle(60_000);
    expect(hub.session!.locked).toBe(false);
    expect(hub.of('/v1/auth/session/lock').every((s) => s.csrf === 'csrf-1')).toBe(true);
  });

  it('shows in every tab, and a sign-in in one opens the others', async () => {
    await signedIn();
    localStorage.setItem('onemind.sign-in', JSON.stringify({ state: 'locked', at: Date.now(), told: true, summary: { boxName: 'Home Hub', waiting: 0 } }));
    await otherTabWrote();
    expect(work()).toBeNull();
    hub.signIn();
    localStorage.setItem('onemind.sign-in', JSON.stringify({ state: 'in', at: Date.now() }));
    await otherTabWrote();
    expect(work()).toBeVisible();
  });

  describe('while a sign-in is on its way', () => {
    const summary = { boxName: 'Home Hub', waiting: 2, person: 'Sam Rivera' };
    /** Locked here, the hub not told yet; the password was right, and the answer of /v1/me is still to come. */
    async function halfway() {
      await signedIn();
      hub.silent = '/v1/auth/session/lock';
      fireEvent.click(screen.getByText('Lock now'));
      await settle(10);
      let release = () => {};
      hub.hold = { path: '/v1/me', until: new Promise<void>((resolve) => { release = resolve; }) };
      const done = ctx.anon.loginPassword({ username: 'owner', password: 'p' }).then((answer) => ctx.signedIn(answer));
      await settle();
      expect(work()).toBeNull();
      return async () => { await act(async () => { release(); await done; }); await settle(); };
    }

    it('another tab that only adds "the hub has heard" to this lock does not stop it', async () => {
      const finish = await halfway();
      const lock = readRecord()!;
      expect(lock).toMatchObject({ state: 'locked', told: false });
      localStorage.setItem('onemind.sign-in', JSON.stringify({ ...lock, told: true }));
      await otherTabWrote();
      expect(work()).toBeNull(); // still locked until the hub has said who it is
      await finish();
      expect(work()).toBeVisible();
      expect(readRecord()).toMatchObject({ state: 'in' });
    });

    it('a new lock in another tab still does', async () => {
      const finish = await halfway();
      writeRecord({ state: 'locked', at: Date.now(), told: true, summary });
      await otherTabWrote();
      await finish();
      expect(work()).toBeNull();
      expect(screen.getByRole('heading', { name: 'Welcome back, Sam Rivera' })).toBeVisible();
    });

    it('a sign-out in another tab still does', async () => {
      const finish = await halfway();
      writeRecord({ state: 'out', at: Date.now(), told: true });
      await otherTabWrote();
      await finish();
      expect(work()).toBeNull();
      expect(screen.getByText('sign-in page')).toBeVisible();
    });
  });

  it('a session the hub calls locked closes the page', async () => {
    await signedIn();
    hub.session!.locked = true;
    await act(async () => { await current!.api.instance().catch(() => undefined); });
    expect(work()).toBeNull();
    await settle();
    expect(screen.getByRole('heading', { name: 'Welcome back, Sam Rivera' })).toBeVisible();
    expect(screen.queryByText(/waiting for a decision/)).toBeNull(); // not known, so not said
  });

  it('can be left for the sign-in page, which ends the sign-in', async () => {
    await signedIn();
    fireEvent.click(screen.getByText('Lock now'));
    await settle();
    fireEvent.click(screen.getByRole('button', { name: 'Sign out' }));
    await settle();
    expect(screen.getByText('sign-in page')).toBeVisible();
    expect(hub.session).toBeNull();
  });
});

describe('after the browser was closed', () => {
  it.each([['15 minutes and more', 15 * MIN, false], ['less than 15 minutes', 14 * MIN, true]])('unused for %s', async (_, ago, opens) => {
    hub.signIn();
    writeLastUse(Date.now() - ago);
    page();
    await settle();
    expect(work() !== null).toBe(opens);
    expect(hub.session!.locked).toBe(!opens);
    if (!opens) expect(screen.getByRole('heading', { name: 'Welcome back, Sam Rivera' })).toBeVisible();
  });

  it('locks when the time of the last use is missing or in the future', async () => {
    for (const set of [() => localStorage.removeItem('onemind.last-use'), () => writeLastUse(Date.now() + 60 * MIN)]) {
      localStorage.clear();
      hub.signIn();
      set();
      const view = page();
      await settle();
      expect(work()).toBeNull();
      expect(hub.session!.locked).toBe(true);
      view.unmount();
    }
  });

  it('uses the person\'s own lock time', async () => {
    saveIdleLock('u-owner', 60);
    hub.signIn();
    writeLastUse(Date.now() - 45 * MIN);
    page();
    await settle();
    expect(work()).toBeVisible();
  });

  const withoutLockTime: Array<[string, () => void]> = [
    ['a member who never set one', () => { hub.role = 'adult'; }],
    ['a person who chose Off', () => { saveIdleLock('u-owner', 0); }],
  ];
  it.each(withoutLockTime.flatMap(([who, set]) => [[who, 14, set], [who, 16, set]] as const))('%s: opened again after %i minutes', async (_, minutes, set) => {
    set();
    const before = localStorage.getItem('onemind.person.u-owner:idle-lock-minutes');
    const view = await signedIn();
    fireEvent.keyDown(window, { key: 'a' });
    view.unmount(); // the browser is closed
    await settle(minutes * MIN);
    desktops = 0;
    page();
    await settle();
    expect(work() !== null).toBe(minutes < 15);
    expect(hub.session!.locked).toBe(minutes >= 15);
    if (minutes >= 15) {
      expect(desktops).toBe(0);
      expect(screen.getByRole('heading', { name: 'Welcome back, Sam Rivera' })).toBeVisible();
    }
    expect(localStorage.getItem('onemind.person.u-owner:idle-lock-minutes')).toBe(before);
  });

  it.each(withoutLockTime)('%s: a page that stays open never locks by itself', async (_, set) => {
    set();
    await signedIn();
    await settle(16 * MIN);
    expect(work()).toBeVisible();
    expect(hub.session!.locked).toBe(false);
  });

  it.each([['old', () => writeLastUse(Date.now() - 16 * MIN)], ['missing', () => localStorage.removeItem('onemind.last-use')]])(
    'with an %s time of the last use nothing private is drawn, also while the hub has not answered', async (_, set) => {
      hub.signIn();
      set();
      desktops = 0;
      hub.silent = '/v1/me';
      const waiting = page();
      await settle(5_000);
      expect(work()).toBeNull();
      waiting.unmount();
      hub.silent = '/v1/auth/session/lock';
      page();
      await settle(60_000);
      expect(screen.getByRole('heading', { name: 'Welcome back, Sam Rivera' })).toBeVisible();
      expect(hub.of('/v1/auth/session/lock').length).toBeGreaterThan(0);
      expect(hub.session!.locked).toBe(false); // it has not heard yet, and still nothing shows
      expect(desktops).toBe(0);
    });

  it('a touch in another tab counts; a computer that slept locks at the first touch', async () => {
    await signedIn();
    await settle(14 * MIN);
    writeLastUse(Date.now()); // the other tab
    await settle(14 * MIN);
    expect(work()).toBeVisible();
    vi.setSystemTime(Date.now() + 60 * MIN); // asleep: the clock moved, no timer ran
    fireEvent.pointerMove(window);
    await settle();
    expect(work()).toBeNull();
  });
});

describe('with the computer\'s clock set back while the page is open', () => {
  const setBack = (by: number) => vi.setSystemTime(Date.now() - by); // performance.now() goes on as before
  const asToken = async () => { page(); await settle(); await act(() => ctx.signIn('owner-token')); await settle(); };
  const kinds: Array<[string, () => Promise<unknown>]> = [['a browser sign-in', signedIn], ['a token sign-in', asToken]];

  it.each(kinds)('%s locks after its 15 minutes all the same', async (_, start) => {
    await start();
    await settle(MIN);
    setBack(120 * MIN);
    await settle(13 * MIN);
    expect(work()).toBeVisible();
    await settle(MIN);
    expect(work()).toBeNull();
    expect(screen.getByRole('heading', { name: 'Welcome back, Sam Rivera' })).toBeVisible();
  });

  it.each(kinds)('%s in use stays open, and locks 15 minutes after the last touch', async (_, start) => {
    await start();
    setBack(120 * MIN);
    for (let i = 0; i < 3; i++) {
      await settle(10 * MIN);
      fireEvent.keyDown(window, { key: 'a' });
    }
    await settle(14 * MIN);
    expect(work()).toBeVisible();
    await settle(MIN);
    expect(work()).toBeNull();
  });

  const otherTabUsed = (at: number) => {
    writeLastUse(at);
    window.dispatchEvent(new StorageEvent('storage', { key: 'onemind.last-use', newValue: String(at) }));
  };
  it('a touch in another tab after that still counts', async () => {
    await signedIn();
    setBack(120 * MIN);
    await settle(10 * MIN);
    otherTabUsed(Date.now());
    await settle(14 * MIN);
    expect(work()).toBeVisible();
    await settle(MIN);
    expect(work()).toBeNull();
  });

  it.each([['heard at once, also when the clock gets there', otherTabUsed, 8], ['found later', writeLastUse, 60]] as const)('a last use from the future does not: %s', async (_, write, ahead) => {
    await signedIn();
    await settle(5 * MIN);
    write(Date.now() + ahead * MIN);
    await settle(9 * MIN);
    expect(work()).toBeVisible();
    await settle(MIN);
    expect(work()).toBeNull();
    expect(hub.session!.locked).toBe(true);
  });

  it('a use from before, found later, is not taken for a newer one', async () => {
    saveIdleLock('u-owner', 60);
    await signedIn();
    await settle(5 * MIN);
    writeLastUse(Date.now()); // the other tab, then closed
    await settle(MIN);
    setBack(30 * MIN);
    await settle(58 * MIN);
    expect(work()).toBeVisible();
    await settle(MIN);
    expect(work()).toBeNull();
  });

  it('a person without a lock time still has a page that stays open', async () => {
    hub.role = 'adult';
    await signedIn();
    setBack(120 * MIN);
    await settle(180 * MIN);
    expect(work()).toBeVisible();
    expect(hub.session!.locked).toBe(false);
  });

  it('a page that opens asks again: a last use from before is then in the future', async () => {
    const view = await signedIn();
    view.unmount();
    setBack(120 * MIN);
    page();
    await settle();
    expect(work()).toBeNull();
    expect(hub.session!.locked).toBe(true);
  });
});

describe('signing out', () => {
  it('ends the session at the hub and clears every tab', async () => {
    await signedIn();
    writeAppSession({ person: 'u-owner', at: Date.now() });
    fireEvent.click(screen.getByText('Sign out here'));
    await settle();
    expect(screen.getByText('sign-in page')).toBeVisible();
    expect(hub.session).toBeNull();
    expect(readAppSession()).toBeNull();
    expect(readRecord()).toMatchObject({ state: 'out', told: true });
  });

  it('in another tab closes this one', async () => {
    await signedIn();
    hub.end();
    localStorage.setItem('onemind.sign-in', JSON.stringify({ state: 'out', at: Date.now(), told: true }));
    await otherTabWrote();
    expect(screen.getByText('sign-in page')).toBeVisible();
  });

  it('with a hub that does not answer stays signed out after a reload, and is told later', async () => {
    const view = await signedIn();
    hub.down = true;
    fireEvent.click(screen.getByText('Sign out here'));
    await settle();
    view.unmount();
    hub.down = false;
    page();
    expect(work()).toBeNull();
    await settle();
    expect(hub.session).toBeNull();
    expect(screen.getByText('sign-in page')).toBeVisible();
  });
});

describe('text of a note that was not saved', () => {
  function Probe() { ctx = useSession(); return null; }
  const waits = () => keptText('u-owner')?.fields.title;
  const press = async (name: string) => { fireEvent.click(screen.getByRole('button', { name })); await settle(); };
  /** The real page, signed in, with a text that waits as Notes leaves it. */
  beforeEach(async () => {
    hub.desktop = true;
    hub.signIn();
    writeLastUse(Date.now());
    render(<MemoryRouter><SessionProvider deps={deps}><App mock={false} /><Probe /></SessionProvider></MemoryRouter>);
    await settle(2_000);
    keep('u-owner', { fields: { kind: 'note', title: 'Half a thought', body: '', node_id: null, place_id: null, tags: [], shared_roles: [], shared_agents: [] } });
  });
  afterEach(() => forgetOthers());
  const lock = async () => { act(() => ctx.lock({ boxName: 'Home Hub', person: 'Sam Rivera' })); await settle(); };
  const signIn = async (person: string) => {
    hub.signIn(person);
    await act(() => ctx.signedIn({}));
  };

  it('waits through the page\'s lock for the same person, and leaves when somebody else signs in there', async () => {
    await lock();
    expect(waits()).toBe('Half a thought');
    await signIn('u-owner');
    expect(waits()).toBe('Half a thought');
    await lock();
    await signIn('u-teen');
    expect(waits()).toBeUndefined();
  });

  it('leaves on Sign out on the page', async () => {
    act(() => ctx.leave());
    await settle();
    expect(waits()).toBeUndefined();
    expect(hub.session).toBeNull();
    expect(readRecord()).toMatchObject({ state: 'out', told: true });
  });

  it('leaves on "Sign out and use the invite"', async () => {
    cleanup();
    render(<MemoryRouter><SessionProvider deps={deps}><App mock={false} invite="made-up-invite" /></SessionProvider></MemoryRouter>);
    await settle(2_000);
    expect(waits()).toBe('Half a thought');
    await press('Sign out and use the invite');
    expect(waits()).toBeUndefined();
    expect(hub.session).toBeNull();
    expect(readRecord()).toMatchObject({ state: 'out', told: true });
    expect(screen.getByRole('heading', { level: 1, name: 'Welcome to OneMind' })).toBeVisible();
  });

  it('leaves on Sign out on the lock screen', async () => {
    await lock();
    await press('Sign out');
    expect(screen.getByLabelText('Name')).toBeVisible();
    expect(waits()).toBeUndefined();
    expect(hub.session).toBeNull();
  });

  it('waits when the sign-in ran out, and when the person signs in again behind the box\'s locked screen', async () => {
    hub.screenLocked = true;
    await settle(60_000);
    await press('Sign in again');
    expect(hub.session).toBeNull();
    expect(waits()).toBe('Half a thought');
    hub.screenLocked = false;
    await signIn('u-owner');
    hub.session = null; // over at the hub
    await settle(60_000);
    expect(screen.getByLabelText('Name')).toBeVisible();
    expect(waits()).toBe('Half a thought');
  });
});

describe('installed apps', () => {
  it('get a new credential before the hour while the page is open and in use', async () => {
    await signedIn();
    await act(() => current!.api.openAppSession!());
    for (let i = 0; i < 12; i++) {
      await settle(10 * MIN);
      fireEvent.keyDown(window, { key: 'a' });
      expect(Date.now() - readAppSession()!.at).toBeLessThan(60 * MIN);
    }
    expect(hub.apps).toBeGreaterThanOrEqual(3);
    expect(readAppSession()!.at).toBeGreaterThan(Date.now() - 60 * MIN);
  });

  it('get none when nothing was opened, when the page is closed, or when it is locked', async () => {
    const view = await signedIn();
    await settle(14 * MIN);
    expect(hub.apps).toBe(0);
    await act(() => current!.api.openAppSession!());
    fireEvent.click(screen.getByText('Lock now'));
    await settle(120 * MIN);
    expect(hub.apps).toBe(1);
    view.unmount();
    await settle(120 * MIN);
    expect(hub.apps).toBe(1);
  });

  it('go on after the same person unlocks, and not for another person', async () => {
    await signedIn();
    await act(() => current!.api.openAppSession!());
    fireEvent.click(screen.getByText('Lock now'));
    await settle(5 * MIN);
    await act(async () => { await ctx.signedIn(await ctx.anon.loginPassword({ username: 'owner', password: 'p' })); });
    await settle();
    expect(hub.apps).toBe(2);
    writeAppSession({ person: 'u-somebody-else', at: Date.now() - 50 * MIN });
    await settle(5 * MIN);
    expect(hub.apps).toBe(2);
  });

  it('an app\'s own traffic is not a use of this page', async () => {
    await signedIn();
    await act(() => current!.api.openAppSession!());
    expect(hub.apps).toBe(1);
    await settle(15 * MIN);
    expect(work()).toBeNull();
    expect(hub.session!.locked).toBe(true);
  });
});
