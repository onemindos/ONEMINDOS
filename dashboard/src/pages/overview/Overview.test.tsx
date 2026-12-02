// SPDX-License-Identifier: Apache-2.0
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { Overview } from './Overview';

const state = vi.hoisted(() => ({
  enabled: true,
  mock: false,
  unavailable: false,
  briefing: false,
  briefOff: false,
  homePut: undefined as unknown,
  openPalette: vi.fn(),
  signOut: vi.fn(),
  paths: [] as string[],
}));
vi.mock('../../shell/spacesPreview', () => ({ useSpacesPreview: () => ({ enabled: state.enabled }) }));
vi.mock('../../shell/Shell', () => ({ useShell: () => ({ openPalette: state.openPalette }) }));
vi.mock('../../session', () => ({
  useSignedIn: () => ({ token: 'fixture', mock: state.mock, api: {} }),
  useSession: () => ({ signOut: state.signOut }),
}));
vi.mock('../../data/hub', () => ({ useHub: () => ({
  now: Date.parse(NOW),
  instance: { data: { hub_node_id: 'hub' } },
  nodes: { data: [{ node_id: 'hub', hostname: 'Home hub', status: 'online', last_seen: NOW }] },
  actions: { data: [] },
  actionList: [{ state: 'awaiting_approval' }, { state: 'denied' }],
  nodeStatus: () => 'online',
}) }));
vi.mock('../../shell/wm/ScreenRoutes', () => ({ routeFor: () => undefined }));

const anchor = (lat: number, lon: number) => [{ lat, lon, x: 0, y: 0 }];
const NOW = '2026-11-28T12:00:00Z';

beforeEach(() => {
  Object.assign(state, { enabled: true, mock: false, unavailable: false, briefing: false, briefOff: false, homePut: undefined, paths: [] });
  state.openPalette.mockClear();
  vi.stubGlobal('fetch', vi.fn(async (input: string, init?: RequestInit) => {
    const url = new URL(input);
    state.paths.push(url.pathname + url.search);
    if (state.unavailable && url.pathname === '/v1/agents') {
      return Response.json({ error: 'permission_denied' }, { status: 403 });
    }
    if (url.pathname === '/v1/me/home' && state.briefOff) {
      if (init?.method === 'PUT') { state.homePut = JSON.parse(String(init.body)); return Response.json(state.homePut, { headers: { etag: '"h2"' } }); }
      return Response.json({ version: 3, seen: { whats_new: null, welcome_tips_closed: ['overview-brief'] } }, { headers: { etag: '"h1"' } });
    }
    if (url.pathname === '/v1/legacy/briefing' && state.briefing) {
      return Response.json({ text: 'Good evening. 1 alert · 1 approval.' });
    }
    if (url.pathname === '/v1/sites') return Response.json([
      { id: 'home', name: 'Home', anchors: anchor(1, 2), floors: [], areas: [] },
      { id: 'shed', name: 'Workshop', anchors: anchor(2, 3), floors: [], areas: [] },
    ]);
    if (url.pathname === '/v1/map/packs') return Response.json({ packs: [], free_bytes: null });
    if (url.pathname === '/v1/events') {
      const body = new ReadableStream<Uint8Array>({ start(controller) {
        controller.enqueue(new TextEncoder().encode('data: {"type":"stream.snapshot","data":{"count":0,"state":"ready"}}\n\n'));
        init?.signal?.addEventListener('abort', () => controller.close(), { once: true });
      } });
      return new Response(body, { headers: { 'content-type': 'text/event-stream' } });
    }
    if (url.pathname === '/v1/agents') return Response.json([{ id: 'planner', pending_approvals: 3, cancelled: false }]);
    if (url.pathname === '/v1/alerts') return Response.json([{ id: 'a1', title: 'Disk pressure', subject: { site_id: 'home' } }]);
    if (url.pathname === '/v1/audit/verify') return Response.json({ head: { seq: 17 } });
    if (url.pathname === '/v1/audit/events') return Response.json([
      { seq: 16, event: 'action.requested', ts: NOW },
      { seq: 17, event: 'action.approved', ts: NOW },
    ]);
    return Response.json({}, { status: 404 });
  }));
});
afterEach(() => vi.unstubAllGlobals());

function show() {
  return render(<MemoryRouter initialEntries={['/overview']}>
    <Routes>
      <Route path="/" element={<h1>Home desktop</h1>} />
      <Route path="/overview" element={<Overview />} />
      <Route path="/map" element={<h1>Map route</h1>} />
    </Routes>
  </MemoryRouter>);
}

