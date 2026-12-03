// SPDX-License-Identifier: Apache-2.0
import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { SCREENS } from '../../screens/registry';
import { toRoute } from '../../shell/routes';
import { AppsSpace } from './Apps';
import { HealthSpace } from './Health';

const state = vi.hoisted(() => ({ enabled: true, mock: false, role: 'owner', calls: [] as string[], signOut: vi.fn() }));
vi.mock('../../shell/spacesDesktop', () => ({ useSpacesDesktop: () => ({ enabled: state.enabled }) }));
vi.mock('../../shell/Shell', () => ({ useShell: () => ({ role: state.role, view: 'pro' }) }));
vi.mock('../../session', () => ({
  useSignedIn: () => ({ token: 'fixture', mock: state.mock }),
  useSession: () => ({ signOut: state.signOut }),
}));
vi.mock('../../data/hub', () => ({ useHub: () => ({
  instance: { data: { hub_node_id: 'hub' } }, apps: { data: [{ id: 'notebook', installed: true, icon: null }] },
}) }));

beforeEach(() => {
  Object.assign(state, { enabled: true, mock: false, role: 'owner', calls: [] });
  vi.stubGlobal('fetch', vi.fn(async (raw: string) => {
    const url = new URL(raw);
    state.calls.push(url.pathname + url.search);
    switch (url.pathname) {
      case '/v1/system-apps': return Response.json([
        { id: 'photos', name: 'Photos', kind: 'native', disable: 'allowed', enabled: false, can_disable: true },
        { id: 'notebook', name: 'Notebook', kind: 'container', disable: 'allowed', enabled: true, can_disable: true, status: 'installed' },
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

it('launches real routes, adds signed built-ins, and gives unavailable apps no link', async () => {
  render(<MemoryRouter><AppsSpace /></MemoryRouter>);
  const apps = screen.getByRole('list', { name: 'OneMind apps' });
  expect(within(apps).getByRole('link', { name: /OneMap/ })).toHaveAttribute('href', '/map');
  expect(await within(apps).findByRole('link', { name: /Notebook installed/ })).toHaveAttribute('href', '/installed/notebook');
  expect(within(apps).getByText('Photos').closest('li')).toHaveTextContent('Off');
  expect(within(apps).queryByRole('link', { name: /Photos/ })).toBeNull();
  // Studio's screen is registered now (hidden, Pro), so its tile launches it; Wellness has no screen yet and stays a plain tile.
  expect(within(apps).getByRole('link', { name: /Studio/ })).toHaveAttribute('href', '/studio');
  expect(within(apps).getByText('Wellness').closest('li')).toHaveTextContent('Not connected yet');
  expect(within(apps).queryByRole('link', { name: /Wellness/ })).toBeNull();
  expect(SCREENS.find(screen => screen.id === 'apps')?.path).toBe('/spaces-apps');
  expect(toRoute('/apps')).toBe('/market');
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
