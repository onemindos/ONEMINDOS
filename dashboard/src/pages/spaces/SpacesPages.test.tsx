// SPDX-License-Identifier: Apache-2.0
import { fireEvent, render, screen, within } from '@testing-library/react';
import { ToastProvider } from '@onemind/ui';
import { MemoryRouter, Route, Routes } from 'react-router';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { SCREENS } from '../../screens/registry';
import { personList } from '../../data/prefs';
import { rememberCatalogueOpen } from '../../shell/bar/recentApps';
import { ChoosePanel } from '../../shell/spaces/ChoosePanel';
import { BrowserWindow } from '../../shell/BrowserWindow';
import { toRoute } from '../../shell/routes';
import { AppsSpace } from './Apps';
import { HealthSpace } from './Health';

const state = vi.hoisted(() => ({ enabled: true, mock: false, role: 'owner', failBuiltins: false, calls: [] as string[], signOut: vi.fn() }));
const browserApi = vi.hoisted(() => ({ openAppSession: vi.fn(), openBrowser: vi.fn() }));
vi.mock('../../shell/spacesDesktop', async (real) => ({ ...(await real<object>()), useSpacesDesktop: () => ({ enabled: state.enabled }) }));
vi.mock('../../shell/Shell', () => ({ useShell: () => ({ role: state.role, view: state.role === 'guest' ? 'simple' : 'pro' }) }));
vi.mock('../../session', () => ({
  useSignedIn: () => ({ api: browserApi, token: 'fixture', person: 'fixture', mock: state.mock }),
  useSession: () => ({ signOut: state.signOut }),
}));
vi.mock('../../data/hub', () => ({ useHub: () => ({
  instance: { data: { hub_node_id: 'hub' } }, apps: { data: [
    { id: 'notebook', installed: true, icon: null },
    { id: 'nextcloud', name: 'Nextcloud', installed: true, status: 'installed', icon: null },
    { id: 'firefox', name: 'Firefox', installed: true, browser: true, status: 'installed', icon: null },
    { id: 'jellyfin', name: 'Jellyfin', installed: false, status: 'not_installed', icon: null },
  ] },
}) }));

beforeEach(() => {
  Object.assign(state, { enabled: true, mock: false, role: 'owner', failBuiltins: false, calls: [] });
  browserApi.openAppSession.mockReset().mockResolvedValue(undefined);
  browserApi.openBrowser.mockReset().mockResolvedValue({ url: 'https://firefox.hub.test/' });
  vi.stubGlobal('fetch', vi.fn(async (raw: string) => {
    const url = new URL(raw);
    state.calls.push(url.pathname + url.search);
    switch (url.pathname) {
      case '/v1/system-apps': return Response.json([
        { id: 'photos', name: 'Photos', kind: 'native', disable: 'allowed', enabled: false, can_disable: true },
        { id: 'sample-disabled', name: 'Disabled example', kind: 'native', disable: 'allowed', enabled: false, can_disable: true },
        { id: 'notebook', name: 'Notebook', kind: 'container', disable: 'allowed', enabled: true, can_disable: true, status: 'installed' },
      ]);
      case '/v1/builtin-apps': return state.failBuiltins ? Response.json({}, { status: 503 }) : Response.json([
        { id: 'notes', name: 'Notes', route: '/apps/notes', state: 'records' },
        { id: 'photos', name: 'Photos', route: '/photos', state: 'existing' },
        { id: 'studio', name: 'Studio', route: '/studio', state: 'existing' },
        { id: 'terminal', name: 'Terminal', route: '/terminal', state: 'existing' },
        { id: 'vault', name: 'Vault', route: '/vault', state: 'unavailable' },
        { id: 'wellness', name: 'Wellness', route: '/apps/:appId', state: 'records' },
        { id: 'sample-records', name: 'Example records', route: '/apps/sample-records', state: 'records' },
        { id: 'sample-denied', name: 'Denied example', route: '/network', state: 'existing' },
        { id: 'sample-disabled', name: 'Disabled example', route: '/apps/sample-disabled', state: 'records' },
        { id: 'sample-unavailable', name: 'Unavailable example', route: '/apps/sample-unavailable', state: 'unavailable' },
      ]);
      case '/v1/usage': return Response.json({ nodes: [
        { node_id: 'hub', hostname: 'Home hub', cpu_pct: 23, mem_used_mb: 2048, mem_total_mb: 4096,
          disk_used_gb: 42, disk_total_gb: 100, temp_c: 49, status: 'online', stale: false },
        { node_id: 'greenhouse', hostname: 'Greenhouse', status: 'stale', stale: true },
      ] });
      case '/v1/monitoring/summary': return Response.json({ open_alerts: { critical: 0, warning: 1, info: 0 },
        storage: [{ node_id: 'hub', state: 'protected' }, { node_id: 'greenhouse', state: 'degraded' }] });
      case '/v1/alerts': return Response.json([{ severity: 'warning', title: 'Temperature high', subject: { node_id: 'greenhouse' } }]);
      case '/v1/series': return Response.json([{ at: '2026-11-28T12:00:00Z', value: 91 }]);
      case '/v1/storage/devices': return Response.json([{ health: { verdict: 'ok' } }]);
      case '/v1/system/services': return Response.json({ available: true, services: [
        { installed: true, name: 'Gateway', unit: 'gateway.service', active_state: 'active' },
        { installed: true, name: 'NATS', unit: 'nats.service', active_state: 'failed' },
        { installed: false, name: 'Optional', unit: 'optional.service' },
      ] });
      default: return Response.json({}, { status: 404 });
    }
  }));
});
afterEach(() => vi.unstubAllGlobals());

