// SPDX-License-Identifier: Apache-2.0
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import type { SpacesDocument } from '@onemind/sdk';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../../test/helpers';
import { spacesResponse } from '../../test/spacesHub';

function shortcut() {
  // macOS can report a non-breaking space. The shortcut uses the physical key code.
  fireEvent.keyDown(document.body, { key: '\u00a0', code: 'Space', altKey: true });
}

// A real hub opens on the Spaces desktop; the demo browser needs the Desktop setting turned on.
async function openDesktop(user: ReturnType<typeof userEvent.setup>) {
  const toggle = await screen.findByRole<HTMLInputElement>('checkbox', { name: 'Spaces desktop' });
  if (!toggle.checked) await user.click(toggle);
  expect(toggle).toBeChecked();
  await user.click(screen.getByRole('button', { name: 'Close Settings' }));
}

async function ask() {
  shortcut();
  const dialog = await screen.findByRole('dialog', { name: 'Ask' });
  const field = within(dialog).getByRole('searchbox', { name: 'Ask Legacy or open anything' });
  expect(field).toHaveFocus();
  return { dialog, field };
}

const mediaDevices = Object.getOwnPropertyDescriptor(navigator, 'mediaDevices');
afterEach(() => {
  vi.unstubAllGlobals();
  if (mediaDevices) Object.defineProperty(navigator, 'mediaDevices', mediaDevices);
  else Reflect.deleteProperty(navigator, 'mediaDevices');
});

it('opens Ask, Search and Voice from the menu bar and returns keyboard focus', async () => {
  const user = userEvent.setup();
  renderApp({ token: 'owner-demo', route: '/settings/desktop' });
  await openDesktop(user);
  const bar = within(screen.getByRole('banner'));
  for (const [name, title] of [['Ask', 'Ask'], ['Search', 'Command palette'], ['Voice', 'Voice']] as const) {
    const trigger = bar.getByRole('button', { name });
    trigger.focus();
    await user.keyboard('{Enter}');
    const dialog = screen.getByRole('dialog', { name: title });
    expect(dialog).toContainElement(document.activeElement as HTMLElement);
    if (name === 'Voice') expect(dialog).toHaveTextContent('Voice is unavailable');
    await user.keyboard('{Escape}');
    expect(dialog).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();
  }
});

it('opens Voice without recording and waits for explicit submission of the transcript', async () => {
  const user = userEvent.setup();
  const stopTrack = vi.fn();
  const getUserMedia = vi.fn(async () => ({ getTracks: () => [{ stop: stopTrack }] }));
  Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia } });
  vi.stubGlobal('MediaRecorder', class {
    state = 'inactive';
    mimeType = 'audio/webm';
    ondataavailable?: (event: { data: Blob }) => void;
    onstop?: () => void;
    start() { this.state = 'recording'; }
    stop() {
      this.state = 'inactive';
      this.ondataavailable?.({ data: new Blob(['sample']) });
      this.onstop?.();
    }
  });
  const voiceCommand = vi.fn(async () => 'Open Market');
  const { getApi } = renderApp({ token: 'owner-demo', route: '/settings/desktop' });
  Object.assign(getApi(), { voiceCommand });
  await openDesktop(user);
  const voice = within(screen.getByRole('banner')).getByRole('button', { name: 'Voice' });
  await user.click(voice);
  const dialog = within(screen.getByRole('dialog', { name: 'Voice' }));
  expect(dialog.getByRole('button', { name: /hold to talk/i })).toHaveFocus();
  expect(getUserMedia).not.toHaveBeenCalled();
  expect(voiceCommand).not.toHaveBeenCalled();

  await user.keyboard('[Space>]');
  expect(getUserMedia).toHaveBeenCalledTimes(1);
  expect(voiceCommand).not.toHaveBeenCalled();
  await user.keyboard('[/Space]');
  expect(voiceCommand).toHaveBeenCalledTimes(1);
  expect(stopTrack).toHaveBeenCalledTimes(1);
  expect(dialog.getByRole('searchbox')).toHaveValue('Open Market');
  expect(screen.queryByRole('region', { name: 'Market' })).not.toBeInTheDocument();
  await user.click(dialog.getByRole('button', { name: 'Search' }));
  expect(await screen.findByRole('region', { name: 'Market' })).toBeVisible();

  await user.click(voice);
  getUserMedia.mockRejectedValueOnce(new DOMException('denied', 'NotAllowedError'));
  await user.keyboard('[Space]');
  expect(await screen.findByText(/microphone is blocked/)).toBeVisible();
  await user.keyboard('[Space>]');
  await user.keyboard('{Escape}[/Space]');
  expect(voiceCommand).toHaveBeenCalledTimes(1);
  expect(stopTrack).toHaveBeenCalledTimes(2);
  expect(voice).toHaveFocus();
});

