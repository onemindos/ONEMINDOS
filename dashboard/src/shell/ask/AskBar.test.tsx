// SPDX-License-Identifier: Apache-2.0
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../../test/helpers';
import type { Space, SpacesDocument } from '../spaces/model';

function shortcut() {
  // macOS can report a non-breaking space. The shortcut uses the physical key code.
  fireEvent.keyDown(document.body, { key: '\u00a0', code: 'Space', altKey: true });
}

async function enablePreview(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole('checkbox', { name: 'Spaces (preview)' }));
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

it('shows the hub’s current Space and panel names and switches by the Space’s displayed name', async () => {
  const user = userEvent.setup();
  const home: Space = {
    id: 'home', name: 'Home', place_id: null, kind: 'panels', layout: 'two', split: 0.5, wallpaper: 'default',
    slots: [{ tabs: ['files'], active_tab: 0 }, { tabs: ['map'], active_tab: 0 }],
  };
  let doc: SpacesDocument = {
    version: 1, active_space_id: 'home',
    spaces: [
      { ...home, id: 'overview', name: 'Overview', layout: 'one', slots: [] },
      home, { ...home, id: 'lab', name: 'The Lab', layout: 'one', slots: [] },
    ],
  };
  let revision = 0;
  vi.stubGlobal('fetch', vi.fn(async (url: string, options?: RequestInit) => {
    const path = new URL(String(url), window.location.origin).pathname;
    if (path === '/v1/sites') return Response.json([]);
    if (path !== '/v1/me/spaces') return Response.json({}, { status: 404 });
    if (options?.method === 'PUT') {
      expect(new Headers(options.headers).get('if-match')).toBe(`"${revision}"`);
      doc = JSON.parse(String(options.body)) as SpacesDocument;
      revision += 1;
    }
    return Response.json(doc, { headers: { etag: `"${revision}"` } });
  }));
  renderApp({ mock: false, token: 'owner-demo', route: '/settings/desktop' });
  await enablePreview(user);
  await screen.findByRole('heading', { name: 'Home', exact: true });
  const { dialog, field } = await ask();
  expect(dialog).toHaveTextContent('Legacy sees: Home, panels Files, OneMap');
  await user.type(field, 'Go to The Lab{Enter}');
  expect(await screen.findByRole('heading', { name: 'The Lab' })).toBeVisible();
  await waitFor(() => expect(doc.active_space_id).toBe('lab'));
});
