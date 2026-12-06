// SPDX-License-Identifier: Apache-2.0
// The map is never a faint stand-in: when the tiles of the pack in use cannot be read (even the built-in world),
// the screen says so with an "Add map data" action and Try again. The real StreetMap needs WebGL, so it is
// replaced here by one that fails at once, as the real one does when a tile read errors.
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import type { ReactNode } from 'react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { MapScreen } from './MapScreen';

const mounts = vi.hoisted(() => ({ count: 0 }));
vi.mock('./StreetMap', () => ({
  default: ({ unavailable }: { unavailable?: ReactNode }) => { mounts.count += 1; return <>{unavailable}</>; },
}));
vi.mock('../../shell/Shell', () => ({ useShell: () => ({ view: 'pro' }) }));
vi.mock('../../session', () => ({
  useSignedIn: () => ({ token: 'fixture', mock: false, api: { machines: async () => [] } }),
  useSession: () => ({ signOut: vi.fn() }),
}));
vi.mock('../../data/hub', () => ({
  useHub: () => ({ now: Date.parse('2026-12-06T12:00:00Z'), nodes: { data: [], error: undefined }, instance: { data: { name: 'Home', version: '1', hub_node_id: 'hub' } }, nodeStatus: () => 'online' }),
}));

const builtin = { id: 'world-overview', region: 'World overview (zoom 0-6)', bytes: 44_759_579, sha256: 'd'.repeat(64),
  installed_at: '2026-08-11T04:00:00Z', source: 'builtin' };

beforeEach(() => {
  mounts.count = 0;
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const p = new URL(url).pathname;
    if (p === '/v1/map/packs') return Response.json({ packs: [builtin], free_bytes: null });
    if (p === '/v1/map/regions') return Response.json({ state: 'not_configured', regions: [] });
    if (p === '/v1/map/imports') return Response.json({ folder: '.incoming', files: [] });
    if (p === '/v1/sites') return Response.json([]);
    if (p === '/v1/events') return new Response('', { headers: { 'content-type': 'text/event-stream' } });
    return Response.json([]);
  }));
});
afterEach(() => vi.unstubAllGlobals());

it('shows an intentional "could not load" state with Add map data and Try again, not a stand-in', async () => {
  const user = userEvent.setup();
  render(<MemoryRouter><MapScreen /></MemoryRouter>);
  const card = (await screen.findByText('The map could not load')).closest('.om-empty') as HTMLElement;
  expect(card).toHaveTextContent('World overview (zoom 0-6)');
  expect(screen.queryByText('Draw your first place')).toBeNull();
  expect(screen.queryByRole('region', { name: 'Map data' })).toBeNull();
  await user.click(within(card).getByRole('button', { name: 'Add map data' }));
  expect(screen.getByRole('region', { name: 'Map data' })).toBeVisible();
  const before = mounts.count;
  await user.click(within(card).getByRole('button', { name: 'Try again' }));
  expect(mounts.count).toBeGreaterThan(before);
});

it('opens Map data straight away from the setup link /map?data=1', async () => {
  render(<MemoryRouter initialEntries={['/map?data=1']}><MapScreen /></MemoryRouter>);
  expect(await screen.findByRole('region', { name: 'Map data' })).toBeVisible();
});
