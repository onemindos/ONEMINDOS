// SPDX-License-Identifier: Apache-2.0
import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import type { ReactNode } from 'react';
import { ToastProvider } from '@onemind/ui';
import { HttpApi } from '../../api/client';
import { HubProvider, useHub } from '../../data/hub';
import { steadyNow } from '../../lib/steadyClock';
import { BarProvider } from '../../shell/bar/barItem';
import { NotificationItem } from '../../shell/bar/NotificationItem';
import { NeedsYouProvider } from '../../shell/NeedsYou';
import { Alerts } from '../Alerts';
import { Overview } from './Overview';

const state = vi.hoisted(() => ({
  enabled: true,
  mock: false,
  unavailable: false,
  alertsUnavailable: false,
  approvalsRefused: false,
  useHttp: false,
  noAttention: false,
  approvalsReadAt: undefined as { steady: number; wall: number } | undefined,
  placeDataUnavailable: false,
  offlineMap: false,
  spacesRoute: false,
  briefing: false,
  briefOff: false,
  homePut: undefined as unknown,
  openPalette: vi.fn(),
  signOut: vi.fn(),
  paths: [] as string[],
}));
vi.mock('../../shell/spacesDesktop', () => ({ useSpacesDesktop: () => ({ enabled: state.enabled }) }));
vi.mock('../../shell/Shell', () => ({ useShell: () => ({ openPalette: state.openPalette }) }));
const api = {
  alerts: async () => {
    // Both dashboard polls get a readback after the signed-in scope has opened.
    state.approvalsReadAt ??= { steady: steadyNow(), wall: Date.now() };
    const answer = await fetch('https://hub.example/v1/alerts?state=open');
    if (!answer.ok) throw new Error('Alerts unavailable');
    return answer.json();
  },
  monitoring: async () => ({ nodes: { online: 1, stale: 0, offline: 0 }, apps: {}, open_alerts: { critical: 0, warning: 1, info: 0 } }),
};
const http = new HttpApi({ token: 'fixture', baseUrl: 'https://hub.example' });
vi.mock('../../session', () => ({
  useSignedIn: () => ({
    token: 'fixture', person: 'owner', principal: { id: 'owner', kind: 'person', role: 'owner' }, mock: state.mock, api: state.useHttp ? http : api,
  }),
  useSession: () => ({ signOut: state.signOut }),
}));
const actions = [
  { id: 'request-a', state: 'awaiting_approval', type: 'app.install', params: { app_id: 'notes' }, plan: { summary: 'Add Notes to the box' } },
  { id: 'request-b', state: 'denied', type: 'app.remove', params: { app_id: 'notes' } },
];
vi.mock('../../data/hub', async importOriginal => ({ ...await importOriginal<typeof import('../../data/hub')>(), useHub: vi.fn(() => ({
  now: Date.parse(NOW),
  instance: { data: { hub_node_id: 'hub' } },
  nodes: { data: [{ node_id: 'hub', hostname: 'Home hub', status: 'online', last_seen: NOW }] },
  actions: { data: state.noAttention ? [] : actions, fetchedAt: state.approvalsReadAt?.wall,
    asked: { fetchedAt: state.approvalsReadAt?.steady } },
  actionList: state.noAttention ? [] : actions,
  appName: () => 'Notes',
  nodeStatus: () => 'online',
})) }));
vi.mock('../../shell/wm/ScreenRoutes', () => ({ routeFor: (path: string) => path === '/spaces' && state.spacesRoute ? {} : undefined }));
vi.mock('../map/StreetMap', () => ({
  default: ({ points }: { points: { id: string; label: ReactNode }[] }) =>
    <div role="region" aria-label="Street pins">{points.map(point => <span key={point.id}>{point.label}</span>)}</div>,
}));

const anchor = (lat: number, lon: number) => [
  { lat, lon, x: 0, y: 0 }, { lat, lon: lon + 0.001, x: 100, y: 0 }, { lat: lat + 0.001, lon, x: 0, y: 100 },
];
const NOW = '2026-11-28T12:00:00Z';