it('keeps the Spaces-only routes and the Ask shortcut off in the demo browser until Spaces is turned on', async () => {
  renderApp({ token: 'owner-demo', route: '/legacy' });
  expect(await screen.findByRole('heading', { name: /^Good/ })).toBeVisible();
  expect(screen.queryByRole('region', { name: 'Legacy' })).not.toBeInTheDocument();
  shortcut();
  expect(screen.queryByRole('dialog', { name: 'Ask' })).not.toBeInTheDocument();
});

it('opens a named app from Ask and leaves an unrecognized request in the bar', async () => {
  const user = userEvent.setup();
  const { getApi } = renderApp({ token: 'owner-demo', route: '/settings/desktop' });
  await openDesktop(user);
  const { dialog, field } = await ask();
  expect(dialog).toHaveTextContent('Legacy sees: Desktop, panels none');
  const actionsBefore = await getApi().actions();
  await user.type(field, 'Open the greenhouse vents{Enter}');
  expect(within(dialog).getByRole('status')).toHaveTextContent('Legacy is not connected yet');
  expect(await getApi().actions()).toEqual(actionsBefore);
  await user.clear(field);
  await user.type(field, 'Switch to Work{Enter}');
  expect(within(dialog).getByRole('status')).toHaveTextContent('Spaces is not connected yet');
  await user.clear(field);
  await user.type(field, 'Open Market{Enter}');
  expect(await screen.findByRole('region', { name: 'Market' })).toBeVisible();
  expect(screen.queryByRole('dialog', { name: 'Ask' })).not.toBeInTheDocument();
  await ask();
  await user.keyboard('{Escape}');
  expect(screen.getByRole('region', { name: 'Market' })).toBeVisible();
});

it('hands conversational Ask input to Legacy and shows current discovery', async () => {
  const user = userEvent.setup();
  const requests: { path: string; method?: string }[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, options?: RequestInit) => {
    const path = new URL(String(url), window.location.origin).pathname;
    requests.push({ path, method: options?.method });
    if (path === '/v1/agents/discovered') {
      return Response.json({ connection: 'live', agents: [{
        id: 'agent:fixture-agent', state: 'asks_to_join', signal: 'heartbeat',
        registration: 'a'.repeat(64), scopes: [], credential_issued: false, tools_ready: false,
        first_seen: '2026-12-01T22:00:00Z', last_seen: '2026-12-01T22:00:00Z',
      }] });
    }
    // No hub search hit, so Ask hands the question to Legacy (A15).
    if (path === '/v1/me/spaces') return spacesResponse();
    if (path === '/v1/stop' || path === '/v1/sites' || path === '/v1/search') return Response.json([]);
    return Response.json({}, { status: 404 });
  }));
  const { getApi } = renderApp({ token: 'owner-demo', mock: false, route: '/settings/desktop' });
  await openDesktop(user);
  const { field } = await ask();
  await user.type(field, 'What needs me?{Enter}');
  const legacy = within(await screen.findByRole('region', { name: 'Legacy' }));
  expect(await legacy.findByDisplayValue('What needs me?')).toBeVisible();
  expect(requests.some(request => request.path === '/v1/legacy/turns')).toBe(false);
  const actionsBefore = await getApi().actions();
  await user.click(legacy.getByRole('tab', { name: 'Agents' }));
  expect(await legacy.findByText('fixture-agent')).toBeVisible();
  expect(requests).toContainEqual({ path: '/v1/agents/discovered', method: 'GET' });
  await waitFor(async () => expect(await getApi().actions()).toEqual(actionsBefore));
});

