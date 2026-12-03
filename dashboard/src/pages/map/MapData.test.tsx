// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MapScreen } from './MapScreen';
import { streetStyle, tileSchemaOf, vectorLayerIds } from './StreetMap';

const state = vi.hoisted(() => ({
  packs: { packs: [] as unknown[], free_bytes: 5_000_000_000 as number | null },
  regions: { state: 'not_configured', regions: [] } as Record<string, unknown>,
  imports: { folder: '.incoming', files: [] } as Record<string, unknown> | 403,
  actions: [] as Record<string, unknown>[],
  calls: [] as { method: string; path: string; body: Record<string, unknown> }[],
}));
vi.mock('../../shell/Shell', () => ({ useShell: () => ({ view: 'pro' }) }));
vi.mock('../../session', () => ({
  useSignedIn: () => ({ token: 'fixture', mock: false, api: { machines: async () => [] } }),
  useSession: () => ({ signOut: vi.fn() }),
}));
vi.mock('../../data/hub', () => ({
  useHub: () => ({ now: Date.parse('2026-12-02T12:00:00Z'), nodes: { data: [], error: undefined }, instance: { data: { name: 'Home', version: '1', hub_node_id: 'hub' } }, nodeStatus: () => 'online' }),
}));

const SHA = 'a'.repeat(64);
const ready = {
  state: 'ready', url: 'https://maps.example.test/regions.json', key_sha256: 'b'.repeat(64),
  regions: [{ id: 'us-east', region: 'Eastern United States', bytes: 980_000_000, sha256: SHA, installed: false }],
};
let polled = 0;

beforeEach(() => {
  state.packs = { packs: [], free_bytes: 5_000_000_000 };
  state.regions = { state: 'not_configured', regions: [] };
  state.imports = { folder: '.incoming', files: [] };
  state.actions = []; state.calls = []; polled = 0;
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const u = new URL(url);
    const method = init?.method ?? 'GET';
    state.calls.push({ method, path: u.pathname, body: init?.body ? JSON.parse(String(init.body)) : {} });
    if (u.pathname === '/v1/instance') return Response.json({ name: 'Home', version: '1', hub_node_id: 'hub' });
    if (u.pathname === '/v1/sites') return Response.json([]);
    if (u.pathname === '/v1/map/packs') return Response.json(state.packs);
    if (u.pathname === '/v1/map/regions') return Response.json(state.regions);
    if (u.pathname === '/v1/map/imports') return state.imports === 403 ? Response.json({ error: 'permission_denied', message: 'owner only' }, { status: 403 }) : Response.json(state.imports);
    if (u.pathname === '/v1/events') return new Response(new ReadableStream({ start() {} }), { headers: { 'content-type': 'text/event-stream' } });
    if (u.pathname === '/v1/actions' && method === 'POST') return Response.json({ id: 'act-1', state: 'awaiting_approval' }, { status: 201 });
    if (u.pathname === '/v1/actions/act-1') return Response.json(state.actions[Math.min(polled++, state.actions.length - 1)]);
    return Response.json({ error: 'not_found', message: 'nope' }, { status: 404 });
  }));
});
afterEach(() => vi.unstubAllGlobals());

const show = () => render(<MemoryRouter><MapScreen /></MemoryRouter>);
const posted = () => state.calls.filter((c) => c.method === 'POST' && c.path === '/v1/actions').map((c) => c.body);

