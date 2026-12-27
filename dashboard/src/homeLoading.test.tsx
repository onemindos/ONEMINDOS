// SPDX-License-Identifier: Apache-2.0
// No false alarm while Home loads (WO-82): the whole dashboard on a hub whose lists answer when the test says.
import { act, fireEvent, render, renderHook, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from './App';
import { MockApi } from './api/mock';
import { ApiError } from './api/types';
import { heardScreenLocked, withBrowserSession, writeLastUse, writeRecord } from './lib/browserSession';
import { usePoll } from './lib/hooks';
import { SessionProvider } from './session';
import { layoutModeStore } from './shell/layoutMode';
import { renderApp } from './test/helpers';
import { newSpacesDocument, spacesResponse } from './test/spacesHub';

const ALARM = /not answering|last known|days? ago|\d+ d ago/i;
type List = 'nodes' | 'apps' | 'actions';
type Fate = number | 'never' | 'fails' | 'refused';
const LISTS: List[] = ['nodes', 'apps', 'actions'];

/** What each list does from now on: answers after so many ms, never answers, fails, or is refused for the role. */
let fate: Record<List, Fate>;
const all = (f: Fate): Record<List, Fate> => ({ nodes: f, apps: f, actions: f });

beforeEach(() => {
  vi.useFakeTimers({ now: Date.parse('2026-12-25T12:00:00Z') });
  for (const name of LISTS) {
    const real = MockApi.prototype[name] as () => Promise<unknown>;
    vi.spyOn(MockApi.prototype, name).mockImplementation(async function (this: MockApi) {
      const f = fate[name];
      if (f === 'never') return new Promise(() => undefined);
      if (f === 'fails') throw new ApiError(0, 'network', 'Failed to fetch');
      if (f === 'refused') throw new ApiError(403, 'permission_denied', 'not for your role');
      await new Promise((r) => setTimeout(r, f));
      return real.call(this);
    } as never);
  }
});
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const pass = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });
/** Mount and let lazily loaded parts arrive, without moving the clock. */
async function open(opts: Parameters<typeof renderApp>[0] = {}) {
  const app = renderApp({ token: 'owner-demo', ...opts });
  await arrived();
  return app;
}
async function arrived() {
  // The first test of the file waits for the screen's own code; without the screen there would be nothing to watch.
  for (let i = 0; i < 100 && !home()?.querySelector('h1'); i++) {
    await act(async () => { await vi.dynamicImportSettled(); await vi.advanceTimersByTimeAsync(0); });
  }
  expect(home().querySelector('h1')).not.toBeNull();
}
/** Home itself, without the bar above it (its connection sign is another matter). */
const home = () => document.getElementById('om-main')!;
async function watch(ms: number, look: () => void) {
  for (let t = 0; t < ms; t += 100) {
    look();
    await pass(100);
  }
  look();
}
/** A browser in which the owner chose the Console view (Node 25+ has no localStorage of its own to put it in). */
function consoleLayout() {
  const kept = new Map<string, string>();
  vi.stubGlobal('localStorage', { getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => void kept.set(k, v), removeItem: (k: string) => void kept.delete(k), clear: () => kept.clear() });
  layoutModeStore('owner').save('console');
}

describe('Home while the lists arrive', () => {
  const orders: List[][] = [
    ['nodes', 'apps', 'actions'], ['nodes', 'actions', 'apps'], ['apps', 'nodes', 'actions'],
    ['apps', 'actions', 'nodes'], ['actions', 'nodes', 'apps'], ['actions', 'apps', 'nodes'],
  ];
  it.each(orders)('never raises an alarm when they answer %s, %s, %s', async (a, b, c) => {
    fate = { [a]: 100, [b]: 2000, [c]: 4000 } as Record<List, Fate>;
    await open();
    await watch(5000, () => expect(document.body.textContent).not.toMatch(ALARM));
    expect(home().textContent).not.toMatch(/Connecting to your box/);
    expect(home().textContent).toMatch(/needs? you/);
  });

  it('says nothing for a second, then one quiet line until the last list is there', async () => {
    fate = { nodes: 3000, apps: 3000, actions: 3000 };
    await open();
    await watch(800, () => expect(home().textContent).not.toMatch(/Connecting/));
    await pass(400);
    expect(within(home()).getAllByText('Connecting to your box.')).toHaveLength(1);
    await pass(2000);
    expect(home().textContent).not.toMatch(/Connecting/);
  });

  it('lets the owner approve a request while the machines are still loading', async () => {
    fate = { nodes: 'never', apps: 200, actions: 200 };
    await open();
    const approve = vi.spyOn(MockApi.prototype, 'approve');
    await pass(300);
    const button = within(home()).getAllByRole('button', { name: 'Approve' })[0]!;
    expect(button).toBeEnabled();
    fireEvent.click(button);
    await pass(100);
    expect(approve).toHaveBeenCalledTimes(1);
  });

  it('raises no alarm when one list never answers, and does not claim that everything runs', async () => {
    fate = { nodes: 'never', apps: 300, actions: 300 };
    await open();
    await watch(25_000, () => expect(document.body.textContent).not.toMatch(ALARM));
    expect(home().textContent).toMatch(/Some of Home has not loaded yet/);
    expect(home().textContent).not.toMatch(/Everything( else)? is running/);
  });
});

