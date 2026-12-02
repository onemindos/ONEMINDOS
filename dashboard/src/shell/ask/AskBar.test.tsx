// SPDX-License-Identifier: Apache-2.0
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import type { SpacesDocument } from '@onemind/sdk';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../../test/helpers';

function shortcut() {
  // macOS can report a non-breaking space. The shortcut uses the physical key code.
  fireEvent.keyDown(document.body, { key: '\u00a0', code: 'Space', altKey: true });
}

async function enablePreview(user: ReturnType<typeof userEvent.setup>) {
  const toggle = await screen.findByRole<HTMLInputElement>('checkbox', { name: 'Spaces (preview)' });
  if (!toggle.checked) await user.click(toggle);
  await user.click(screen.getByRole('button', { name: 'Close Settings' }));
}

async function ask() {
  shortcut();
  const dialog = await screen.findByRole('dialog', { name: 'Ask' });
  const field = within(dialog).getByRole('searchbox', { name: 'Ask Legacy or open anything' });
  expect(field).toHaveFocus();
  return { dialog, field };
}

afterEach(() => vi.unstubAllGlobals());

it('keeps preview routes and the keyboard shortcut disabled by default', async () => {
  renderApp({ token: 'owner-demo', route: '/legacy' });
  expect(await screen.findByRole('heading', { name: /^Good/ })).toBeVisible();
  expect(screen.queryByRole('region', { name: 'Legacy' })).not.toBeInTheDocument();
  shortcut();
  expect(screen.queryByRole('dialog', { name: 'Ask' })).not.toBeInTheDocument();
});

it('opens a named app from Ask and leaves an unrecognized request in the bar', async () => {
  const user = userEvent.setup();
  const { getApi } = renderApp({ token: 'owner-demo', route: '/settings/desktop' });
  await enablePreview(user);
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

it('lists real registered agents and explains discovery approval without filing a request', async () => {
  const user = userEvent.setup();
  const listRequests: RequestInit[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, options?: RequestInit) => {
    if (new URL(String(url), window.location.origin).pathname === '/v1/agents') {
      listRequests.push(options ?? {});
      return Response.json([{ id: 'fixture-agent', budget_per_day: 20, used_24h: 3, pending_approvals: 0, cancelled: false }]);
    }
    return Response.json({}, { status: 404 });
  }));
  const { getApi } = renderApp({ token: 'owner-demo', mock: false, route: '/settings/desktop' });
  await enablePreview(user);
  const { field } = await ask();
  await user.type(field, 'Legacy{Enter}');
  const legacyWindow = await screen.findByRole('region', { name: 'Legacy' });
  const legacy = within(legacyWindow);
  expect(await legacy.findByText('Legacy is not connected yet.')).toBeVisible();
  expect(await legacy.findByText('fixture-agent')).toBeVisible();
  expect(listRequests[0]?.method).toBe('GET');
  const actionsBefore = await getApi().actions();
  await user.click(legacy.getByRole('button', { name: 'Discover agents' }));
  const discovery = await screen.findByRole('dialog', { name: 'Discover agents' });
  expect(discovery).toHaveTextContent('physical actions always need a person’s approval');
  expect(within(discovery).getByRole('link', { name: 'Open agent settings' })).toHaveAttribute('href', '/settings/agents');
  await waitFor(async () => expect(await getApi().actions()).toEqual(actionsBefore));
});

it('switches Spaces by name, moves a panel to its display, and opens a panel search result', async () => {
  const user = userEvent.setup();
  const shared = { place_id: null, kind: 'panels', layout: 'two', split: 0.5, wallpaper: 'default' } as const;
  let doc: SpacesDocument = { version: 1, active_space_id: 'home', display_pins: { 'display-2': 'wall' }, spaces: [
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
  await enablePreview(user);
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
    if (target.pathname === '/v1/search') return Response.json(target.searchParams.get('q') === 'field file'
      ? [{ provider: 'files', id: 'report', type: 'file', title: 'Field file', link: 'onemind://app/files/open?root=shared&path=%2Freport.pdf' }] : []);
    return Response.json({}, { status: 404 });
  }));
  const { getApi } = renderApp({ token: 'owner-demo', route: '/settings/desktop', mock: false });
  await enablePreview(user);
  const { dialog, field } = await ask();
  await user.type(field, 'Field file{Enter}');
  expect(await within(dialog).findByRole('button', { name: /Field file/ })).toBeVisible();
  const before = await getApi().actions();
  await user.clear(field);
  await user.type(field, 'Open the greenhouse vents{Enter}');
  expect(await screen.findByText('Draft from Ask')).toBeVisible();
  expect(screen.getByText('Open the greenhouse vents')).toBeVisible();
  expect(await getApi().actions()).toEqual(before);
});

it('reviews a supported app change before sending an approval request', async () => {
  const user = userEvent.setup();
  vi.stubGlobal('fetch', vi.fn(async () => Response.json({}, { status: 404 })));
  const { getApi } = renderApp({ token: 'owner-demo', route: '/settings/desktop', mock: false });
  await enablePreview(user);
  const before = await getApi().actions();
  await user.type((await ask()).field, 'Restart Uptime Kuma{Enter}');
  const review = await screen.findByRole('dialog', { name: 'Review app request' });
  expect(await getApi().actions()).toEqual(before);
  await user.click(within(review).getByRole('button', { name: 'Send request' }));
  await waitFor(async () => expect(await getApi().actions()).toEqual(expect.arrayContaining([
    expect.objectContaining({ type: 'app.restart', state: 'awaiting_approval' }),
  ])));
});
