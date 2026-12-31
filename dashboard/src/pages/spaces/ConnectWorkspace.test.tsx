// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../../App';
import { HttpApi } from '../../api/client';
import { SessionProvider } from '../../session';
import type { SpacesDocument } from '../../shell/spaces/model';
import { newSpacesDocument } from '../../test/spacesHub';

const CA = 'ab'.repeat(32);
const CODE = 'ABCD-EFGH-JKMP';
const QR = `onemind-join:v2?hub=https%3A%2F%2Ftestbox.local&ca=${CA}&code=${CODE}&kind=phone`;
const mesh = {
  mode: 'lan', box: 'testbox', control: { state: 'up', checked_at: null }, relay: null, nodes: [], devices: [],
  names: { lan: ['testbox.local'], mesh: [] }, apps: [], https: true, ca_sha256: CA,
};

function mount(role: 'owner' | 'adult' = 'owner', route = '/add-machine', saved = false) {
  let doc = newSpacesDocument();
  if (saved) {
    doc.active_space_id = 'connect-workspace';
    doc.spaces.push({
      id: 'connect-workspace', name: 'Connect', kind: 'panels', place_id: null, layout: 'main-two', split: 0.6,
      wallpaper: 'contour', slots: ['connected-accounts', 'add-machine', 'connection-permissions'].map(id => ({ tabs: [id], active_tab: 0 })),
    });
  }
  const tickets: unknown[] = [];
  const writes: SpacesDocument[] = [];
  const fetch = vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url, window.location.origin).pathname;
    if (path === '/v1/me/spaces') {
      if (init?.method === 'PUT') {
        doc = JSON.parse(String(init.body)) as SpacesDocument;
        writes.push(doc);
      }
      return Response.json(doc, { headers: { ETag: writes.length ? '"2"' : '"1"' } });
    }
    if (path === '/v1/mesh') return Response.json(mesh);
    if (path === '/v1/fabric') return Response.json({ hub_node_id: 'hub', counts: {}, nodes: [], joining: [] });
    if (path === '/v1/tls') return Response.json({ ca_sha256: CA, names: ['testbox.local'], not_after: null, https: true });
    if (path === '/v1/fabric/join-tickets' && init?.method === 'POST') {
      tickets.push(JSON.parse(String(init.body)));
      return Response.json({
        ticket_id: 'phone-ticket', role: 'phone', expires_at: new Date(Date.now() + 60_000).toISOString(),
        qr_payload_v2: QR, one_time: { join_code: CODE },
      }, { status: 201 });
    }
    if (['/v1/sites', '/v1/nodes', '/v1/apps', '/v1/actions', '/v1/fabric/join-tickets',
      '/v1/permission-modes', '/v1/agents', '/v1/users'].includes(path)) return Response.json([]);
    if (path.startsWith('/v1/connectors/')) {
      expect(init?.method ?? 'GET').toBe('GET');
      const provider = path.split('/').at(-1);
      return Response.json({
        provider, connected: provider === 'todoist', move_offer: false,
        last: provider === 'todoist' ? { tasks: 4 } : null,
        unavailable_reason: provider === 'google-calendar' ? 'Calendar authorization unavailable on this hub.' : null,
        authorization: provider === 'google-drive' ? { user_code: 'SECRET-PAIRING-CODE' } : null,
      });
    }
    return Response.json({ error: 'not_found' }, { status: 404 });
  });
  vi.stubGlobal('fetch', fetch);
  window.sessionStorage.setItem('onemind.token', 'fixture');
  render(<MemoryRouter initialEntries={[route]}><SessionProvider deps={{
    mock: false, makeApi: token => new HttpApi({ token }), knownPrincipal: () => ({ id: 'tester', kind: 'person', role }),
  }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return { tickets, writes, fetch };
}

afterEach(() => vi.unstubAllGlobals());

it('opens live connection reports, issues a QR only through pairing, and opens Permissions Modes', async () => {
  const { tickets, writes } = mount();
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Open Connect workspace' }));
  const connections = within(await screen.findByRole('region', { name: 'Panel 1' }));
  expect(await connections.findByText('Last import: 4 tasks')).toBeVisible();
  expect(connections.getByText('Connection saved')).toBeVisible();
  expect(await connections.findByText('Calendar authorization unavailable on this hub.')).toBeVisible();
  expect(connections.queryByText('SECRET-PAIRING-CODE')).toBeNull();
  expect(tickets).toEqual([]);
  await waitFor(() => expect(writes.at(-1)?.active_space_id).toBe('connect-workspace'));

  const pairing = within(screen.getByRole('region', { name: 'Panel 2' }));
  await user.click(await pairing.findByRole('button', { name: 'Add a device' }));
  const dialog = within(await screen.findByRole('dialog', { name: 'Add a device' }));
  expect(tickets).toEqual([]);
  await user.click(dialog.getByRole('button', { name: /^Phone Pair/ }));
  expect(await dialog.findByRole('img', { name: 'Phone pairing QR code' })).toBeVisible();
  expect(tickets).toEqual([{ role: 'phone' }]);
  await user.click(dialog.getByRole('button', { name: 'Done' }));

  const permissions = within(screen.getByRole('region', { name: 'Panel 3' }));
  await user.click(permissions.getByRole('link', { name: 'Open permission modes' }));
  const sections = within(await screen.findByRole('navigation', { name: 'Permissions sections' }));
  expect(sections.getByRole('link', { name: 'Modes' })).toHaveAttribute('aria-current', 'page');
});

it('keeps owner-only reads and actions unavailable in a saved Connect workspace for an adult', async () => {
  const { tickets, fetch, writes } = mount('adult', '/', true);
  expect(await screen.findByText('Only the owner can see external account connections.')).toBeVisible();
  expect(await screen.findByText(/Only an owner can make a join code/)).toBeVisible();
  expect(await screen.findByText('An owner can manage agent permissions on the hub.')).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Open Connect workspace' })).toBeNull();
  expect(screen.queryByRole('button', { name: 'Add a device' })).toBeNull();
  expect(screen.queryByRole('link', { name: 'Open permission modes' })).toBeNull();
  expect(fetch.mock.calls.some(([url]) => new URL(url, window.location.origin).pathname.startsWith('/v1/connectors/'))).toBe(false);
  expect(tickets).toEqual([]);
  expect(writes).toEqual([]);
});
