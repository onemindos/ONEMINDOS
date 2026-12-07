// SPDX-License-Identifier: Apache-2.0
// Map twin and scenes on the screen: the owner places the box (town found offline, or typed numbers), the Map says it was
// placed by the owner, and a person saves and recalls a scene. Everything goes through the gateway routes; nothing is invented.
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { NodeRecord } from '../../api/types';
import { MapScreen } from './MapScreen';

const NOW = Date.parse('2026-12-06T12:00:00Z');
const state = vi.hoisted(() => ({
  role: 'owner' as 'owner' | 'adult', nodes: [] as unknown[], twin: [] as unknown[], scenes: [] as unknown[],
  calls: [] as { method: string; path: string; body?: unknown }[], places: { state: 'ready', places: [] as unknown[] } as unknown,
  position: undefined as unknown,
}));
vi.mock('../../shell/Shell', () => ({ useShell: () => ({ view: 'pro' }) }));
vi.mock('../../session', () => ({
  useSignedIn: () => ({ token: 'fixture', mock: false, account: { role: state.role }, api: { machines: async () => [], position: state.position ? async () => state.position : undefined } }),
  useSession: () => ({ signOut: vi.fn() }),
}));
vi.mock('../../data/hub', () => ({
  useHub: () => ({ now: NOW, nodes: { data: state.nodes, error: undefined }, instance: { data: { name: 'Home', version: '1', hub_node_id: 'hub' } }, nodeStatus: (n: NodeRecord) => n.status }),
}));

const sse = (events: unknown[]) => events.map((e) => `data: ${JSON.stringify(e)}\n\n`).join('');
beforeEach(() => {
  state.role = 'owner'; state.twin = []; state.scenes = []; state.calls = []; state.position = undefined;
  state.places = { state: 'ready', places: [] };
  state.nodes = [{ node_id: 'hub', hostname: 'hub', role: 'hub', last_seen: new Date(NOW - 5000).toISOString(), status: 'online', cpus: 4, mem_total_mb: 8192 }];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const u = new URL(url);
    const method = init?.method ?? 'GET';
    state.calls.push({ method, path: `${u.pathname}${u.search}`, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    if (u.pathname === '/v1/sites') return Response.json([{ id: 'home', name: 'Home', anchors: [{ x: 0, y: 0, lat: 40.7, lon: -74 }, { x: 100, y: 0, lat: 40.7, lon: -73.9985 }, { x: 0, y: 100, lat: 40.7009, lon: -74 }] }]);
    if (u.pathname === '/v1/integration-devices') return Response.json([]);
    if (u.pathname === '/v1/map/packs') return Response.json({ packs: [], free_bytes: null });
    if (u.pathname === '/v1/map/places') return Response.json(state.places);
    if (u.pathname === '/v1/map/twin') return Response.json({ places: state.twin });
    if (u.pathname.startsWith('/v1/map/twin/places/')) {
      if (method === 'PUT') { const b = JSON.parse(String(init!.body)); state.twin = [{ key: decodeURIComponent(u.pathname.split('/').pop()!), ...b, source: 'owner', set_at: new Date(NOW).toISOString() }]; return Response.json(state.twin[0]); }
      state.twin = []; return new Response(null, { status: 204 });
    }
    if (u.pathname === '/v1/me/map-scenes') {
      if (method === 'PUT') { state.scenes = JSON.parse(String(init!.body)).scenes; }
      return Response.json({ scenes: state.scenes });
    }
    if (u.pathname === '/v1/events') {
      const body = new ReadableStream<Uint8Array>({ start(c) { c.enqueue(new TextEncoder().encode(sse([{ type: 'stream.snapshot', data: { count: 0, state: 'ready' } }]))); init?.signal?.addEventListener('abort', () => { try { c.error(new DOMException('aborted', 'AbortError')); } catch { /* closed */ } }); } });
      return new Response(body, { headers: { 'content-type': 'text/event-stream' } });
    }
    return Response.json({ error: 'not_found', message: 'nope' }, { status: 404 });
  }));
});
afterEach(() => vi.unstubAllGlobals());
const show = () => render(<MemoryRouter><MapScreen /></MemoryRouter>);