it('shows live gateway alerts, approvals, places, nodes, agent queue and newest audit events', async () => {
  const user = userEvent.setup();
  show();
  expect(screen.getByRole('heading', { name: 'This is your OneMind' })).toBeVisible();
  expect(await screen.findByText('1 open alert · 1 approval waiting')).toBeVisible();
  const map = screen.getByRole('region', { name: 'OneMap' });
  expect(await within(map).findByRole('region', { name: 'Plan of Home' })).toBeVisible();
  expect(within(map).getByRole('link', { name: 'Open full map' })).toHaveAttribute('href', '/map?site=home');
  expect(within(map).getByRole('button', { name: /Home hub · online/ })).toBeVisible();
  await user.selectOptions(within(map).getByRole('combobox', { name: 'Place' }), 'shed');
  expect(within(map).getByRole('region', { name: 'Plan of Workshop' })).toBeVisible();
  expect(within(map).getByRole('link', { name: 'Open full map' })).toHaveAttribute('href', '/map?site=shed');
  expect(state.paths.filter(path => path === '/v1/sites')).toHaveLength(1);
  const places = screen.getByRole('region', { name: 'Places' });
  expect(within(places).getAllByRole('link')).toHaveLength(2);
  expect(within(places).getByRole('link', { name: 'Home 1 open alert' })).toBeVisible();
  expect(within(places).getByRole('link', { name: 'Workshop Health not connected yet' })).toBeVisible();
  const agents = screen.getByRole('region', { name: 'AI is working on' });
  expect(await within(agents).findByText('planner')).toBeVisible();
  expect(within(agents).getByText('3 approvals waiting')).toBeVisible();
  const feed = screen.getByRole('region', { name: 'Feed' });
  expect((await within(feed).findAllByRole('listitem')).map(el => el.textContent)).toEqual([
    expect.stringContaining('action.approved'), expect.stringContaining('action.requested'),
  ]);
  expect(state.paths).toContain('/v1/audit/events?after_seq=11&limit=6');

  await user.click(screen.getByRole('button', { name: 'Ask' }));
  expect(state.openPalette).toHaveBeenCalledOnce();
  await user.click(screen.getByRole('button', { name: 'Needs you · 2' }));
  const drawer = screen.getByRole('dialog', { name: 'Needs you' });
  expect(within(drawer).getByText('Disk pressure')).toBeVisible();
  expect(within(drawer).getByText('1 approval waiting.')).toBeVisible();
  await user.keyboard('{Escape}');

  await user.click(within(places).getByRole('link', { name: /Workshop/ }));
  expect(screen.getByRole('heading', { name: 'Map route' })).toBeVisible();
});

it('redirects a deep link when preview is off and keeps demo values out of the live screen', () => {
  state.enabled = false;
  const off = show();
  expect(screen.getByRole('heading', { name: 'Home desktop' })).toBeVisible();
  off.unmount();
  state.enabled = true;
  state.mock = true;
  show();
  expect(screen.getByRole('status')).toHaveTextContent('Connect to a real hub');
  expect(state.paths).toEqual([]);
});

it('reports a permission denial without inventing an agent state', async () => {
  state.unavailable = true;
  show();
  const agents = screen.getByRole('region', { name: 'AI is working on' });
  expect(await within(agents).findByText('Unavailable for this account.')).toBeVisible();
  expect(within(agents).queryByRole('listitem')).toBeNull();
});


it('uses the authenticated Legacy briefing when the gateway can produce it', async () => {
  state.briefing = true;
  show();
  expect(await screen.findByText('Good evening. 1 alert · 1 approval.')).toBeVisible();
  expect(state.paths.some(path => path.startsWith('/v1/legacy/briefing?timezone='))).toBe(true);
});

it('the brief turned off in the first run shows the plain counts, and one tap turns it back on', async () => {
  state.briefing = true;
  state.briefOff = true;
  const user = userEvent.setup();
  show();
  expect(await screen.findByText(/The brief is off/)).toBeVisible();
  expect(screen.getByText('1 open alert · 1 approval waiting')).toBeVisible();
  expect(screen.queryByText('Good evening. 1 alert · 1 approval.')).toBeNull();
  await user.click(screen.getByRole('button', { name: 'Turn the brief on' }));
  await vi.waitFor(() => expect(state.homePut).toMatchObject({ seen: { welcome_tips_closed: [] } }));
});
