// SPDX-License-Identifier: Apache-2.0
import { render, screen, within } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { panelScreen } from '../../shell/spaces/model';
import { navItems } from '../registry';

vi.mock('../../session', () => ({
  useSignedIn: () => ({ token: 'fixture', mock: false }),
  useSession: () => ({ signOut: vi.fn() }),
}));

function serveHub({ restricted = false, readings = true } = {}) {
  const now = new Date().toISOString();
  const old = new Date(Date.now() - 600_000).toISOString();
  const site = {
    id: 'home', name: 'Home', floors: [{ id: 'ground', name: 'Ground floor' }],
    areas: [{ id: 'kitchen', name: 'Kitchen', floor_id: 'ground' }],
  };
  const device = { id: 'thermometer', name: 'Wall sensor', type: 'sensor', integration_id: 'sensor-bridge', health: 'offline', battery: 0, updated_at: old };
  const asset = (id: string, field: string, datapoint: object, asset_class = 'sensor') => ({
    type: 'asset.value', subject: { asset_class, asset_id: id, field }, data: { snapshot: true, datapoint },
  });
  const place = (kind: string) => ({ source: { kind, id: 'geo' }, pose: { frame: 'home', x: 1, y: 2 }, value: { area_id: 'kitchen' } });
  const samples = [
    asset(device.id, 'state', place('gateway')),
    asset('portable', 'state', place('bridge')),
    asset(device.id, 'temperature', { time: old, quality: 'live', source: { kind: 'bridge', id: 'sensor-bridge' }, value: 19.5, unit: 'Cel' }),
    asset(device.id, 'humidity', { time: now, quality: 'live', source: { kind: 'bridge', id: 'another-integration' }, value: 71, unit: '%' }),
    asset(device.id, 'light', { time: now, quality: 'simulated', source: { kind: 'bridge', id: 'sensor-bridge' }, value: 'on' }),
    { type: 'stream.snapshot', data: { state: 'ready', count: 5 } },
  ];
  const fetch = vi.fn(async (url: string, init?: RequestInit) => {
    expect(init?.method ?? 'GET').toBe('GET');
    const path = new URL(url).pathname;
    if (path === '/v1/sites') return Response.json([site]);
    if (path === '/v1/integration-devices' && !restricted) return Response.json([
      device, { ...device, id: 'portable', name: 'Portable sensor', health: 'ok' },
      { ...device, id: 'simulator', name: 'Demo device', simulated: true },
    ]);
    if (path === '/v1/events' && readings) {
      const body = new ReadableStream<Uint8Array>({
        start(controller) {
          const events = samples.map(event => `data: ${JSON.stringify(event)}\n\n`).join('');
          controller.enqueue(new TextEncoder().encode(events));
          init?.signal?.addEventListener('abort', () => controller.close(), { once: true });
        },
      });
      return new Response(body, { headers: { 'content-type': 'text/event-stream' } });
    }
    return Response.json({ error: 'permission_denied', message: 'Not permitted' }, { status: 403 });
  });
  vi.stubGlobal('fetch', fetch);
  return fetch;
}

async function openRooms() {
  expect(navItems(0)).toContainEqual(expect.objectContaining({ id: 'rooms', href: '/rooms' }));
  const entry = panelScreen('rooms');
  expect(entry?.path).toBe('/rooms');
  const { default: Rooms } = await entry!.load();
  render(<Rooms />);
}

afterEach(() => vi.unstubAllGlobals());

it('uses surveyed room assignments, reports stale readings and retains unassigned devices', async () => {
  serveHub();
  await openRooms();
  expect(await screen.findByText(/Temperature 19.5 °C · reported 10 min ago · Stale/)).toBeVisible();
  const kitchen = within(screen.getByRole('heading', { name: 'Kitchen' }).closest('section')!);
  expect(kitchen.getByText('Wall sensor')).toBeVisible();
  expect(kitchen.getByText('Ground floor')).toBeVisible();
  expect(kitchen.getByText(/Offline · Battery 0%/)).toBeVisible();
  expect(screen.getByRole('heading', { name: 'Unassigned devices' })).toBeVisible();
  expect(screen.getByText('Portable sensor')).toBeVisible();
  expect(kitchen.queryByText('Portable sensor')).toBeNull();
  expect(screen.queryByText(/Humidity|Light on|Demo device/)).toBeNull();
});

it('does not open the asset feed when the account cannot read devices', async () => {
  const fetch = serveHub({ restricted: true });
  await openRooms();
  expect(await screen.findByText('Your account is not allowed to see this.')).toHaveAttribute('role', 'status');
  expect(screen.queryByText('Wall sensor')).toBeNull();
  expect(fetch.mock.calls.some(([url]) => new URL(url).pathname === '/v1/events')).toBe(false);
});

it('keeps joined-device status visible when room assignments and readings are unavailable', async () => {
  serveHub({ readings: false });
  await openRooms();
  expect(await screen.findByText('Room assignments and readings are unavailable.')).toBeVisible();
  expect(screen.getByRole('heading', { name: 'Joined devices' })).toBeVisible();
  expect(screen.getByText('Wall sensor')).toBeVisible();
  expect(screen.queryByText(/Temperature|Unassigned devices/)).toBeNull();
});