describe('Home when the box really does not answer', () => {
  it('says so, with nothing "last known", offers Try again, and comes back by itself', async () => {
    fate = all('fails');
    await open();
    await pass(100);
    expect(home().textContent).toMatch(/Your box is not answering\. Nothing has loaded yet\./);
    expect(home().textContent).not.toMatch(/last known|days? ago/i);
    expect(within(home()).queryAllByRole('alert')).toEqual([]); // one line, not one alarm per tile
    fate = { ...all('fails'), apps: 50 };
    fireEvent.click(within(home()).getByRole('button', { name: 'Try again' }));
    await pass(200);
    expect(home().textContent).not.toMatch(ALARM);
    expect(home().textContent).toMatch(/Your box is answering again/);
  });

  it.each([['the desktop', 'owner-demo', false], ['the small screen', 'owner-demo', true], ['the simple one', 'guest-demo', false]])('shows no age while it was never heard, on the line or on a card: %s', async (_, token, small) => {
    if (small) consoleLayout();
    fate = all('fails');
    await open({ token });
    await pass(12_000);
    expect(home().textContent).toMatch(/Your box is not answering\. Nothing has loaded yet\./);
    expect(home().textContent).not.toMatch(/\d (s|min|h|d) ago|last known/i); // a time never set reads "20814 d ago"
  });

  it('says so after ten seconds when every request hangs', async () => {
    fate = all('never');
    await open();
    await watch(9000, () => expect(document.body.textContent).not.toMatch(ALARM));
    await pass(1500);
    expect(home().textContent).toMatch(/Your box is not answering\. Nothing has loaded yet\./);
  });

  it('is as strict as ever within ten seconds after the hub stops: last known and no decisions', async () => {
    fate = all(50);
    await open();
    await pass(500);
    expect(home().textContent).not.toMatch(ALARM);
    fate = all('fails');
    await pass(10_000);
    expect(home().textContent).toMatch(/The hub is not answering\. Everything here is its last known state\./);
    expect(within(home()).getAllByText('Last known').length).toBeGreaterThan(0);
    for (const b of within(home()).getAllByRole('button', { name: /^(Approve|Deny)$/ })) expect(b).toBeDisabled();
  });
});

describe('Home after a pause', () => {
  /** The machine sleeps: the clock moves on, but no timer runs. */
  const sleep = (ms: number) => vi.setSystemTime(Date.now() + ms);

  it('asks first: what was there stays, with no alarm and no old age, until the answers come', async () => {
    fate = all(50);
    await open();
    await pass(2000);
    fate = { nodes: 4000, apps: 3000, actions: 2000 };
    sleep(3600_000);
    await watch(6000, () => {
      expect(home().textContent).not.toMatch(ALARM);
      expect(home().textContent).not.toMatch(/1 h ago|machines? (is|are) offline and|Everything here/);
    });
  });

  it('says so after ten seconds when nobody answers, also when the first request broke off in its sleep', async () => {
    fate = all(50);
    await open();
    await pass(2000);
    fate = all('fails');
    sleep(3600_000);
    await watch(9000, () => expect(home().textContent).not.toMatch(ALARM));
    await pass(2500);
    expect(home().textContent).toMatch(/The hub is not answering/);
    expect(home().textContent).toMatch(/1 h ago/);
  });

  it('asks again when the page comes back to the front', async () => {
    fate = all(50);
    await open();
    await pass(1000);
    const visible = vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden');
    fate = all('never');
    await pass(9000); // a held page: its last request went out and never came back
    sleep(600_000); // not longer than the owner's page stays open without a touch: it locks after 15 minutes
    visible.mockReturnValue('visible');
    fate = all(500);
    act(() => { document.dispatchEvent(new Event('visibilitychange')); });
    expect(within(home()).getAllByRole('button', { name: 'Approve' })[0]).toBeEnabled();
    await watch(2000, () => expect(home().textContent).not.toMatch(ALARM));
  });

  it('asks at once when it comes to the front, without waiting for the next poll', async () => {
    fate = all(50);
    await open();
    await pass(1000);
    const visible = vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden');
    fate = all('never');
    await pass(20_000); // no answer for longer than a poll, and no jump of the clock
    const before = vi.mocked(MockApi.prototype.nodes).mock.calls.length;
    visible.mockReturnValue('visible');
    act(() => { document.dispatchEvent(new Event('visibilitychange')); });
    await pass(5);
    expect(vi.mocked(MockApi.prototype.nodes).mock.calls.length).toBe(before + 1);
  });
});

