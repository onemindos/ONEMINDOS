// SPDX-License-Identifier: Apache-2.0
import { act, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../App';
import { DEMO_TOKENS, INSTANCE } from '../api/fixtures';
import { MockApi } from '../api/mock';
import { ApiError } from '../api/types';
import { SessionProvider } from '../session';
import { seriousViolations } from '../test/helpers';

const token = 'owner-demo';

function mount({ observedNode = INSTANCE.hub_node_id, custom = false, denied = false, status = 'installed', reachable = true, age = 1_000, health = 'healthy' } = {}) {
  const calls = vi.fn(async (url: string) => {
    switch (new URL(url, window.location.origin).pathname) {
      case '/v1/apps/ollama':
        return Response.json({ health: { state: health, observed_node_id: observedNode, checked_at: new Date(Date.now() - age).toISOString() } });
      case '/v1/apps/ollama/placement':
        return Response.json({ targeted_lifecycle: 'unsupported', fit: { nodes: [{ node_id: INSTANCE.hub_node_id, verdict: 'yes', reasons: [] }] } });
      default:
        return Response.json({}, { status: 404 });
    }
  });
  vi.stubGlobal('fetch', calls);
  const api = new MockApi(token);
  const readApps = api.apps.bind(api);
  const apps = vi.spyOn(api, 'apps').mockImplementation(async () => {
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

afterEach(() => vi.unstubAllGlobals());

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