beforeEach(() => {
  Object.assign(state, {
    enabled: true, mock: false, unavailable: false, placeDataUnavailable: false, offlineMap: false, spacesRoute: false,
    alertsUnavailable: false, approvalsRefused: false, useHttp: false, noAttention: false, approvalsReadAt: undefined,
    briefing: false, briefOff: false, homePut: undefined, paths: [],
  });
  state.openPalette.mockClear();
  vi.stubGlobal('fetch', vi.fn(async (input: string, init?: RequestInit) => {
    const url = new URL(input);
    state.paths.push(url.pathname + url.search);
    if (url.pathname === '/v1/actions') return state.approvalsRefused
      ? Response.json({ error: 'permission_denied', message: 'fixture-refused-approval-read' }, { status: 403 })
      : Response.json(actions);
    if (url.pathname === '/v1/instance') return Response.json({ hub_node_id: 'hub' });
    if (url.pathname === '/v1/apps') return Response.json([{ id: 'notes', name: 'Notes' }]);
    if (url.pathname === '/v1/nodes') return Response.json([]);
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
    if (url.pathname === '/v1/map/packs') return Response.json({
      packs: state.offlineMap ? [{ id: 'home-pack', sha256: 'test' }] : [], free_bytes: null,
    });
    if (url.pathname === '/v1/map/twin') return state.placeDataUnavailable
      ? Response.json({ error: 'permission_denied' }, { status: 403 })
      : Response.json({ places: [{ key: 'box', lat: 1, lon: 2, set_at: NOW }] });
    if (url.pathname === '/v1/events') {
      const body = new ReadableStream<Uint8Array>({ start(controller) {
        controller.enqueue(new TextEncoder().encode(`data: {"type":"stream.snapshot","data":{"count":0,"state":"${state.placeDataUnavailable ? 'off' : 'ready'}"}}\n\n`));
        init?.signal?.addEventListener('abort', () => controller.close(), { once: true });
      } });
      return new Response(body, { headers: { 'content-type': 'text/event-stream' } });
    }
    if (url.pathname === '/v1/agents') return Response.json([{ id: 'planner', pending_approvals: 3, cancelled: false }]);
    if (url.pathname === '/v1/alerts') {
      if (state.alertsUnavailable || state.placeDataUnavailable) return Response.json({ error: 'permission_denied' }, { status: 403 });
      return Response.json(state.noAttention ? [] : [
        { id: 'alert/a1', title: 'Disk pressure', state: 'open', severity: 'warning', subject: { site_id: 'home' } },
        { id: 'mirror', title: 'Approval notification', state: 'open', type: 'approval.requested', severity: 'info', subject: {} },
      ]);
    }
    if (url.pathname === '/v1/audit/verify') return Response.json({ head: { seq: 17 } });
    if (url.pathname === '/v1/audit/events') return Response.json([
      { seq: 16, event: 'action.requested', ts: NOW },
      { seq: 17, event: 'action.approved', ts: NOW },
    ]);
    return Response.json({}, { status: 404 });
  }));
});
afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers(); });

function show() {
  return render(<Fixture />);
}

function Fixture() {
  return <MemoryRouter initialEntries={['/overview']}>
    {!state.enabled || state.mock ? <OverviewRoutes /> : <BarProvider><NeedsYouProvider>
      <header aria-label="Desktop menu bar"><NotificationItem now={Date.parse(NOW)} timeZone="UTC"
        notices={{ items: [], covered: new Set(), state: 'ready', onRetry: vi.fn(), onOpen: vi.fn(), onSetRead: vi.fn() }} /></header>
      <OverviewRoutes />
    </NeedsYouProvider></BarProvider>}
  </MemoryRouter>;
}

function OverviewRoutes() {
  return <Routes>
      <Route path="/" element={<h1>Home desktop</h1>} />
      <Route path="/overview" element={<Overview />} />
      <Route path="/map" element={<h1>Map route</h1>} />
      <Route path="/alerts" element={<ToastProvider><Alerts /></ToastProvider>} />
      <Route path="/spaces" element={<h1>Spaces route</h1>} />
  </Routes>;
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
  expect(state.paths.filter(path => path === '/v1/alerts?state=open')).toHaveLength(1);
  const places = screen.getByRole('region', { name: 'Places' });
  expect(within(places).getAllByRole('link')).toHaveLength(2);
  expect(await within(places).findByRole('link', { name: 'Home 1 open alert 1 mapped node' })).toBeVisible();
  expect(within(places).getByRole('link', { name: 'Workshop No open alerts 0 mapped nodes' })).toBeVisible();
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
  const menu = screen.getByRole('banner', { name: 'Desktop menu bar' });
  for (const opener of [within(menu).getByRole('button', { name: /2 need you$/ }), screen.getByRole('button', { name: 'Needs you · 2' })]) {
    await user.click(opener);
    const drawer = screen.getByRole('group', { name: 'Notifications' });
    expect(within(drawer).getByRole('link', { name: 'Disk pressure' })).toHaveAttribute('href', '/alerts?highlight=alert%2Fa1');
    expect(within(drawer).getByRole('link', { name: 'Install Notes' })).toHaveAttribute('href', '/approvals?highlight=request-a');
    expect(within(drawer).getByText('Add Notes to the box')).toBeVisible();
    expect(within(drawer).queryByText('Approval notification')).toBeNull();
    expect(drawer).toContainElement(document.activeElement as HTMLElement);
    await user.keyboard('{Escape}');
    expect(opener).toHaveFocus();
  }

  await user.click(within(places).getByRole('link', { name: /Workshop/ }));
  expect(screen.getByRole('heading', { name: 'Map route' })).toBeVisible();
});