describe('Home after the box\'s own screen was locked', () => {
  let locked: boolean;
  const LOCKED = () => new ApiError(401, 'unauthenticated', 'The screen of this box is locked.', 'screen_locked');
  /** What a locked hub does to every request of a browser sign-in. */
  const refuseWhenLocked = () => { if (locked) { heardScreenLocked(); throw LOCKED(); } };
  const covered = () => /This page is locked/.test(document.body.textContent ?? '');

  /** Home in a browser sign-in: a token sign-in is not covered by the lock. */
  async function openSignedIn(who: string) {
    locked = false;
    document.cookie = 'onemind_csrf=synthetic; path=/';
    writeRecord({ state: 'in', at: Date.now() });
    writeLastUse(Date.now());
    vi.stubGlobal('fetch', vi.fn(async (input: string) => {
      const path = new URL(String(input), window.location.origin).pathname;
      if (path === '/v1/onboarding/state') return Response.json({ complete: true });
      // This Home is the classic one: the person's saved choice, which only the box can confirm.
      if (path === '/v1/me/spaces') return spacesResponse(newSpacesDocument({ classic_desktop: true }));
      return Response.json({ error: 'not_found', message: 'no' }, { status: 404 });
    }));
    const answers = withBrowserSession<(path: string) => Promise<Response>>(async () => new Response('{}', { status: 200 }));
    for (const name of ['me', 'instance', ...LISTS] as const) {
      const asked = MockApi.prototype[name] as () => Promise<unknown>;
      vi.spyOn(MockApi.prototype, name).mockImplementation(async function (this: MockApi) {
        refuseWhenLocked();
        await answers('/v1/me');
        return asked.call(this);
      } as never);
    }
    const api = new MockApi(who);
    render(<MemoryRouter><SessionProvider deps={{ mock: false, makeApi: () => api, knownPrincipal: () => undefined }}><App mock={false} /></SessionProvider></MemoryRouter>);
    await arrived();
    await pass(20_000);
  }
  async function lockFor(ms: number) {
    locked = true;
    await pass(ms);
    expect(covered()).toBe(true);
    locked = false;
  }
  async function uncovered() {
    for (let t = 0; covered() && t < 10_000; t += 100) await pass(100);
    expect(covered()).toBe(false);
  }
  afterEach(() => {
    document.cookie = 'onemind_csrf=; path=/; max-age=0';
    localStorage.clear();
  });

  it.each(['owner-demo', 'guest-demo'])('raises no alarm after the unlock, for %s', async (who) => {
    fate = all(50);
    await openSignedIn(who);
    const said = home().textContent;
    await lockFor(300_000);
    fate = all(500);
    await uncovered();
    await watch(45_000, () => expect(home().textContent).not.toMatch(/not answering|slow to answer|last known|could not load your apps|is locked/i));
    expect(said).not.toMatch(/slow to answer|not answering/);
    expect(home().textContent).not.toMatch(/Connecting/);
  });

  it('still says within ten seconds that the hub stopped, when it stopped during the lock', async () => {
    fate = all(50);
    await openSignedIn('owner-demo');
    await lockFor(300_000);
    fate = all('fails');
    await uncovered();
    await pass(10_500);
    expect(home().textContent).toMatch(/The hub is not answering\. Everything here is its last known state\./);
  });

  it('a list the hub refused from the start says why it is empty', async () => {
    const { result } = renderHook(() => usePoll(async () => { throw LOCKED(); }, 10_000), {
      wrapper: ({ children }) => <SessionProvider deps={{ mock: true }}>{children}</SessionProvider>,
    });
    await pass(10);
    expect(result.current).toMatchObject({ data: undefined, loading: false, error: { reason: 'screen_locked' } });
  });
});