it('switches Spaces by name, moves a panel to its display, and opens a panel search result', async () => {
  const user = userEvent.setup();
  const shared = { place_id: null, kind: 'panels', layout: 'two', split: 0.5, wallpaper: 'default' } as const;
  let doc: SpacesDocument = { version: 1, classic_desktop: false, active_space_id: 'home', display_pins: { 'display-2': 'wall' }, spaces: [
    { ...shared, id: 'home', name: 'Home', slots: [{ tabs: ['files'], active_tab: 0 }] },
    { ...shared, id: 'c2', name: 'C2', slots: [
      { tabs: ['machines'], active_tab: 0 }, { tabs: ['map', 'approvals'], active_tab: 1 },
    ] },
    { ...shared, id: 'wall', name: 'Wall display', slots: [] },
  ] };
  let revision = 1;
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url).pathname;
    if (path === '/v1/sites') return Response.json([]);
    if (path !== '/v1/me/spaces') return Response.json({}, { status: 404 });
    if (init?.method === 'PUT') {
      if (new Headers(init.headers).get('if-match') !== `"${revision}"`) return Response.json({}, { status: 412 });
      doc = JSON.parse(String(init.body)) as SpacesDocument;
      revision++;
    }
    return Response.json(doc, { headers: { etag: `"${revision}"` } });
  }));
  renderApp({ token: 'owner-demo', route: '/settings/desktop', mock: false });
  await openDesktop(user);
  expect(await screen.findByRole('heading', { name: 'Home' })).toBeVisible();
  const { dialog, field } = await ask();
  expect(dialog).toHaveTextContent('Legacy sees: Home, panels Files');
  await user.type(field, 'Go to C2{Enter}');
  expect(await screen.findByRole('heading', { name: 'C2' })).toBeVisible();

  await user.type((await ask()).field, 'Move panel 2 to display 2{Enter}');
  await waitFor(() => expect(doc.spaces[2]?.slots).toEqual([{ tabs: ['map', 'approvals'], active_tab: 1 }]));
  expect(doc.spaces[1]?.slots).toHaveLength(1);

  await user.type((await ask()).field, 'Add notes{Enter}');
  await waitFor(() => expect(doc.spaces[1]?.slots[1]?.tabs).toEqual(['notes']));

  const panel = await ask();
  await user.type(panel.field, 'OneMap');
  await user.click(within(panel.dialog).getByRole('button', { name: 'Map Wall display · Panel 1' }));
  await waitFor(() => expect(doc.active_space_id).toBe('wall'));
  expect(doc.spaces[2]?.slots[0]?.active_tab).toBe(0);
});

it('lists hub matches, carries an unmatched draft to Legacy and creates no automatic approval', async () => {
  const user = userEvent.setup();
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const target = new URL(url);
    if (target.pathname === '/v1/me/spaces') return spacesResponse();
    if (target.pathname === '/v1/search') return Response.json(target.searchParams.get('q') === 'field file'
      ? [{ provider: 'files', id: 'report', type: 'file', title: 'Field file', link: 'onemind://app/files/open?root=shared&path=%2Freport.pdf' }] : []);
    return Response.json({}, { status: 404 });
  }));
  const { getApi } = renderApp({ token: 'owner-demo', route: '/settings/desktop', mock: false });
  await openDesktop(user);
  const { dialog, field } = await ask();
  await user.type(field, 'Field file{Enter}');
  expect(await within(dialog).findByRole('button', { name: /Field file/ })).toBeVisible();
  const before = await getApi().actions();
  await user.clear(field);
  await user.type(field, 'Open the greenhouse vents{Enter}');
  // E5's Legacy chat receives the draft in its message field and sends nothing on its own.
  const legacy = within(await screen.findByRole('region', { name: 'Legacy' }));
  expect(await legacy.findByDisplayValue('Open the greenhouse vents')).toBeVisible();
  expect(await getApi().actions()).toEqual(before);
});

