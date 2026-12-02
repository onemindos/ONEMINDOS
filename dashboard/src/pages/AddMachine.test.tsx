// SPDX-License-Identifier: Apache-2.0
// Add a machine through the real HTTP client: the ticket is one POST, the QR carries the gateway's
// payload, the join request goes to Approvals, and the box CA is a plain download link.
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import { qrModules } from '@onemind/ui';
import { App } from '../App';
import { HttpApi } from '../api/client';
import { MockApi } from '../api/mock';
import { SessionProvider } from '../session';

const CA = 'ab'.repeat(32);
const PHONE_CODE = 'ABCD-EFGH-JKMP';
const PHONE_QR = `onemind-join:v2?hub=https%3A%2F%2Ftestbox.local&ca=${CA}&code=${PHONE_CODE}&kind=phone`;
const mesh = { mode: 'lan', box: 'testbox', control: { state: 'up', checked_at: null }, relay: null,
  nodes: [{ node_id: 'hub-1', name: 'testbox', role: 'hub', online: true, state: 'up', path: 'none' }], devices: [],
  names: { lan: ['testbox.local'], mesh: [] }, apps: [], https: true, ca_sha256: CA };
const join = (extra = {}) => ({ join_request_id: 'jr1', node_id: 'n2', hostname: 'r530-worker', role: 'worker', state: 'awaiting_approval', match_code: 'K7Q-2MX', action_id: 'act-9', created_at: '2026-11-21T00:00:00Z', ...extra });