it('launches registered destinations with concrete IDs, shows every installed app and leaves unavailable apps out of the grid', async () => {
  render(<MemoryRouter><ToastProvider><AppsSpace /></ToastProvider></MemoryRouter>);
  const apps = screen.getByRole('region', { name: 'OneMind apps' });
  const hosted = screen.getByRole('list', { name: 'Self-hosted' });
  expect(within(apps).getByRole('link', { name: /OneMap/ })).toHaveAttribute('href', '/map');
  expect(await within(apps).findByRole('link', { name: /Notes/ })).toHaveAttribute('href', '/apps/notes');
  expect(within(hosted).getByRole('link', { name: /Firefox Installed/ })).toHaveAttribute('href', '/browser/firefox');
  expect(within(apps).getByRole('link', { name: 'Studio' })).toHaveAttribute('href', '/studio');
  expect(within(apps).getByRole('link', { name: 'Terminal' })).toHaveAttribute('href', '/terminal');
  for (const name of ['Photos', 'Jellyfin', 'Vault', 'Wellness']) expect(within(apps).queryByText(name)).toBeNull();
  // WO-115: an installed app without a page of its own used to be missing here. It shows, and leads to its page in OneMind.
  for (const [name, id] of [['Notebook', 'notebook'], ['Nextcloud', 'nextcloud']] as const) {
    const link = within(hosted).getByRole('link', { name: new RegExp(name) });
    expect(link).toHaveAttribute('href', `/installed/${id}`);
    expect(link).toHaveAccessibleDescription(`${name} has no page of its own. It works in the background.`);
  }
  expect(within(apps).getAllByRole('listitem')).toHaveLength(within(apps).getAllByRole('link').length);
  expect(within(hosted).getAllByRole('listitem')).toHaveLength(within(hosted).getAllByRole('link').length);
  expect(within(hosted).queryByText('Jellyfin')).toBeNull();
  expect(within(apps).queryByRole('link', { name: 'Apps' })).toBeNull();
  expect(SCREENS.find(screen => screen.id === 'apps')?.path).toBe('/spaces-apps');
  expect(toRoute('/apps')).toBe('/market');
});

it('leaves a recent app in its family, sorted by use, with one tile per destination', async () => {
  const recents = personList('fixture', 'apps.recent', 6);
  const initial = recents.load();
  recents.save([]);
  rememberCatalogueOpen('fixture', '/apps/notes');
  rememberCatalogueOpen('fixture', '/files');
  try {
    render(<MemoryRouter><ToastProvider><AppsSpace /></ToastProvider></MemoryRouter>);
    const recent = screen.getByRole('region', { name: 'Recently used' });
    const everyday = screen.getByRole('region', { name: 'Everyday' });
    await within(everyday).findByRole('link', { name: 'Notes' });
    expect(within(recent).getAllByRole('link').map(link => link.textContent)).toEqual(['Files', 'Notes']);
    expect(within(everyday).getAllByRole('link').slice(0, 2).map(link => link.textContent)).toEqual(['Files', 'Notes']);
    expect(within(everyday).getAllByRole('link', { name: 'Files' })).toHaveLength(1);
    expect(within(screen.getByRole('region', { name: 'OneMind apps' })).getAllByRole('link', { name: 'OneMap' })).toHaveLength(1);
  } finally {
    recents.save(initial);
  }
});

it('starts the selected browser app through its own signed-in window', async () => {
  render(<MemoryRouter initialEntries={['/spaces-apps']}><ToastProvider><Routes>
    <Route path="/spaces-apps" element={<AppsSpace />} />
    <Route path="/browser/:appId" element={<BrowserWindow />} />
  </Routes></ToastProvider></MemoryRouter>);
  fireEvent.click(screen.getByRole('link', { name: /Firefox Installed/ }));
  expect(await screen.findByTitle('Firefox, your profile')).toHaveAttribute('src', 'https://firefox.hub.test/');
  expect(browserApi.openAppSession).toHaveBeenCalledOnce();
  expect(browserApi.openBrowser).toHaveBeenCalledWith('firefox');
  expect(browserApi.openAppSession.mock.invocationCallOrder[0]!).toBeLessThan(browserApi.openBrowser.mock.invocationCallOrder[0]!);
});