it('offers Show links on a hub match and opens that item in the Links screen', async () => {
  const user = userEvent.setup();
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const target = new URL(url);
    if (target.pathname === '/v1/search') return Response.json([{ provider: 'files', id: 'report', type: 'file', title: 'Field file', link: 'onemind://app/files/open?root=shared&path=%2Freport.pdf' }]);
    if (target.pathname === '/v1/graph') return Response.json({ nodes: [], edges: [], truncated: false });
    if (target.pathname === '/v1/me/spaces') return spacesResponse();
    return Response.json({}, { status: 404 });
  }));
  renderApp({ token: 'owner-demo', route: '/settings/desktop', mock: false });
  await openDesktop(user);
  const { dialog, field } = await ask();
  await user.type(field, 'Field file{Enter}');
  await user.click(await within(dialog).findByRole('button', { name: 'Show links' }));
  expect(await screen.findByRole('region', { name: 'Links' })).toBeVisible();
});

it('reviews a supported app change before sending an approval request', async () => {
  const user = userEvent.setup();
  vi.stubGlobal('fetch', vi.fn(async (url: string) => new URL(url).pathname === '/v1/me/spaces' ? spacesResponse() : Response.json({}, { status: 404 })));
  const { getApi } = renderApp({ token: 'owner-demo', route: '/settings/desktop', mock: false });
  await openDesktop(user);
  const before = await getApi().actions();
  await user.type((await ask()).field, 'Restart Uptime Kuma{Enter}');
  const review = await screen.findByRole('dialog', { name: 'Review app request' });
  expect(await getApi().actions()).toEqual(before);
  await user.click(within(review).getByRole('button', { name: 'Send request' }));
  await waitFor(async () => expect(await getApi().actions()).toEqual(expect.arrayContaining([
    expect.objectContaining({ type: 'app.restart', state: 'awaiting_approval' }),
  ])));
});

it('runs a read action hit and never files anything for a write action hit', async () => {
  const user = userEvent.setup();
  const calls: string[] = [];
  const link = (name: string, effect: string, route: string) => `onemind://action/${name}?effect=${effect}&route=${encodeURIComponent(route)}`;
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), 'https://box.invalid');
    calls.push(`${init?.method ?? 'GET'} ${url.pathname}`);
    if (url.pathname === '/v1/search') return Response.json([
      { id: 'list_nodes', type: 'action', provider: 'actions', app_id: 'search', title: 'List nodes', subtitle: 'Action, runs now', link: link('list_nodes', 'read', 'GET /v1/nodes') },
      { id: 'request_action', type: 'action', provider: 'actions', app_id: 'search', title: 'Request an app change', subtitle: 'Action, needs your approval', link: link('request_action', 'write', 'POST /v1/actions') },
    ]);
    if (url.pathname === '/v1/nodes') return Response.json([{ node_id: 'hub' }]);
    if (url.pathname === '/v1/me/spaces') return spacesResponse();
    return Response.json({}, { status: 404 });
  }));
  const { getApi } = renderApp({ token: 'owner-demo', route: '/settings/desktop', mock: false });
  await openDesktop(user);
  const before = await getApi().actions();
  const { dialog, field } = await ask();
  await user.type(field, 'zzaction{Enter}');
  await user.click(await within(dialog).findByRole('button', { name: /Request an app change/ }));
  expect(await within(dialog).findByRole('status')).toHaveTextContent('needs your approval. Say which app');
  expect(calls).not.toContain('POST /v1/actions');
  expect(await getApi().actions()).toEqual(before);
  await user.click(within(dialog).getByRole('button', { name: /List nodes/ }));
  await waitFor(() => expect(within(dialog).getByRole('status')).toHaveTextContent('the hub answered with 1 items'));
  expect(calls).toContain('GET /v1/nodes');
});
