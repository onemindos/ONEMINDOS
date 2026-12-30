// SPDX-License-Identifier: Apache-2.0
import { act, fireEvent, render, screen, within } from '@testing-library/react';
import { PROTOCOL_MAX_HEADER, PROTOCOL_MIN_HEADER, PROTOCOL_VERSION } from '@onemind/sdk';
import { Profiler } from 'react';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../App';
import { DEMO_TOKENS, INSTANCE } from '../api/fixtures';
import { MockApi } from '../api/mock';
import { ApiError, type CatalogApp } from '../api/types';
import { HubProvider, useHub } from '../data/hub';
import { isLocked, onLockedAnswer, readRecord, withBrowserSession } from '../lib/browserSession';
import { resetProtocolState, useUpdateNeeded } from '../lib/protocol';
import { SessionProvider, useSession } from '../session';
import { seriousViolations } from '../test/helpers';
import { SettingsOptionalFeatures } from './SettingsOptionalFeatures';

const token = 'owner-demo';

function mount({ observedNode = INSTANCE.hub_node_id, custom = false, denied = false, status = 'installed', reachable = true, age = 1_000, health = 'healthy', detail = undefined as (() => Response | Promise<Response>) | undefined, hang = undefined as { on: boolean; late: ((apps: CatalogApp[]) => void)[] } | undefined } = {}) {
  const calls = vi.fn(async (url: string) => {
    switch (new URL(url, window.location.origin).pathname) {
      case '/v1/apps':
        try {
          return Response.json(await apps());
        } catch (e) {
          if (e instanceof ApiError && e.status > 0) return Response.json({ error: e.code, message: e.message }, { status: e.status });
          throw e;
        }
      case '/v1/apps/ollama':
        return detail ? detail() : Response.json({ health: { state: health, observed_node_id: observedNode, checked_at: new Date(Date.now() - age).toISOString() } });
      case '/v1/apps/ollama/placement':
        return Response.json({ targeted_lifecycle: 'unsupported', fit: { nodes: [{ node_id: INSTANCE.hub_node_id, verdict: 'yes', reasons: [] }] } });
      default:
        return Response.json({}, { status: 404 });
    }
  });
  vi.stubGlobal('fetch', calls);
  const api = new MockApi(token);
  const readApps = api.apps.bind(api);
  const apps = vi.fn(async () => {
    if (hang?.on) return new Promise<CatalogApp[]>(resolve => { hang.late.push(resolve); });
    if (!reachable) throw new ApiError(0, 'network', 'unreachable');
    if (denied) throw new ApiError(403, 'permission_denied', 'denied');
    return (await readApps()).map(app => app.id === 'ollama'
      ? { ...app, source: custom ? 'https://example.test/ollama' : 'https://github.com/ollama/ollama', status, installed: status === 'installed' } : app);
  });
  const request = vi.spyOn(api, 'createAction');
  window.sessionStorage.setItem('onemind.token', token);
  render(<MemoryRouter initialEntries={['/settings/optional-features']}>
    <SessionProvider deps={{ mock: false, makeApi: () => api, knownPrincipal: () => DEMO_TOKENS[token] }}>
      <App mock={false} />
    </SessionProvider>
  </MemoryRouter>);
  return { apps, request, calls };
}

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function controlStatusDeadline() {
  const deadlines: (() => void)[] = [];
  const browserTimers: Pick<WindowOrWorkerGlobalScope, 'setTimeout'> = window;
  const schedule = browserTimers.setTimeout.bind(window);
  const timer = vi.spyOn(browserTimers, 'setTimeout').mockImplementation((handler, delay, ...args) => {
    if (delay === 8_000 && typeof handler === 'function') deadlines.push(() => handler(...args));
    return schedule(handler, delay, ...args);
  });
  return { expire: () => deadlines.splice(0).forEach(run => run()), restore: () => timer.mockRestore() };
}