describe('place your box', () => {
  it('offers the owner to place the box, finds a town offline, and files the owner\'s word', async () => {
    state.places = { state: 'ready', places: [{ name: 'New York', admin1: 'New York', country: 'US', lat: 40.7128, lon: -74.006, label: 'New York, New York, US' }] };
    show();
    const u = userEvent.setup();
    const callout = within(await screen.findByRole('region', { name: 'Place your box' }));
    await u.click(callout.getByRole('button', { name: 'Place your box…' }));
    const dialog = await screen.findByRole('alertdialog');
    const place = within(dialog).getByRole('button', { name: 'Place your box here' });
    expect(place).toBeDisabled();
    await u.type(within(dialog).getByLabelText('Find a town or city (works offline)'), 'new york');
    await u.click(within(dialog).getByRole('button', { name: 'Search' }));
    await u.click(await within(dialog).findByRole('button', { name: 'New York, New York, US' }));
    expect(within(dialog).getByText(/Ready: 40.71280, -74.00600/)).toBeInTheDocument();
    await u.click(place);
    await waitFor(() => expect(state.calls).toContainEqual({ method: 'PUT', path: '/v1/map/twin/places/box', body: { lat: 40.7128, lon: -74.006 } }));
    await waitFor(() => expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument());
    await waitFor(() => expect(screen.queryByRole('region', { name: 'Place your box' })).not.toBeInTheDocument());
  });

  it('shows the placed box with where its position comes from, and lets the owner move or remove it', async () => {
    state.twin = [{ key: 'box', lat: 40.70005, lon: -73.9999, source: 'owner', set_at: new Date(NOW - 60_000).toISOString() }];
    show();
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'Plan' }));
    await u.click(await screen.findByRole('button', { name: /hub · online/ }));
    const card = within(await screen.findByRole('complementary', { name: 'hub details' }));
    expect(card.getByText('Placed by you, not measured.')).toBeInTheDocument();
    await u.click(card.getByRole('button', { name: 'Move on the map…' }));
    await u.click(await screen.findByRole('button', { name: 'Take it off the map' }));
    await waitFor(() => expect(state.calls).toContainEqual({ method: 'DELETE', path: '/v1/map/twin/places/box', body: undefined }));
  });

  it('types numbers only when they are real degrees', async () => {
    show();
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'Place your box…' }));
    const dialog = await screen.findByRole('alertdialog');
    await u.type(within(dialog).getByLabelText(/Latitude/), '95');
    await u.type(within(dialog).getByLabelText(/Longitude/), '10');
    expect(within(dialog).getByText(/Latitude is between -90 and 90/)).toBeInTheDocument();
    expect(within(dialog).getByRole('button', { name: 'Place your box here' })).toBeDisabled();
    await u.clear(within(dialog).getByLabelText(/Latitude/));
    await u.type(within(dialog).getByLabelText(/Latitude/), '45.5');
    await u.click(within(dialog).getByRole('button', { name: 'Place your box here' }));
    await waitFor(() => expect(state.calls).toContainEqual({ method: 'PUT', path: '/v1/map/twin/places/box', body: { lat: 45.5, lon: 10 } }));
  });

  it('offers no placing to anyone but the owner, and none when the receiver already gives the position', async () => {
    state.role = 'adult';
    const first = show();
    await screen.findByRole('button', { name: 'Plan' });
    expect(screen.queryByRole('button', { name: 'Place your box…' })).not.toBeInTheDocument();
    first.unmount();
    state.role = 'owner';
    state.position = { present: true, receiver: '/dev/ttyACM0', fix: '3d', latitude: 40.70005, longitude: -73.9999, accuracy_m: 4, time: new Date(NOW - 3000).toISOString() };
    show();
    await screen.findByRole('button', { name: 'Plan' });
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Place your box…' })).not.toBeInTheDocument());
  });
});

describe('scenes', () => {
  it('saves the current view as a scene, lists it, and deletes it', async () => {
    show();
    const u = userEvent.setup();
    const section = within(await screen.findByRole('region', { name: 'Scenes' }));
    expect(await section.findByText(/No scenes yet/)).toBeInTheDocument();
    await u.click(await screen.findByRole('button', { name: 'Plan' }));
    await u.type(section.getByLabelText('Save this view as'), 'Garage, plan');
    await u.click(section.getByRole('button', { name: 'Save scene' }));
    await waitFor(() => expect(state.calls.find((c) => c.method === 'PUT' && c.path === '/v1/me/map-scenes')?.body).toEqual({
      scenes: [{ id: 'garage-plan', name: 'Garage, plan', view: 'plan', site_id: 'home', floor_id: null, pack_id: null, hidden_layers: [], states: [], show_sites: true }] }));
    expect(await section.findByRole('button', { name: 'Garage, plan' })).toBeInTheDocument();
    await u.click(section.getByRole('button', { name: 'Delete the scene Garage, plan' }));
    await waitFor(() => expect(state.calls.filter((c) => c.method === 'PUT' && c.path === '/v1/me/map-scenes').pop()?.body).toEqual({ scenes: [] }));
  });

  it('recalls a saved scene: its view, hidden layers and state filters come back', async () => {
    state.scenes = [{ id: 'quiet', name: 'Quiet', view: 'list', site_id: 'home', floor_id: null, pack_id: null, hidden_layers: ['machine'], states: ['live'], show_sites: true }];
    show();
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'Quiet' }));
    expect(screen.getByRole('button', { name: 'List' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('button', { name: /Fresh/ })).toHaveAttribute('aria-pressed', 'true');
  });
});
