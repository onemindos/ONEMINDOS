// SPDX-License-Identifier: Apache-2.0
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../../test/helpers';
import { newSpacesDocument } from '../../test/spacesHub';
import type { Space, SpacesDocument } from '../../shell/spaces/model';

function mount({ existing, denied = false }: { existing?: Space; denied?: boolean } = {}) {
  let doc = newSpacesDocument();
  if (existing) doc.spaces.push(existing);
  const writes: SpacesDocument[] = [];
  const fetch = vi.fn(async (url: string, init?: RequestInit) => {
    const request = new URL(url);
    switch (request.pathname) {
      case '/v1/me/spaces':
        if (init?.method === 'PUT') {
          expect(new Headers(init.headers).get('if-match')).toBe('"1"');
          doc = JSON.parse(String(init.body)) as SpacesDocument;
          writes.push(doc);
        }
        return Response.json(doc, { headers: { ETag: writes.length ? '"2"' : '"1"' } });
      case '/v1/sites':
        return Response.json([]);
      case '/v1/fabric':
        return Response.json({ hub_node_id: 'dell-hub', nodes: [
          { node_id: 'office', hostname: 'Office worker', role: 'worker', state: 'online', leaf_link: 'up' },
          { node_id: 'garage', hostname: 'Garage leaf', role: 'leaf', state: 'offline', leaf_link: 'up' },
          { node_id: 'new', hostname: 'Pending node', role: 'leaf', state: 'joining', leaf_link: 'none' },
        ] });
      case '/v1/audit/verify':
        return denied ? Response.json({ error: 'permission_denied' }, { status: 403 }) : Response.json({ head: { seq: 500 } });
      case '/v1/audit/events':
        expect(request.searchParams.get('after_seq')).toBe('250');
        expect(request.searchParams.get('event')).toBe('node.joined,node.online,node.stale,node.offline');
        return Response.json([
          { seq: 498, ts: '2026-12-09T12:00:00Z', event: 'node.joined', data: { payload: { node_id: 'old', hostname: 'Retired node' } } },
          { seq: 499, ts: '2026-12-09T12:05:00Z', event: 'node.offline', data: { payload: { node_id: 'garage', hostname: 'Garage leaf' } } },
          { seq: 500, ts: '2026-12-09T12:06:00Z', event: 'node.offline', data: { payload: {} } },
        ]);
      default:
        return Response.json({ error: 'not_found' }, { status: 404 });
    }
  });
  vi.stubGlobal('fetch', fetch);
  renderApp({ route: '/nodes', token: 'owner-demo', mock: false });
  return { writes, fetch };
}

afterEach(() => vi.unstubAllGlobals());

it('opens and saves real node topology, audit history and machine details from Nodes', async () => {
  const { writes } = mount();
  await userEvent.setup().click(await screen.findByRole('button', { name: 'Open Nodes workspace' }));

  const topology = within(await screen.findByRole('list', { name: 'Joined nodes' }));
  expect(topology.getByText('Office worker').closest('li')).toHaveTextContent('Bus link up');
  expect(topology.getByText('Garage leaf').closest('li')).toHaveTextContent('Offline');
  expect(topology.getByText('Garage leaf').closest('li')).toHaveTextContent('Bus link unconfirmed');
  expect(topology.queryByText('Pending node')).toBeNull();
  expect(topology.queryByText('Retired node')).toBeNull();
  const events = within(await screen.findByRole('list', { name: 'Recorded node events' }));
  expect(events.getAllByRole('listitem')).toHaveLength(2);
  expect(events.getByRole('link', { name: 'Open Retired node audit entry 498' })).toHaveAttribute('href', '/activity?entry=498');
  const details = within(await screen.findByRole('region', { name: 'Panel 3' }));
  expect(await details.findByRole('heading', { name: 'Nodes' })).toBeVisible();
  await waitFor(() => expect(writes.at(-1)).toMatchObject({
    active_space_id: 'nodes-workspace',
    spaces: expect.arrayContaining([expect.objectContaining({
      id: 'nodes-workspace',
      slots: [{ tabs: ['node-topology'], active_tab: 0 }, { tabs: ['node-events'], active_tab: 0 }, { tabs: ['nodes'], active_tab: 0 }],
    })]),
  }));
});

it('reopens a customized Nodes workspace without replacing the layout', async () => {
  const existing: Space = {
    id: 'nodes-workspace', name: 'Workshop machines', kind: 'panels', place_id: null, layout: 'one',
    split: 0.5, wallpaper: 'ripple', slots: [{ tabs: ['node-topology'], active_tab: 0 }],
  };
  const { writes } = mount({ existing });
  await userEvent.setup().click(await screen.findByRole('button', { name: 'Open Nodes workspace' }));
  expect(await screen.findByRole('heading', { name: 'Workshop machines' })).toBeVisible();
  await waitFor(() => expect(writes.at(-1)?.spaces.filter(space => space.id === existing.id)).toEqual([existing]));
});

it('preserves topology when the gateway denies audit history', async () => {
  const { fetch } = mount({ denied: true });
  await userEvent.setup().click(await screen.findByRole('button', { name: 'Open Nodes workspace' }));
  const events = within(await screen.findByRole('region', { name: 'Panel 2' }));
  expect(await events.findByText('Your account is not allowed to see this.')).toBeVisible();
  expect(await screen.findByRole('list', { name: 'Joined nodes' })).toBeVisible();
  expect(fetch.mock.calls.some(([url]) => new URL(url).pathname === '/v1/audit/events')).toBe(false);
});