it.each(['headers', 'body'])('times out while waiting for workload response %s and restores retry', async (stall) => {
  const deadline = controlStatusDeadline();
  let answer!: () => void;
  let first = true;
  const fixture = (state: string) => ({
    health: { state, observed_node_id: INSTANCE.hub_node_id, checked_at: new Date(Date.now() - 1000).toISOString() },
  });
  try {
    const { request } = mount({ detail: () => {
      if (!first) return Response.json(fixture('healthy'));
      first = false;
      if (stall === 'headers') return new Promise(resolve => { answer = () => resolve(Response.json(fixture('unhealthy'))); });
      const response = Response.json({});
      vi.spyOn(response, 'text').mockImplementation(() => new Promise(resolve => {
        answer = () => resolve(JSON.stringify(fixture('unhealthy')));
      }));
      return response;
    } });
    await vi.waitFor(() => expect(answer).toBeTypeOf('function'));
    expect(screen.getByText('Checking workload health…')).toBeVisible();
    act(deadline.expire);
    expect(screen.getByText('Workload health check timed out')).toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: 'Check machine again' }));
    expect(await screen.findByText('Workload ready')).toBeVisible();
    await act(async () => answer());
    expect(screen.getByText('Workload ready')).toBeVisible();
    expect(screen.queryByText('Needs attention')).toBeNull();
    expect(request).not.toHaveBeenCalled();
  } finally {
    deadline.restore();
  }
});

it('times out a stalled catalog read and recovers with a manual retry', async () => {
  const deadline = controlStatusDeadline();
  const hang = { on: true, late: [] as ((apps: CatalogApp[]) => void)[] };
  try {
    mount({ hang });
    await vi.waitFor(() => expect(hang.late).toHaveLength(1));
    act(deadline.expire);
    expect(screen.getByText('Catalog check timed out. Try again.')).toBeVisible();
    hang.on = false;
    fireEvent.click(screen.getByRole('button', { name: 'Check catalog again' }));
    expect(await screen.findByRole('link', { name: 'Review Ollama in Market' })).toBeVisible();
    await act(async () => hang.late[0]!([]));
    expect(screen.getByRole('link', { name: 'Review Ollama in Market' })).toBeVisible();
  } finally {
    deadline.restore();
  }
});

it('registers one accessible Settings entry and reads the matching Market provider without requesting a change', async () => {
  const { apps, request } = mount();
  expect(await screen.findByRole('heading', { name: 'Optional Features' })).toBeVisible();
  const nav = screen.getByRole('navigation', { name: 'Settings sections' });
  expect(within(nav).getByRole('link', { name: 'Optional Features' })).toHaveAttribute('aria-current', 'page');
  expect(await screen.findByText('Workload ready')).toBeVisible();
  expect(await screen.findByText('Fits this hub')).toBeVisible();
  expect(screen.getByRole('group', { name: 'The provider cannot bind these actions to a single machine' })).toBeDisabled();
  expect(screen.getByRole('link', { name: 'Review Ollama in Market' })).toHaveAttribute('href', '/market/ollama');
  for (const action of ['Install', 'Enable', 'Permissions', 'Uninstall']) {
    const buttons = screen.getAllByRole('button', { name: action });
    expect(buttons).toHaveLength(3);
    for (const button of buttons) expect(button).toBeDisabled();
  }
  expect(apps).toHaveBeenCalled();
  expect(request).not.toHaveBeenCalled();
  expect(await seriousViolations()).toEqual([]);
});

it('does not use another machine’s health and clears live information on disconnect', async () => {
  const { apps, request } = mount({ observedNode: 'elsewhere' });
  expect(await screen.findByText('The gateway observed this workload on a different machine.')).toBeVisible();
  expect(screen.queryByText('Workload ready')).toBeNull();
  const before = apps.mock.calls.length;
  act(() => window.dispatchEvent(new Event('online')));
  expect(await screen.findByRole('link', { name: 'Review Ollama in Market' })).toBeVisible();
  expect(apps.mock.calls.length).toBeGreaterThan(before);
  expect(request).not.toHaveBeenCalled();
});

it('does not report running when the app stopped and the app state feed still has an older observation', async () => {
  mount({ status: 'stopped' });
  expect(await screen.findByText('Installed. Stopped according to the gateway.')).toBeVisible();
  expect(await screen.findByText('Fits this hub')).toBeVisible();
  expect(screen.queryByText('Workload ready')).toBeNull();
});

it('shows the reachable local catalog despite a false browser connectivity hint', async () => {
  const hint = vi.spyOn(window.navigator, 'onLine', 'get').mockReturnValue(false);
  try {
    const { apps } = mount();
    expect(await screen.findByRole('link', { name: 'Review Ollama in Market' })).toBeVisible();
    const before = apps.mock.calls.length;
    act(() => window.dispatchEvent(new Event('offline')));
    expect(await screen.findByRole('link', { name: 'Review Ollama in Market' })).toBeVisible();
    expect(apps.mock.calls.length).toBeGreaterThan(before);
  } finally {
    hint.mockRestore();
  }
});