describe('Map data', () => {
  it('says what is missing on a fresh box and how to fix it, instead of a blank map', async () => {
    show();
    const panel = within(await screen.findByRole('region', { name: 'Map data' }));
    expect(await panel.findByText(/No map pack is installed yet/)).toBeVisible();
    expect(await panel.findByText(/has no map catalogue yet/)).toBeVisible();
    expect(await panel.findByText(/No file is waiting in the .incoming folder/)).toBeVisible();
    expect(screen.getByText(/No offline map packs are installed. Open Map data/)).toBeVisible();
    expect(panel.queryByRole('button', { name: /Add region/ })).toBeNull();
  });

  it('files the catalogue address and key as a request, and never ships a key', async () => {
    state.actions = [{ id: 'act-1', state: 'awaiting_approval' }];
    const u = userEvent.setup();
    show();
    const panel = within(await screen.findByRole('region', { name: 'Map data' }));
    const send = await panel.findByRole('button', { name: 'File the request' });
    expect(send).toBeDisabled();
    await u.type(panel.getByLabelText(/Catalogue address/), 'https://maps.example.test/regions.json');
    await u.type(panel.getByLabelText(/Public key that signs it/), '-----BEGIN PUBLIC KEY-----{enter}abc');
    await u.click(send);
    await waitFor(() => expect(posted()).toHaveLength(1));
    expect(posted()[0]).toMatchObject({ type: 'map.catalogue.set', params: { url: 'https://maps.example.test/regions.json', public_key: expect.stringContaining('BEGIN PUBLIC KEY') } });
    expect(await panel.findByText(/Waiting for an owner to approve it/)).toBeVisible();
  });

  it('adds a region with the signed size, then follows the action from approval to done', async () => {
    state.regions = ready;
    state.actions = [
      { id: 'act-1', state: 'awaiting_approval' },
      { id: 'act-1', state: 'running', progress: { step: 'Downloading map region', pct: 40 } },
      { id: 'act-1', state: 'succeeded', result: { outcome: 'succeeded', message: 'Map pack installed' } },
    ];
    const u = userEvent.setup();
    show();
    const panel = within(await screen.findByRole('region', { name: 'Map data' }));
    await u.click(await panel.findByRole('button', { name: 'Add region Eastern United States' }));
    expect(posted()[0]).toMatchObject({ type: 'map.pack.add', params: { region_id: 'us-east', expected_bytes: 980_000_000, expected_sha256: SHA } });
    expect(await panel.findByRole('link', { name: 'Review in Approvals' })).toHaveAttribute('href', '/approvals');
    expect(await panel.findByText(/Downloading map region/, {}, { timeout: 5000 })).toBeVisible();
    expect(panel.getByRole('progressbar', { name: /progress/ })).toHaveAttribute('value', '40');
    expect(await panel.findByText(/Map pack installed/, {}, { timeout: 5000 })).toBeVisible();
    const before = state.calls.filter((c) => c.path === '/v1/map/packs').length;
    await waitFor(() => expect(state.calls.filter((c) => c.path === '/v1/map/packs').length).toBeGreaterThan(1), { timeout: 3000 });
    expect(before).toBeGreaterThan(0);
  }, 20_000);

  it('lists installed packs with size and origin, and does not offer an installed region again', async () => {
    state.packs = { packs: [{ id: 'planet', region: 'World', bytes: 75_000_000_000, sha256: SHA, installed_at: '2026-12-01T00:00:00Z', source: 'import' }], free_bytes: 5_000_000_000 };
    state.regions = { ...ready, regions: [{ ...ready.regions[0]!, installed: true }] };
    const u = userEvent.setup();
    show();
    await u.click(await screen.findByRole('button', { name: 'Map data' }));
    const panel = within(await screen.findByRole('region', { name: 'Map data' }));
    expect(await panel.findByText(/75 GB · your own file/)).toBeVisible();
    expect(await panel.findByText('installed')).toBeVisible();
    expect(panel.queryByRole('button', { name: /Add region/ })).toBeNull();
    await u.click(panel.getByRole('button', { name: 'Refresh' }));
    await waitFor(() => expect(posted()[0]).toMatchObject({ type: 'map.catalogue.set', params: {} }));
  });

  it('imports a checked map file by name and explains one it cannot take', async () => {
    state.imports = { folder: '.incoming', files: [
      { name: 'planet.pmtiles', bytes: 75_000_000_000, format: 'pmtiles', ok: true },
      { name: 'planet.mbtiles', bytes: 80_000_000_000, format: 'mbtiles', ok: false, problem: 'convert it to PMTiles first' },
    ] };
    const u = userEvent.setup();
    show();
    const panel = within(await screen.findByRole('region', { name: 'Map data' }));
    expect(await panel.findByText(/Cannot import: convert it to PMTiles first/)).toBeVisible();
    expect(panel.queryByRole('button', { name: 'Import planet.mbtiles' })).toBeNull();
    await u.click(panel.getByRole('button', { name: 'Import planet.pmtiles' }));
    await waitFor(() => expect(posted()).toHaveLength(1));
    expect(posted()[0]).toMatchObject({ type: 'map.pack.import', params: { file: 'planet.pmtiles' } });
  });

  it('tells a non-owner that only an owner imports, without hiding the rest', async () => {
    state.imports = 403;
    show();
    const panel = within(await screen.findByRole('region', { name: 'Map data' }));
    expect(await panel.findByText('Only an owner can import map files.')).toBeVisible();
  });
});

describe('street map schema', () => {
  it('reads the layer vocabulary from the pack metadata and picks the style', () => {
    expect(vectorLayerIds({ vector_layers: [{ id: 'water' }, { id: 'transportation' }, { x: 1 }] })).toEqual(['water', 'transportation']);
    expect(vectorLayerIds({})).toBeUndefined();
    expect(tileSchemaOf(['water', 'roads', 'buildings'])).toBe('protomaps');
    expect(tileSchemaOf(['water', 'transportation', 'building', 'place'])).toBe('openmaptiles');
    expect(tileSchemaOf(undefined)).toBe('protomaps');
    expect(tileSchemaOf(['contours'])).toBeUndefined();
  });

  it('draws OpenMapTiles layers with the required credit, and Protomaps layers as before', () => {
    const omt = streetStyle('k', 'openmaptiles');
    expect(omt.layers.map((l) => ('source-layer' in l ? l['source-layer'] : l.id))).toEqual(['ground', 'water', 'building', 'transportation', 'place']);
    expect((omt.sources.streets as { attribution: string }).attribution).toContain('© OpenMapTiles');
    expect((omt.sources.streets as { attribution: string }).attribution).toContain('© OpenStreetMap contributors');
    const pm = streetStyle('k');
    expect(pm.layers.map((l) => ('source-layer' in l ? l['source-layer'] : l.id))).toEqual(['ground', 'water', 'buildings', 'roads', 'places']);
    expect((pm.sources.streets as { attribution: string }).attribution).not.toContain('OpenMapTiles');
  });
});