it('keeps permitted records apps and excludes owner and Pro tools for a viewer', async () => {
  state.role = 'guest';
  render(<MemoryRouter><ToastProvider><AppsSpace /></ToastProvider></MemoryRouter>);
  expect(await screen.findByRole('link', { name: 'Notes' })).toHaveAttribute('href', '/apps/notes');
  expect(screen.queryByText('Terminal')).toBeNull();
  expect(screen.queryByText('Studio')).toBeNull();
});

it('shows measurements and actual disk and service states, highlighting a reported problem', async () => {
  render(<MemoryRouter><HealthSpace /></MemoryRouter>);
  const home = await screen.findByRole('row', { name: /Home hub/ });
  for (const [name, value] of [['CPU', '23%'], ['Memory', '50%'], ['Disk', '42%']]) {
    expect(within(home).getByRole('meter', { name })).toHaveAttribute('aria-valuetext', value);
  }
  expect(home).toHaveTextContent('49 °C');
  expect(await within(home).findByText('SMART ok')).toBeVisible();
  expect(home).toHaveTextContent('Storage protected');
  expect(home).not.toHaveClass('dsk-health-problem');
  const problem = await screen.findByRole('row', { name: /Greenhouse Temperature high Last report/ });
  expect(problem).toHaveClass('dsk-health-problem');
  expect(await within(problem).findByText('91 °C')).toBeVisible();
  expect(problem).toHaveTextContent('Last measured');
  expect(problem).toHaveTextContent('SMART not reported');
  expect(problem).toHaveTextContent('Storage degraded');
  expect(state.calls).toContain('/v1/series?node_id=greenhouse&metric=temp_c&window_s=3600&points=60');
  const services = screen.getByRole('region', { name: 'Services' });
  expect((await within(services).findByText('NATS')).closest('li')).toHaveTextContent('failed');
  expect(within(services).queryByText('Optional')).toBeNull();
});

it('does not poll health in default or demo modes', () => {
  state.enabled = false;
  const view = render(<MemoryRouter><HealthSpace /></MemoryRouter>);
  expect(screen.getByRole('link', { name: /Turn on the Spaces desktop/ })).toHaveAttribute('href', '/settings/desktop');
  state.enabled = true;
  state.mock = true;
  view.rerender(<MemoryRouter><HealthSpace /></MemoryRouter>);
  expect(screen.getByRole('status')).toHaveTextContent('Connect to a real hub');
  expect(fetch).not.toHaveBeenCalled();
});

it('keeps the self-hosted source available when the OneMind inventory cannot be read', async () => {
  state.failBuiltins = true;
  render(<MemoryRouter><ToastProvider><AppsSpace /></ToastProvider></MemoryRouter>);
  expect(await screen.findByText('Some OneMind apps could not be loaded.')).toBeVisible();
  const sources = within(screen.getByRole('navigation', { name: 'App sources' }));
  fireEvent.click(sources.getByRole('button', { name: 'Self-hosted' }));
  const apps = within(screen.getByRole('list', { name: 'Self-hosted' }));
  expect(apps.getByRole('link', { name: /Nextcloud/ })).toHaveAttribute('href', '/installed/nextcloud');
  fireEvent.change(screen.getByRole('searchbox', { name: 'Search apps' }), { target: { value: 'firefox' } });
  expect(apps.getByRole('link', { name: /Firefox/ })).toHaveAttribute('href', '/browser/firefox');
  expect(apps.queryByRole('link', { name: /Nextcloud/ })).toBeNull();
});

it('shows available signed apps without a colour entry in Apps and the panel picker', async () => {
  state.role = 'guest';
  render(<MemoryRouter><ToastProvider><AppsSpace /></ToastProvider></MemoryRouter>);
  const apps = within(screen.getByRole('region', { name: 'OneMind apps' }));
  const everyday = within(apps.getByRole('region', { name: 'Everyday' }));
  const records = await everyday.findByRole('link', { name: 'Example records' });
  expect(records).toHaveAttribute('href', '/apps/sample-records');
  expect(records.querySelector('[data-hue="other"] svg')).toBeInTheDocument();
  for (const name of ['Denied example', 'Disabled example', 'Unavailable example']) {
    expect(apps.queryByRole('link', { name })).toBeNull();
  }

  const pick = vi.fn();
  render(<MemoryRouter><ChoosePanel space={{ id: 'sample', name: 'Sample', place_id: null, kind: 'panels',
    layout: 'one', split: 0.5, wallpaper: 'default', slots: [] }} pick={pick} close={() => {}} /></MemoryRouter>);
  const picker = within(await screen.findByRole('dialog', { name: 'Choose a panel' }));
  fireEvent.change(picker.getByRole('searchbox'), { target: { value: 'example' } });
  const option = await picker.findByRole('button', { name: 'Example records' });
  expect(option.querySelector('[data-hue="other"] svg')).toBeInTheDocument();
  for (const name of ['Denied example', 'Disabled example', 'Unavailable example']) {
    expect(picker.queryByRole('button', { name })).toBeNull();
  }
  fireEvent.click(option);
  expect(pick).toHaveBeenCalledWith('sample-records');
});