it('shows loading on recheck and ignores an older catalog success after a newer denial', async () => {
  const { apps } = mount();
  await screen.findByRole('link', { name: 'Review Ollama in Market' });
  const prior = await apps.mock.results[0]!.value;
  let finishOlder!: (value: typeof prior) => void;
  apps.mockImplementationOnce(() => new Promise(resolve => { finishOlder = resolve; }))
    .mockRejectedValueOnce(new ApiError(403, 'permission_denied', 'denied'));
  act(() => window.dispatchEvent(new Event('offline')));
  expect(screen.getByText('Checking the gateway catalog…')).toBeVisible();
  act(() => window.dispatchEvent(new Event('online')));
  await screen.findByText('Access denied. Ask the owner to check the catalog.');
  await act(async () => finishOlder(prior));
  expect(screen.getByText('Access denied. Ask the owner to check the catalog.')).toBeVisible();
  expect(screen.queryByRole('link', { name: 'Review Ollama in Market' })).toBeNull();
});

it.each([
  [{ age: 45_000 }, /Last observation was/],
  [{ health: 'unknown' }, 'Unknown'],
] as const)('does not present an old or unavailable workload observation as ready', async (opts, expected) => {
  mount(opts);
  expect(await screen.findByText('Fits this hub')).toBeVisible();
  const panel = screen.getByRole('region', { name: 'Local model support' });
  expect(within(panel).getAllByText(expected).length).toBeGreaterThan(0);
  expect(within(panel).queryByText('Workload ready')).toBeNull();
});

it.each([
  [{ reachable: false }, 'Gateway unreachable. Reconnect to the gateway and try again.'],
  [{ custom: true }, 'Unavailable. This gateway did not offer the approved Ollama entry.'],
  [{ denied: true }, 'Access denied. Ask the owner to check the catalog.'],
] as const)('fails closed for unavailable or denied catalog access', async (opts, message) => {
  const { calls, request } = mount(opts);
  expect(await screen.findByText(message)).toBeVisible();
  expect(screen.queryByRole('link', { name: 'Review Ollama in Market' })).toBeNull();
  expect(calls.mock.calls.some(([url]) => String(url).includes('/v1/apps/ollama/placement'))).toBe(false);
  expect(request).not.toHaveBeenCalled();
});

// Only Date stands still, on a whole second as in the gateway's Date header, so each age is exact.
it.each([
  [-1_500, true], [-2_000, true], [-2_001, false], [-60_000, false], [-86_400_000, false],
  [20_000, true], [20_001, false],
])('accepts clock rounding only: an observation %i ms old is ready: %s', async (age, ready) => {
  vi.useFakeTimers({ toFake: ['Date'], now: Math.ceil(Date.now() / 1000) * 1000 });
  mount({ age });
  expect(await screen.findByText('Fits this hub')).toBeVisible();
  if (ready) expect(await screen.findByText('Workload ready')).toBeVisible();
  else {
    const health = screen.getByText('Workload health on this hub').nextElementSibling;
    await vi.waitFor(() => expect(health).toHaveTextContent(/^Unknown/));
    expect(screen.queryByText('Workload ready')).toBeNull();
  }
});

it.each([
  ['no check time', () => Response.json({ health: { state: 'healthy', observed_node_id: INSTANCE.hub_node_id, checked_at: null } }), 'Unknown'],
  ['no observed machine', () => Response.json({ health: { state: 'healthy', checked_at: new Date().toISOString() } }), 'Unknown'],
  ['health denied', () => Response.json({ error: { code: 'permission_denied', message: 'denied' } }, { status: 403 }), 'Access denied'],
] as const)('does not report ready with %s', async (_case, detail, expected) => {
  mount({ detail });
  expect(await screen.findByText('Fits this hub')).toBeVisible();
  const health = screen.getByText('Workload health on this hub').nextElementSibling;
  await vi.waitFor(() => expect(health).toHaveTextContent(expected));
  expect(screen.queryByText('Workload ready')).toBeNull();
});