describe('Home when the clock of the computer is set back', () => {
  /** The network corrects a clock that ran five minutes ahead. No time passes. */
  const setBack = () => vi.setSystemTime(Date.now() - 300_000);
  const approve = () => within(home()).getAllByRole('button', { name: 'Approve' })[0]!;

  it('raises no alarm while the hub answers, and Approve stays on', async () => {
    fate = all(50);
    await open();
    await pass(12_000);
    setBack();
    await watch(40_000, () => {
      expect(home().textContent).not.toMatch(ALARM);
      expect(approve()).toBeEnabled();
    });
  });

  it.each([['on a page never paused', 0], ['after an earlier pause', 600_000]])('raises no alarm when it happened in the background, %s', async (_, pause) => {
    fate = all(50);
    await open();
    await pass(2000);
    vi.setSystemTime(Date.now() + pause);
    await pass(12_000);
    const visible = vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden');
    fate = all('never');
    await pass(9000);
    setBack();
    await pass(11_000);
    visible.mockReturnValue('visible');
    fate = all(500);
    act(() => { document.dispatchEvent(new Event('visibilitychange')); });
    await watch(40_000, () => {
      expect(home().textContent).not.toMatch(ALARM);
      expect(home().textContent).not.toMatch(/Connecting/); // the hub answers: no waiting for the old time to come round
      expect(approve()).toBeEnabled();
    });
  });

  it.each([['at once', 0], ['later', 40_000]])('still says within ten seconds that the hub stopped, %s after it', async (_, ms) => {
    fate = all(50);
    await open();
    await pass(12_000);
    setBack();
    await pass(ms);
    expect(home().textContent).not.toMatch(ALARM);
    fate = all('fails');
    await pass(10_000);
    expect(home().textContent).toMatch(/The hub is not answering\. Everything here is its last known state\./);
    expect(home().textContent).toMatch(/Last answer from the hub \d+ s ago/);
    expect(approve()).toBeDisabled();
  });
});

describe('the other Homes and Installed', () => {
  it('the small screen: quiet while loading, then honest', async () => {
    consoleLayout();
    fate = { nodes: 4000, apps: 100, actions: 2000 };
    await open();
    expect(document.querySelector('.omh-home')).not.toBeNull();
    await watch(5000, () => expect(document.body.textContent).not.toMatch(ALARM));
    fate = all('fails');
    await pass(10_000);
    expect(home().textContent).toMatch(/The hub is not answering\. Everything below is its last known state\./);
  });

  it('the simple one, with the lists a guest may not read refused', async () => {
    fate = { nodes: 'refused', apps: 2000, actions: 'refused' };
    await open({ token: 'guest-demo' });
    expect(screen.getByRole('heading', { name: 'My apps' })).toBeInTheDocument();
    await watch(3000, () => expect(document.body.textContent).not.toMatch(ALARM));
    expect(home().textContent).toMatch(/The hub is answering/);
    fate = { ...fate, apps: 'fails' };
    await pass(31_000);
    // Refusals keep coming: the hub answers, only the apps do not.
    expect(home().textContent).not.toMatch(/not answering/);
    fate = all('fails');
    await pass(31_000);
    expect(home().textContent).toMatch(/The hub is not answering\. Everything here is its last known state\./);
    expect(home().textContent).toMatch(/\(last known\)/);
  });

  it('Installed', async () => {
    fate = { nodes: 4000, apps: 1500, actions: 100 };
    await open({ route: '/installed' });
    await watch(5000, () => expect(home().textContent).not.toMatch(ALARM));
    fate = all(1000);
    vi.setSystemTime(Date.now() + 3600_000);
    await watch(3000, () => expect(home().textContent).not.toMatch(ALARM));
    await watch(65_000, () => expect(home().textContent).not.toMatch(ALARM)); // nor between two polls
    fate = all('fails');
    await pass(10_000);
    expect(home().textContent).toMatch(/Last known installed apps, from/);
  });
});