function setup(opts: { joining?: unknown[]; role?: 'owner' | 'adult'; ticketFails?: boolean; oldHub?: boolean } = {}) {
  const tickets: unknown[] = [];
  const fetchFn = vi.fn(async (path: string, init?: RequestInit) => {
    const p = new URL(path, window.location.origin).pathname;
    if (p === '/v1/mesh') return Response.json(mesh);
    if (p === '/v1/fabric') return Response.json({ hub_node_id: 'hub-1', counts: {}, nodes: [], joining: opts.joining ?? [] });
    if (p === '/v1/tls') return Response.json({ ca_sha256: CA, names: ['testbox.local'], not_after: null, https: true, acme: null });
    if (p === '/v1/fabric/join-tickets' && init?.method === 'POST') {
      const request = JSON.parse(init.body as string);
      tickets.push(request);
      if (opts.ticketFails) return Response.json({ error: 'permission_denied', message: 'owners only' }, { status: 403 });
      if (request.role === 'phone') {
        if (opts.oldHub) return Response.json({ error: 'conflict', message: 'role is not supported' }, { status: 422 });
        return Response.json({ ticket_id: 'tkt_phone', role: 'phone', labels: {}, expires_at: new Date(Date.now() + 600_000).toISOString(),
          hub_ca_sha256: CA, hub_url: 'https://testbox.local', qr_payload_v2: PHONE_QR, one_time: { join_code: PHONE_CODE } }, { status: 201 });
      }
      return Response.json({ ticket_id: 'tkt_1', role: 'worker', labels: {}, expires_at: new Date(Date.now() + 600_000).toISOString(), hub_ca_sha256: CA, hub_url: 'https://testbox.local',
        qr_payload: `onemind-join:v1?code=ABCD-EFGH-JKLM&ca=${CA}&role=worker&hub=x`, one_time: { join_code: 'ABCD-EFGH-JKLM' } }, { status: 201 });
    }
    return Response.json({ error: 'not_found', message: 'no' }, { status: 404 });
  });
  const http = new HttpApi({ token: 'test-only', fetchFn });
  const api = Object.assign(new MockApi('owner-demo'), {
    meshView: http.meshView.bind(http), fabricSummary: http.fabricSummary.bind(http), tlsInfo: http.tlsInfo.bind(http),
    createJoinTicket: http.createJoinTicket.bind(http), createPhoneJoinTicket: http.createPhoneJoinTicket.bind(http), caCertUrl: http.caCertUrl.bind(http),
  });
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  render(<MemoryRouter initialEntries={['/add-machine']}><SessionProvider deps={{ mock: false, makeApi: () => api, knownPrincipal: () => ({ id: 'p1', kind: 'person', role: opts.role ?? 'owner' }) }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return { tickets, user: userEvent.setup() };
}

describe('Add a machine', () => {
  it('shows the box certificate fingerprint with download links to the CA route', async () => {
    setup();
    expect(await screen.findByText(CA, {}, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Download certificate/ })).toHaveAttribute('href', '/v1/tls/ca.crt?format=der');
    expect(screen.getByRole('link', { name: /PEM/ })).toHaveAttribute('href', '/v1/tls/ca.crt?format=pem');
  });

  it('makes a ticket with one POST and shows the code and QR once', async () => {
    const { tickets, user } = setup();
    await user.click(await screen.findByRole('button', { name: /Add a device/ }));
    const dialog = await screen.findByRole('dialog');
    await user.click(within(dialog).getByRole('button', { name: /runs apps/ }));
    expect(await within(dialog).findByText('ABCD-EFGH-JKLM')).toBeInTheDocument();
    expect(within(dialog).getByRole('img', { name: /Join code ABCD-EFGH-JKLM/ })).toBeInTheDocument();
    expect(tickets).toEqual([{ role: 'worker' }]);
    await user.click(within(dialog).getByRole('button', { name: 'Done' }));
    await waitFor(() => expect(screen.queryByText('ABCD-EFGH-JKLM')).not.toBeInTheDocument());
  });

  it('uses the hub’s exact v2 QR for a phone and clears it when the dialog closes', async () => {
    const { tickets, user } = setup();
    await user.click(await screen.findByRole('button', { name: /Add a device/ }));
    const dialog = await screen.findByRole('dialog');
    await user.click(within(dialog).getByRole('button', { name: /^Phone Pair/ }));
    const qr = await within(dialog).findByRole('img', { name: 'Phone pairing QR code' });
    const path = qrModules(PHONE_QR).flatMap((row, y) => row.map((on, x) => on ? `M${x} ${y}h1v1h-1z` : '')).join('');
    expect(qr.querySelector('path')).toHaveAttribute('d', path);
    expect(tickets).toEqual([{ role: 'phone' }]);
    expect(within(dialog).queryByText(/install\.sh/)).toBeNull();
    await user.click(within(dialog).getByRole('button', { name: 'Done' }));
    expect(screen.queryByText(PHONE_CODE)).toBeNull();
  });

  it('offers no substitute QR when the hub only makes machine tickets', async () => {
    const { user } = setup({ oldHub: true });
    await user.click(await screen.findByRole('button', { name: /Add a device/ }));
    const dialog = await screen.findByRole('dialog');
    await user.click(within(dialog).getByRole('button', { name: /^Phone Pair/ }));
    expect(await within(dialog).findByText('Phone pairing is not connected yet on this hub.')).toBeVisible();
    expect(within(dialog).queryByRole('img')).toBeNull();
  });

  it('says why when the hub refuses to make a code', async () => {
    const { user } = setup({ ticketFails: true });
    await user.click(await screen.findByRole('button', { name: /Add a device/ }));
    await user.click(within(await screen.findByRole('dialog')).getByRole('button', { name: /runs apps/ }));
    expect(await screen.findByText(/owners only/)).toBeInTheDocument();
  });

  it('sends a waiting join request to its approval card instead of approving it', async () => {
    setup({ joining: [join()] });
    expect(await screen.findByText(/K7Q-2MX/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Approve$/ })).not.toBeInTheDocument();
  });

  it('does not offer a join code to someone who is not an owner', async () => {
    setup({ role: 'adult' });
    expect(await screen.findByText(/Only an owner can make a join code/)).toBeInTheDocument();
    // The page has loaded the mesh (the Machines table is up), so a missing button is not a loading state.
    expect(await screen.findByRole('table', { name: 'Machines on the mesh' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Add a device/ })).not.toBeInTheDocument();
    expect(screen.queryByRole('dialog', { name: 'Add a device' })).not.toBeInTheDocument();
  });
});