it.each([
  [{}, 'Fits this hub'],
  [{ denied: true }, 'Access denied. Ask the owner to check the catalog.'],
] as const)('lets a completed manual recheck replace a first request that hangs', async (opts, expected) => {
  const hang = { on: true, late: [] as ((apps: CatalogApp[]) => void)[] };
  const { request } = mount({ ...opts, hang });
  expect(await screen.findByText('Checking the gateway catalog…')).toBeVisible();
  hang.on = false;
  fireEvent.click(screen.getByRole('button', { name: 'Check catalog again' }));
  expect(await screen.findByText(expected)).toBeVisible();
  expect(screen.queryByText('Checking the gateway catalog…')).toBeNull();
  expect(hang.late.length).toBeGreaterThan(0);
  await act(async () => hang.late.forEach(answer => answer([])));
  expect(screen.getByText(expected)).toBeVisible();
  expect(request).not.toHaveBeenCalled();
});

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>(done => { resolve = done; });
  return { promise, resolve };
}

function lockedAnswer(reason: 'session_locked' | 'screen_locked', body?: Promise<object>) {
  const payload = { error: 'unauthenticated', message: 'Locked', reason };
  const response = Response.json(payload, { status: 401 });
  // Control the clone read the session wrapper awaits independently of SDK response parsing.
  const json = vi.fn(() => body ?? Promise.resolve(payload));
  vi.spyOn(response, 'clone').mockReturnValue(Object.assign(Response.json(payload), { json }));
  return { response, json, payload };
}

function CookieSessionProbe() {
  const { session, locked, waiting, signedIn } = useSession();
  return <>
    <button onClick={() => void signedIn()}>Open fixture session</button>
    <output aria-label="Cookie session">{session ? session.key : 'Signed out'}</output>
    <output aria-label="Lock state">{locked ? 'Locked' : waiting ?? 'Open'}</output>
  </>;
}

function OptionalFeaturesWithTargetControl() {
  const { instance } = useHub();
  return <>
    <button onClick={() => void instance.reload()}>Refresh fixture target</button>
    <SettingsOptionalFeatures />
  </>;
}

function ProtocolProbe() {
  const update = useUpdateNeeded();
  return <output aria-label="Protocol state">{update ? `Update needed: ${update.min}` : 'Current'}</output>;
}