it('distinguishes an empty queue from stale approvals and unavailable alerts', async () => {
  const user = userEvent.setup();
  state.noAttention = true;
  const empty = show();
  await user.click(await screen.findByRole('button', { name: /nothing needs you$/ }));
  expect(screen.getByText('Nothing needs you right now.')).toBeVisible();
  empty.unmount();

  state.noAttention = false;
  state.approvalsReadAt = undefined;
  state.alertsUnavailable = true;
  vi.useFakeTimers({ toFake: ['Date'] });
  const stale = show();
  await screen.findByRole('button', { name: /1 needs you$/ });
  act(() => vi.setSystemTime(Date.now() + 31_000));
  stale.rerender(<Fixture />);
  await user.click(await screen.findByRole('button', { name: /1 needs you$/ }));
  const drawer = screen.getByRole('group', { name: 'Notifications' });
  expect(within(drawer).getByText('Alerts are unavailable.')).toBeVisible();
  expect(within(drawer).getByText('Could not refresh approvals. Showing the last report.')).toBeVisible();
  expect(within(drawer).queryByText('Nothing needs you right now.')).toBeNull();
});

function RefreshApprovals() {
  const { actions } = useHub();
  return <button onClick={() => void actions.reload()}>Refresh fixture approvals</button>;
}

it('withdraws previous approval details when an approvals read is refused', async () => {
  state.useHttp = true;
  const actual = await vi.importActual<typeof import('../../data/hub')>('../../data/hub');
  await vi.mocked(useHub).withImplementation(actual.useHub, async () => {
    const user = userEvent.setup();
    const view = render(<HubProvider><RefreshApprovals /><Fixture /></HubProvider>);
    try {
      const menu = within(screen.getByRole('banner', { name: 'Desktop menu bar' }));
      await menu.findByRole('button', { name: /(?:1 needs|2 need) you$/ });
      const refresh = screen.getByRole('button', { name: 'Refresh fixture approvals' });
      await user.click(refresh);
      await user.click(await menu.findByRole('button', { name: /2 need you$/ }));
      expect(within(screen.getByRole('group', { name: 'Notifications' })).getByText('Add Notes to the box')).toBeVisible();

      state.approvalsRefused = true;
      const read = state.paths.length;
      await user.click(refresh);
      expect(await screen.findByText('1 open alert · Approvals unavailable')).toBeVisible();
      expect(state.paths.slice(read)).toContain('/v1/actions?state=awaiting_approval&limit=500');
      await user.click(menu.getByRole('button', { name: /1 needs you$/ }));
      const drawer = within(screen.getByRole('group', { name: 'Notifications' }));
      expect(drawer.getByText('Approvals are unavailable.')).toBeVisible();
      expect(drawer.getByRole('link', { name: 'Disk pressure' })).toBeVisible();
      expect(drawer.queryByText('Nothing needs you right now.')).toBeNull();
      expect(drawer.queryByText('Could not refresh approvals. Showing the last report.')).toBeNull();
      expect(document.body.innerHTML).not.toMatch(/Install Notes|Add Notes to the box|request-a|fixture-refused-approval-read/);
    } finally {
      view.unmount();
    }
  });
});

it('follows the drawer link and focuses the matching alert in Alerts', async () => {
  const user = userEvent.setup();
  show();
  const menu = screen.getByRole('banner', { name: 'Desktop menu bar' });
  await user.click(await within(menu).findByRole('button', { name: /2 need you$/ }));
  await user.click(within(screen.getByRole('group', { name: 'Notifications' })).getByRole('link', { name: 'Disk pressure' }));
  const card = await screen.findByRole('heading', { name: 'Disk pressure' });
  expect(card.closest('li')).toHaveFocus();
  expect(screen.queryByRole('group', { name: 'Notifications' })).toBeNull();
});

it('uses the same saved-place destination for a street pin and its card', async () => {
  state.spacesRoute = true;
  state.offlineMap = true;
  const user = userEvent.setup();
  show();
  const pins = await screen.findByRole('region', { name: 'Street pins' });
  const pin = within(pins).getByRole('link', { name: 'Workshop' });
  const card = within(screen.getByRole('region', { name: 'Places' })).getByRole('link', { name: /^Workshop/ });
  expect(pin).toHaveAttribute('href', '/spaces?place=shed');
  expect(card).toHaveAttribute('href', '/spaces?place=shed');
  await user.click(pin);
  expect(screen.getByRole('heading', { name: 'Spaces route' })).toBeVisible();
});

it('keeps place cards usable when alerts, node locations and camera previews are unavailable', async () => {
  state.placeDataUnavailable = true;
  show();
  const places = screen.getByRole('region', { name: 'Places' });
  expect(await within(places).findByRole('link', { name: 'Home Alert count unavailable Node locations unavailable' }))
    .toHaveAttribute('href', '/map?site=home');
  expect(within(places).queryByRole('img')).not.toBeInTheDocument();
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
