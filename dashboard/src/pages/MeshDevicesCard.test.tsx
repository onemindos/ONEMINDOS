// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { OneMind } from '@onemind/sdk';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { DEMO_TOKENS } from '../api/fixtures';
import { MockApi } from '../api/mock';
import { SessionProvider } from '../session';
import { MeshDevicesCard } from './MeshDevicesCard';

// A fake hub for /v1/mesh/devices* that follows core/onemind_core/mesh_devices.py. The key is made up here.
const KEY = 'made-up-test-key-not-from-any-box';
function response(value: unknown, code = 200) {
  return new Response(code === 204 ? null : JSON.stringify(value), { status: code, headers: { 'content-type': 'application/json' } });
}

type Call = { method: string; path: string; body?: unknown; idem: string | null };

function hub(state: { mesh: 'on' | 'off'; pending: boolean }) {
  const calls: Call[] = [];
  const fetch = vi.fn(async (input: string | URL | Request, init?: RequestInit) => {
    const req = new Request(input, init);
    const path = new URL(req.url).pathname;
    const body = req.method === 'GET' || req.method === 'DELETE' ? undefined : await req.json();
    calls.push({ method: req.method, path, body, idem: req.headers.get('Idempotency-Key') });
    if (req.method === 'GET' && path === '/v1/mesh/devices') {
      return response({
        mesh: state.mesh, control: state.mesh === 'on' ? 'up' : 'off',
        devices: state.mesh === 'on' ? [{ id: '7', label: 'Pixel', person_id: 'owner', online: true, mine: true }] : [],
        pending_keys: state.pending ? [{ action_id: 'act_1', label: 'Laptop', expires_at: '2026-12-02T10:10:00Z' }] : [],
      });
    }
    if (req.method === 'POST' && path === '/v1/mesh/devices') {
      return response({ id: 'act_2', type: 'mesh.device.add', state: 'awaiting_approval', params: body }, 202);
    }
    if (req.method === 'POST' && path === '/v1/mesh/devices/key') {
      state.pending = false;
      return response({ action_id: 'act_1', label: 'Laptop', user: 'person-owner', control_url: 'https://control.onemind.internal:8444', auth_key: KEY, expires_at: '2026-12-02T10:10:00Z' });
    }
    if (req.method === 'DELETE') return response(null, 204);
    return response({ error: 'not_found', message: 'no such route' }, 404);
  });
  return { calls, client: new OneMind({ baseUrl: 'http://hub.test', token: 'owner-test', fetch, retries: 0 }) };
}

afterEach(() => vi.restoreAllMocks());

function show(client: OneMind) {
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  render(<MemoryRouter><SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'), knownPrincipal: () => DEMO_TOKENS['owner-demo'] }}><MeshDevicesCard client={client} /></SessionProvider></MemoryRouter>);
}

it('with the mesh off says how to turn it on and offers no Add button', async () => {
  const { client, calls } = hub({ mesh: 'off', pending: false });
  show(client);
  expect(await screen.findByText(/The mesh is not on/)).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Add a device' })).not.toBeInTheDocument();
  expect(calls.every((c) => c.method === 'GET')).toBe(true);
});

it('"Add a device" files mesh.device.add with an idempotency key; nothing else is sent', async () => {
  const { client, calls } = hub({ mesh: 'on', pending: false });
  const user = userEvent.setup();
  show(client);
  const table = within(await screen.findByRole('table', { name: 'Mesh devices' }));
  expect(table.getByText('Pixel')).toBeInTheDocument();
  expect(table.getByText('You')).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Add a device' }));
  const submit = screen.getByRole('button', { name: 'Ask to add this device' });
  expect(submit).toBeDisabled(); // a name is needed first
  await user.type(screen.getByLabelText('Device name'), 'Galaxy S24');
  await user.click(submit);
  expect(await screen.findByText(/Request filed\. Once an owner approves it on the Approvals screen, collect the one-time key for Galaxy S24/)).toBeInTheDocument();
  const filed = calls.filter((c) => c.method === 'POST');
  expect(filed).toHaveLength(1);
  expect(filed[0]).toMatchObject({ path: '/v1/mesh/devices', body: { label: 'Galaxy S24', method: 'auth_key' } });
  expect(filed[0]?.idem).toBeTruthy();
});

it('an iPhone is added by the auth id it shows', async () => {
  const { client, calls } = hub({ mesh: 'on', pending: false });
  const user = userEvent.setup();
  show(client);
  await user.click(await screen.findByRole('button', { name: 'Add a device' }));
  await user.type(screen.getByLabelText('Device name'), 'iPhone');
  await user.selectOptions(screen.getByLabelText('What kind of device'), 'register');
  const submit = screen.getByRole('button', { name: 'Ask to add this device' });
  await user.type(screen.getByLabelText('Auth id shown on the device'), 'short');
  expect(submit).toBeDisabled(); // not a Headscale auth id
  await user.clear(screen.getByLabelText('Auth id shown on the device'));
  await user.type(screen.getByLabelText('Auth id shown on the device'), 'pending-iphone');
  await user.click(submit);
  await screen.findByText(/iPhone joins the mesh/);
  expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ label: 'iPhone', method: 'register', auth_id: 'pending-iphone' });
});

it('an approved key is shown once on request, then hidden; revoking and removing send keyed DELETEs', async () => {
  const { client, calls } = hub({ mesh: 'on', pending: true });
  const user = userEvent.setup();
  show(client);
  expect(await screen.findByText(/A one-time key for/)).toBeInTheDocument();
  expect(screen.queryByText(KEY)).not.toBeInTheDocument(); // never fetched until asked for
  await user.click(screen.getByRole('button', { name: 'Show the key for Laptop' }));
  expect(await screen.findByText(KEY)).toBeInTheDocument();
  expect(screen.getByRole('img', { name: 'One-time key for Laptop' })).toBeInTheDocument();
  expect(screen.getByText('https://control.onemind.internal:8444')).toBeInTheDocument();
  expect(calls.filter((c) => c.path === '/v1/mesh/devices/key')).toHaveLength(1);
  await user.click(screen.getByRole('button', { name: 'I have entered it, hide the key' }));
  expect(screen.queryByText(KEY)).not.toBeInTheDocument();

  vi.spyOn(window, 'confirm').mockReturnValue(true);
  await user.click(screen.getByRole('button', { name: 'Remove Pixel' }));
  await screen.findByText('Pixel was taken off the mesh.');
  const del = calls.find((c) => c.method === 'DELETE');
  expect(del).toMatchObject({ path: '/v1/mesh/devices/7' });
  expect(del?.idem).toBeTruthy();
  await waitFor(() => expect(calls.filter((c) => c.method === 'GET').length).toBeGreaterThan(1)); // the list reloads
});

it('a refused remove changes nothing when the owner says no in the confirm', async () => {
  const { client, calls } = hub({ mesh: 'on', pending: true });
  const user = userEvent.setup();
  show(client);
  vi.spyOn(window, 'confirm').mockReturnValue(false);
  await user.click(await screen.findByRole('button', { name: 'Remove Pixel' }));
  expect(calls.some((c) => c.method === 'DELETE')).toBe(false);
  await user.click(screen.getByRole('button', { name: 'Revoke the key for Laptop' }));
  await screen.findByText('The key for Laptop was revoked.');
  const del = calls.find((c) => c.method === 'DELETE');
  expect(del).toMatchObject({ path: '/v1/mesh/devices/key/act_1' });
  expect(del?.idem).toBeTruthy();
});