async function withCookieStatus(
  firstAnswer: Promise<Response>,
  check: (fixture: {
    signals: AbortSignal[];
    pendingDeadlines: () => unknown[];
    lockListener: ReturnType<typeof vi.fn>;
    changeTarget: () => Promise<void>;
    hidePage: () => Promise<void>;
  }) => Promise<void>,
  firstPlacementDenied = false,
  options: {
    onPageCommit?: () => void;
    laterHealth?: readonly Promise<Response>[];
    denyAllPlacement?: boolean;
  } = {},
) {
  vi.useFakeTimers({ now: Math.ceil(Date.now() / 1000) * 1000 });
  const schedule = vi.spyOn(window, 'setTimeout');
  const cancel = vi.spyOn(window, 'clearTimeout');
  const pendingDeadlines = () => schedule.mock.calls.flatMap(([, delay], index) => {
    const id = schedule.mock.results[index]?.value;
    return delay === 8_000 && !cancel.mock.calls.some(([cleared]) => cleared === id) ? [id] : [];
  });
  // Only the in-memory api uses the fixture token. The SessionProvider opens its cookie branch.
  const api = new MockApi(token);
  const nodes = await api.nodes();
  const replacement = 'replacement-fixture-hub';
  let target = INSTANCE.hub_node_id;
  vi.spyOn(api, 'instance').mockImplementation(async () => ({ ...INSTANCE, hub_node_id: target }));
  vi.spyOn(api, 'nodes').mockResolvedValue([
    ...nodes,
    { ...nodes.find(node => node.node_id === target)!, node_id: replacement, hostname: replacement },
  ]);
  const catalog = (await api.apps()).map(app => app.id === 'ollama'
    ? { ...app, status: 'installed', installed: true } : app);
  const request = vi.spyOn(api, 'createAction');
  const signals: AbortSignal[] = [];
  let placements = 0;
  const fetch = vi.fn((url: string, init?: RequestInit): Response | Promise<Response> => {
    switch (new URL(url, window.location.origin).pathname) {
      case '/v1/apps':
        return Response.json(catalog);
      case '/v1/apps/ollama/placement':
        if ((++placements === 1 && firstPlacementDenied) || options.denyAllPlacement) return Response.json({}, { status: 403 });
        return Response.json({ targeted_lifecycle: 'unsupported', fit: { nodes: [{ node_id: target, verdict: 'yes', reasons: [] }] } });
      case '/v1/apps/ollama':
        signals.push(init!.signal!);
        return (signals.length === 1 ? firstAnswer : options.laterHealth?.[signals.length - 2]) ?? Response.json({
          health: { state: 'healthy', observed_node_id: target, checked_at: new Date(Date.now() - 1_000).toISOString() },
        });
      default:
        throw new Error(`Unexpected fixture request: ${url}`);
    }
  });
  vi.stubGlobal('fetch', fetch);
  // Node's Web Storage can shadow jsdom's. Keep the browser record in this fixture.
  const storage = new Map<string, string>();
  vi.stubGlobal('localStorage', {
    getItem: (key: string) => storage.get(key) ?? null,
    setItem: (key: string, value: string) => { storage.set(key, value); },
    removeItem: (key: string) => { storage.delete(key); },
  });
  const lockListener = vi.fn();
  const stop = onLockedAnswer(lockListener);
  const deps = { mock: false, makeApi: () => api };
  const view = (visible: boolean) => <MemoryRouter>
    <SessionProvider deps={deps}>
      <CookieSessionProbe />
      {options.laterHealth && <ProtocolProbe />}
      {options.onPageCommit
        ? <Profiler id="optional-features-fixture" onRender={options.onPageCommit}><CookieSettings visible={visible} /></Profiler>
        : <CookieSettings visible={visible} />}
    </SessionProvider>
  </MemoryRouter>;
  const page = render(view(true));
  try {
    document.cookie = 'onemind_csrf=optional-features-fixture; path=/';
    await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Open fixture session' })));
    expect(screen.getByLabelText('Cookie session')).toHaveTextContent(/^browser-/);
    expect(screen.getByLabelText('Lock state')).toHaveTextContent(/^Open$/);
    for (const [, init] of fetch.mock.calls) {
      expect(init?.method).toBe('GET');
      expect(new Headers(init?.headers).has('Authorization')).toBe(false);
    }
    await check({
      signals, pendingDeadlines, lockListener,
      hidePage: async () => { await act(async () => { page.rerender(view(false)); }); },
      changeTarget: async () => {
        target = replacement;
        await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Refresh fixture target' })));
        expect(screen.getByText(new RegExp(replacement))).toBeVisible();
      },
    });
    expect(request).not.toHaveBeenCalled();
    expect(fetch.mock.calls.every(([, init]) => init?.method === 'GET')).toBe(true);
  } finally {
    page.unmount();
    stop();
    document.cookie = 'onemind_csrf=; path=/; max-age=0';
    // Reset the real module's in-memory lock flag with a synthetic current success.
    const resetLock = withBrowserSession<(path: string) => Promise<Response>>(async () => new Response(null, { status: 204 }));
    await resetLock('/v1/apps/ollama');
    if (options.laterHealth) resetProtocolState();
    cancel.mockRestore();
    schedule.mockRestore();
  }
}

function CookieSettings({ visible }: { visible: boolean }) {
  const { session } = useSession();
  return session && visible ? <HubProvider><OptionalFeaturesWithTargetControl /></HubProvider> : null;
}

