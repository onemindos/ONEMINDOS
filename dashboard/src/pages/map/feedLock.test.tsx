// SPDX-License-Identifier: Apache-2.0
// WO-79: the live feed of a map that stays mounted while the hub says `screen_locked`. The session, the SDK's reader and
// the map are the real ones; a small hub in memory answers as core routers/events.py and identity/screenlock.py do.
import { act, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { writeLastUse } from '../../lib/browserSession';
import { SessionProvider, useSession } from '../../session';
import { MapScreen } from './MapScreen';
import { FLUSH_MS } from './useAssetStream';

vi.mock('../../shell/Shell', () => ({ useShell: () => ({ view: 'pro' }) }));
vi.mock('../../data/hub', () => ({
  useHub: () => ({ now: Date.now(), nodes: { data: [], error: undefined }, instance: { data: { name: 'Home', version: '1' } }, nodeStatus: () => 'online' }),
}));

const MIN = 60_000;
type Refusal = { status: number; reason?: string };
function memoryHub() {
  const hub = {
    locked: false,
    down: false,
    refuseFeed: undefined as Refusal | undefined, // the feed only, whatever the lock says
    values: { air: 20, soil: 30 } as Record<string, number>,
    retry: undefined as number | undefined,       // how soon the hub asks to be asked again after a feed ends (ms)
    feeds: [] as string[],                        // every request for the feed, by its answer
    open: new Set<ReadableStreamDefaultController<Uint8Array>>(),
    /** The hub ends the feeds, as it does when its check of the sign-in fails. */
    endFeeds() { for (const c of [...hub.open]) { hub.open.delete(c); c.close(); } },
  };
  const no = ({ status, reason }: Refusal) => Response.json(
    { error: status === 403 ? 'permission_denied' : 'unauthenticated', message: 'no', ...(reason ? { reason } : {}) }, { status });
  const line = (e: unknown) => new TextEncoder().encode(`data: ${JSON.stringify(e)}\n\n`);
  const feed = (signal?: AbortSignal | null) => new Response(new ReadableStream<Uint8Array>({
    start(c) {
      hub.open.add(c);
      const alive = setInterval(() => {
        if (hub.open.has(c)) c.enqueue(new TextEncoder().encode(': keepalive\n\n'));
        else clearInterval(alive);
      }, 15_000);
      signal?.addEventListener('abort', () => { if (hub.open.delete(c)) c.error(new DOMException('aborted', 'AbortError')); });
      if (hub.retry) c.enqueue(new TextEncoder().encode(`retry: ${hub.retry}\n\n`));
      const entries = Object.entries(hub.values);
      for (const [id, value] of entries) {
        c.enqueue(line({ type: 'asset.value', subject: { asset_class: 'sensor', asset_id: id, field: 'temp' },
          data: { snapshot: true, datapoint: { time: new Date().toISOString(), value, unit: 'Cel', quality: 'live' } } }));
      }
      c.enqueue(line({ type: 'stream.snapshot', data: { count: entries.length, state: 'ready' } }));
    },
  }), { headers: { 'content-type': 'text/event-stream' } });
  vi.stubGlobal('fetch', vi.fn(async (input: string, init?: RequestInit) => {
    const path = new URL(String(input), window.location.origin).pathname;
    const refusal = path === '/v1/events' && hub.refuseFeed ? hub.refuseFeed : hub.locked ? { status: 401, reason: 'screen_locked' } : undefined;
    if (path === '/v1/events') hub.feeds.push(hub.down ? 'no answer' : refusal ? `${refusal.status} ${refusal.reason ?? ''}`.trim() : '200');
    if (hub.down) throw new TypeError('Failed to fetch');
    if (refusal) return no(refusal);
    if (path === '/v1/events') return feed(init?.signal);
    if (path === '/v1/me') {
      return Response.json({ principal: { id: 'u-owner', kind: 'person', role: 'owner', display_name: 'Sam Rivera' }, token: null, session: null,
        passkeys: 0, scopes: ['*'], capabilities: ['can_approve'], step_up: {} });
    }
    if (path === '/v1/sites' || path === '/v1/machines') return Response.json([]);
    if (path === '/v1/map/packs') return Response.json({ packs: [], free_bytes: null });
    return Response.json({ error: 'not_found', message: 'no' }, { status: 404 });
  }));
  return hub;
}

/** As App.tsx does it: the open work stays mounted, and hidden, while the page waits. */
function View() {
  const { session, waiting } = useSession();
  return <>
    {waiting && <p>waiting: {waiting}</p>}
    {session && <div data-testid="work" style={{ display: waiting ? 'none' : 'contents' }}><MapScreen key={session.key} /></div>}
  </>;
}
/** Time passes; then the moment a feed that was just read needs to draw its values (FLUSH_MS). */
const settle = async (ms: number) => {
  await act(() => vi.advanceTimersByTimeAsync(ms));
  await act(() => vi.advanceTimersByTimeAsync(FLUSH_MS + 50));
};
const warned = () => screen.queryAllByText(/may not read asset values/).length > 0;
/** Every asset reading in the page's text, for example "air · 20 °C". */
const readings = () => [...new Set(document.body.textContent?.match(/(air|soil) · [\d.]+ °C/g))].sort();
/** Time passes in small steps until something is so: the moment itself, not some time after it. */
const until = async (so: () => boolean) => {
  for (let ms = 0; !so() && ms < 10_000; ms += 10) await act(() => vi.advanceTimersByTimeAsync(10));
  expect(so()).toBe(true);
};
const shows = (text: RegExp) => screen.queryAllByText(text).length > 0;

let hub: ReturnType<typeof memoryHub>;
beforeEach(() => {
  vi.useFakeTimers();
  localStorage.clear();
  sessionStorage.clear();
  document.cookie = 'onemind_csrf=csrf-1; path=/';
  hub = memoryHub();
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  localStorage.clear();
  sessionStorage.clear();
  document.cookie = 'onemind_csrf=; path=/; max-age=0';
});

async function liveMap() {
  writeLastUse(Date.now());
  const view = render(<MemoryRouter><SessionProvider deps={{ mock: false }}><View /></SessionProvider></MemoryRouter>);
  await settle(1_000);
  expect(screen.getByText('Live')).toBeVisible();
  expect(document.body.textContent).toMatch(/air · 20 °C/);
  expect(document.body.textContent).toMatch(/soil · 30 °C/);
  expect(hub.feeds).toEqual(['200']);
  return { ...view, map: screen.getByTestId('work').firstElementChild! };
}
async function lock() {
  hub.locked = true;
  hub.endFeeds();
  await settle(2_000); // the SDK's own wait before it connects again
}

describe('the live feed of a map behind the box\'s locked screen', () => {
  it('is Live again after the unlock, on the same map, with the values of now', async () => {
    const { map } = await liveMap();
    await lock();
    expect(hub.feeds).toEqual(['200', '401 screen_locked']);
    await settle(MIN);
    expect(screen.getByText('waiting: screen_locked')).toBeVisible();
    expect(screen.getByTestId('work')).not.toBeVisible();
    hub.values = { air: 25 }; // changed, and one is gone
    hub.locked = false;
    await settle(5_000);
    expect(screen.queryByText('waiting: screen_locked')).toBeNull();
    expect(screen.getByTestId('work').firstElementChild).toBe(map); // never mounted again
    expect(warned()).toBe(false);
    expect(screen.getByText('Live')).toBeVisible();
    expect(shows(/air · 25/)).toBe(true);
    expect(shows(/air · 20|soil/)).toBe(false);
    expect(hub.feeds).toEqual(['200', '401 screen_locked', '200']);
    expect(hub.open.size).toBe(1);
  });

  it('asks for the feed once while locked, however long that is', async () => {
    await liveMap();
    await lock();
    await settle(15 * MIN);
    hub.down = true; // an answer that does not come is no unlock
    await settle(5 * MIN);
    hub.down = false;
    await settle(10 * MIN);
    expect(hub.feeds).toEqual(['200', '401 screen_locked']);
    expect(hub.open.size).toBe(0);
  });

  it('recovers from a short lock that only the feed met', async () => {
    await liveMap();
    await lock();
    expect(screen.getByText('waiting: screen_locked')).toBeVisible(); // the feed's answer hides the page, like any other's
    hub.locked = false;
    await settle(5_000);
    expect(warned()).toBe(false);
    expect(screen.getByText('Live')).toBeVisible();
    expect(hub.feeds).toEqual(['200', '401 screen_locked', '200']);
  });

  it('opens one feed after each of two locks, and none beside a feed that a lock left open', async () => {
    await liveMap();
    for (const n of [1, 2]) {
      await lock();
      await settle(MIN);
      hub.locked = false;
      await settle(5_000);
      expect(hub.feeds.filter((f) => f === '200')).toHaveLength(1 + n);
      expect(hub.open.size).toBe(1);
    }
    hub.locked = true; // the hub has not looked at the open feed again yet
    await settle(MIN);
    expect(screen.getByText('waiting: screen_locked')).toBeVisible();
    hub.locked = false;
    await settle(MIN);
    expect(hub.feeds).toHaveLength(5);
    expect(hub.open.size).toBe(1);
    expect(screen.getByText('Live')).toBeVisible();
  });

  it('a map closed behind the lock opens no feed', async () => {
    const { unmount } = await liveMap();
    await lock();
    unmount();
    hub.locked = false;
    await settle(MIN);
    expect(hub.feeds).toEqual(['200', '401 screen_locked']);
  });
});

describe('any other refusal stays a refusal', () => {
  it.each<[string, Refusal]>([
    ['403', { status: 403 }],
    ['401 for another reason', { status: 401, reason: 'remote_factor_required' }],
    ['401 without a reason', { status: 401 }],
  ])('%s is said, asked for once, and a later lock and unlock does not ask again', async (_, refusal) => {
    await liveMap();
    hub.refuseFeed = refusal;
    hub.endFeeds();
    await settle(2_000);
    expect(warned()).toBe(true);
    expect(screen.queryByText(/waiting:/)).toBeNull();
    hub.locked = true;
    await settle(MIN);
    hub.locked = false;
    await settle(MIN);
    expect(warned()).toBe(true);
    expect(readings()).toEqual([]);
    expect(hub.feeds).toHaveLength(2);
    expect(hub.open.size).toBe(0);
  });

  it('an access token has no screen to unlock, so its refusal is said as before', async () => {
    sessionStorage.setItem('onemind.token', 'owner-token');
    await liveMap();
    hub.refuseFeed = { status: 401, reason: 'screen_locked' };
    hub.endFeeds();
    await settle(MIN);
    expect(warned()).toBe(true);
    expect(readings()).toEqual([]);
    expect(screen.queryByText(/waiting:/)).toBeNull();
    expect(hub.feeds).toEqual(['200', '401 screen_locked']);
  });

  // The SDK waits at least half of `retry` (1 s without one) before it asks again, longer than FLUSH_MS. Only a hub that
  // asks for less can refuse while values are still waiting to be drawn.
  it.each([
    ['at once', false],
    ['while its first values wait to be drawn', true],
  ])('a hub that refuses the feed after the unlock is believed, %s, and no reading stays on the map', async (_, pending) => {
    const { map } = await liveMap();
    expect(readings()).toEqual(['air · 20 °C', 'soil · 30 °C']);
    await lock();
    await settle(MIN);
    const before = ['200', '401 screen_locked'];
    expect(hub.feeds).toEqual(before);
    if (pending) {
      hub.values = { air: 26, soil: 31 };
      hub.retry = 100;
      hub.locked = false;
      await until(() => hub.feeds.length === 3);
      before.push('200');
      const read = Date.now();
      hub.refuseFeed = { status: 403 };
      hub.endFeeds();
      await until(warned);
      expect(Date.now() - read).toBeLessThan(FLUSH_MS - 10); // so the flush of 26 and 31 is still to come
    } else {
      hub.refuseFeed = { status: 403 };
      hub.locked = false;
      await until(warned);
    }
    expect(screen.queryByText(/waiting:/)).toBeNull();
    const atOnce = readings();
    await settle(FLUSH_MS);
    const drawn = readings();
    await settle(MIN);
    expect({ atOnce, drawn, later: readings() }).toEqual({ atOnce: [], drawn: [], later: [] });
    expect(warned()).toBe(true);
    expect(screen.getByTestId('work').firstElementChild).toBe(map); // never mounted again
    expect(hub.feeds).toEqual([...before, '403']);
    expect(hub.open.size).toBe(0);
  });
});