it.each((['headers', 'body'] as const).flatMap(stall =>
  (['retry', 'supersession', 'unmount', 'target change'] as const).map(transition => [stall, transition] as const),
))('discards a cookie lock with late %s after %s', async (stall, transition) => {
  const headers = deferred<Response>();
  const body = deferred<object>();
  const { response, json, payload } = lockedAnswer('session_locked', body.promise);
  if (stall === 'body') headers.resolve(response);

  await withCookieStatus(headers.promise, async ({ signals, pendingDeadlines, lockListener, changeTarget, hidePage }) => {
    const session = screen.getByLabelText('Cookie session').textContent;
    expect(signals).toHaveLength(1);
    const signal = signals[0]!;
    expect(signal.aborted).toBe(false);
    expect(pendingDeadlines()).toHaveLength(1);
    expect(screen.getByText('Checking workload health…')).toBeVisible();
    expect(json).toHaveBeenCalledTimes(stall === 'body' ? 1 : 0);
    expect(lockListener).not.toHaveBeenCalled();

    if (transition === 'retry') {
      await act(async () => { await vi.advanceTimersByTimeAsync(7_999); });
      expect(screen.getByText('Checking workload health…')).toBeVisible();
      expect(signal.aborted).toBe(false);
      expect(pendingDeadlines()).toHaveLength(1);
      await act(async () => { await vi.advanceTimersByTimeAsync(1); });
      expect(screen.getByText('Workload health check timed out')).toBeVisible();
      expect(signal.aborted).toBe(true);
      expect(pendingDeadlines()).toHaveLength(0);
    }

    if (transition === 'unmount') await hidePage();
    else if (transition === 'target change') await changeTarget();
    else await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Check machine again' })));

    expect(signal.aborted).toBe(true);
    expect(pendingDeadlines()).toHaveLength(0);
    if (transition === 'unmount') {
      expect(signals).toHaveLength(1);
      expect(screen.queryByRole('heading', { name: 'Optional Features' })).toBeNull();
    } else {
      expect(signals).toHaveLength(2);
      expect(signals[1]).not.toBe(signal);
      expect(signals[1]!.aborted).toBe(false);
      expect(screen.getByText('Workload ready')).toBeVisible();
    }

    // The transport deliberately ignores abort and delivers the original answer.
    await act(async () => {
      body.resolve(payload);
      headers.resolve(response);
    });
    expect(lockListener).not.toHaveBeenCalled();
    expect(isLocked(undefined)).toBe(false);
    expect(readRecord()?.state).toBe('in');
    expect(screen.getByLabelText('Cookie session').textContent).toBe(session);
    expect(screen.getByLabelText('Lock state')).toHaveTextContent(/^Open$/);
    if (transition !== 'unmount') expect(screen.getByText('Workload ready')).toBeVisible();
  }, transition === 'supersession');
});

it.each(['session_locked', 'screen_locked'] as const)('honors a current cookie 401 for %s', async (reason) => {
  const headers = deferred<Response>();
  const { response, json } = lockedAnswer(reason);
  await withCookieStatus(headers.promise, async ({ signals, pendingDeadlines, lockListener }) => {
    expect(signals).toHaveLength(1);
    expect(pendingDeadlines()).toHaveLength(1);
    expect(signals[0]!.aborted).toBe(false);
    await act(async () => headers.resolve(response));
    expect(json).toHaveBeenCalledTimes(1);
    expect(lockListener).toHaveBeenCalledExactlyOnceWith(reason);
    expect(isLocked(undefined)).toBe(true);
    expect(pendingDeadlines()).toHaveLength(0);
    if (reason === 'session_locked') {
      expect(readRecord()).toMatchObject({ state: 'locked', told: true });
      expect(screen.getByLabelText('Cookie session')).toHaveTextContent(/^Signed out$/);
      expect(screen.getByLabelText('Lock state')).toHaveTextContent(/^Locked$/);
    } else {
      expect(screen.getByLabelText('Cookie session')).toHaveTextContent(/^browser-/);
      expect(screen.getByLabelText('Lock state')).toHaveTextContent(/^screen_locked$/);
    }
  });
});

it.each((['headers', 'body'] as const).flatMap(stall =>
  (['unmount', 'target change'] as const).map(transition => [stall, transition] as const),
))('releases late cookie 401 %s inside the %s commit', async (stall, transition) => {
  const headers = deferred<Response>();
  const body = deferred<object>();
  const { response, json, payload } = lockedAnswer('screen_locked', body.promise);
  if (stall === 'body') headers.resolve(response);
  let observeCommit: (() => void) | undefined;
  await withCookieStatus(headers.promise, async ({ signals, pendingDeadlines, lockListener, changeTarget, hidePage }) => {
    expect(signals).toHaveLength(1);
    const signal = signals[0]!;
    expect(signal.aborted).toBe(false);
    expect(json).toHaveBeenCalledTimes(stall === 'body' ? 1 : 0);
    const session = screen.getByLabelText('Cookie session').textContent;
    const trace: string[] = [];
    const committed = () => transition === 'unmount'
      ? screen.queryByRole('heading', { name: 'Optional Features' }) === null
      : screen.queryByText(/replacement-fixture-hub/) !== null;
    expect(committed()).toBe(false);
    signal.addEventListener('abort', () => trace.push('abort'), { once: true });
    lockListener.mockImplementation(() => trace.push('listener'));
    observeCommit = () => {
      if (!committed()) return;
      observeCommit = undefined;
      trace.push(signal.aborted ? 'commit:aborted' : 'commit:live');
      trace.push('release');
      if (stall === 'body') body.resolve(payload);
      else headers.resolve(response);
      // This witnesses a native promise continuation, independent of passive cleanup.
      void Promise.resolve().then(() => trace.push('microtask'));
    };

    if (transition === 'unmount') await hidePage();
    else await changeTarget();

    console.info(`Optional Features ${transition}, late ${stall}: ${trace.join(' → ')}`);
    // Diagnostic for the pinned implementation. A live signal at commit only proves the interval exists.
    expect(trace.slice(0, 2), trace.join(' → ')).toEqual(['commit:live', 'release']);
    expect(trace, trace.join(' → ')).toContain('microtask');
    expect(trace, trace.join(' → ')).toContain('abort');
    expect(signal.aborted).toBe(true);
    expect(pendingDeadlines()).toHaveLength(0);
    expect(lockListener, trace.join(' → ')).not.toHaveBeenCalled();
    expect(isLocked(undefined)).toBe(false);
    expect(readRecord()?.state).toBe('in');
    expect(screen.getByLabelText('Cookie session').textContent).toBe(session);
    expect(screen.getByLabelText('Lock state')).toHaveTextContent(/^Open$/);
    if (transition === 'target change') expect(screen.getByText('Workload ready')).toBeVisible();
  }, false, { onPageCommit: () => observeCommit?.() });
});

it('keeps the current cookie lock and protocol state on stale success, then applies a current success', async () => {
  const stale = deferred<Response>();
  const currentLock = deferred<Response>();
  const currentSuccess = deferred<Response>();
  const { response: locked } = lockedAnswer('screen_locked');
  const minimum = PROTOCOL_VERSION + 1;
  const success = (state: string) => Response.json({
    health: { state, observed_node_id: INSTANCE.hub_node_id, checked_at: new Date(Date.now() - 1_000).toISOString() },
  }, { headers: { [PROTOCOL_MIN_HEADER]: String(minimum), [PROTOCOL_MAX_HEADER]: String(minimum) } });
  const retry = async () => {
    await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Check machine again' })));
  };

  await withCookieStatus(stale.promise, async ({ signals, pendingDeadlines, lockListener }) => {
    const session = screen.getByLabelText('Cookie session').textContent;
    expect(signals).toHaveLength(1);
    expect(signals[0]!.aborted).toBe(false);
    await retry();
    expect(signals).toHaveLength(2);
    expect(signals[0]!.aborted).toBe(true);
    expect(signals[1]!.aborted).toBe(false);
    await act(async () => currentLock.resolve(locked));
    expect(lockListener).toHaveBeenCalledExactlyOnceWith('screen_locked');
    expect(isLocked(undefined)).toBe(true);
    expect(screen.getByLabelText('Lock state')).toHaveTextContent(/^screen_locked$/);
    expect(screen.getByLabelText('Protocol state')).toHaveTextContent(/^Current$/);

    await act(async () => stale.resolve(success('unhealthy')));
    expect(lockListener).toHaveBeenCalledExactlyOnceWith('screen_locked');
    expect(isLocked(undefined)).toBe(true);
    expect(screen.getByLabelText('Cookie session').textContent).toBe(session);
    expect(screen.getByLabelText('Lock state')).toHaveTextContent(/^screen_locked$/);
    expect(screen.getByLabelText('Protocol state')).toHaveTextContent(/^Current$/);
    expect(screen.queryByText('Needs attention')).toBeNull();

    await retry();
    expect(signals).toHaveLength(3);
    expect(signals[2]!.aborted).toBe(false);
    expect(isLocked(undefined)).toBe(true);
    await act(async () => currentSuccess.resolve(success('healthy')));
    expect(isLocked(undefined)).toBe(false);
    expect(screen.getByLabelText('Protocol state')).toHaveTextContent(`Update needed: ${minimum}`);
    expect(screen.getByText('Workload ready')).toBeVisible();
    expect(pendingDeadlines()).toHaveLength(0);
    expect(lockListener).toHaveBeenCalledExactlyOnceWith('screen_locked');
  }, false, { laterHealth: [currentLock.promise, currentSuccess.promise], denyAllPlacement: true });
});
