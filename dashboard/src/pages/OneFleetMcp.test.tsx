// SPDX-License-Identifier: Apache-2.0
// OneFleet and OneMCP against a recorded gateway: real screens, real SDK, answers shaped like the gateway's
// (core/onemind_core/fleet.py, core/onemind_core/mcp/manage.py).
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../App';
import { DEMO_TOKENS } from '../api/fixtures';
import { MockApi } from '../api/mock';
import { SessionProvider } from '../session';

function mount(token: string, route: string) {
  window.sessionStorage.setItem('onemind.token', token);
  return render(<MemoryRouter initialEntries={[route]}><SessionProvider deps={{ mock: false, makeApi: () => new MockApi(token), knownPrincipal: () => DEMO_TOKENS[token] }}><App mock={false} /></SessionProvider></MemoryRouter>);
}
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });
type Call = { path: string; method: string; body?: Record<string, unknown> };

const fleet = {
  members: [
    { id: 'node:w1', kind: 'node', name: 'box-w1', role: 'worker', health: 'online', last_seen: '2026-12-06T10:00:00Z', detail: 'x86_64-efi · amd64',
      os: { version: '1.2.0', channel: 'stable', update_state: 'idle', available_version: '1.3.0' }, rollout: null, location: null,
      actions: [{ id: 'os.update.install', label: 'Update to 1.3.0', kind: 'request', type: 'os.update.install', params: { node_id: 'w1', version: '1.3.0' }, method: null, path: null, body: null, confirm: null }] },
    { id: 'device:d1', kind: 'integration_device', name: 'Rover', role: 'rover', health: 'offline', last_seen: null, detail: 'acme',
      os: null, rollout: null, location: { latitude: 40.7128, longitude: -74.006, accuracy_m: 5, source: 'device' },
      actions: [{ id: 'device.remove', label: 'Remove this device', kind: 'direct', type: null, params: null, method: 'DELETE', path: '/v1/integration-devices/d1', body: null, confirm: null }] },
  ],
  counts: { node: 1, integration_device: 1, online: 1, total: 2 }, versions: [{ version: '1.2.0', count: 1 }], active_rollout_id: null,
  sources: [{ name: 'rollouts', state: 'ok' }, { name: 'mesh', state: 'off' }],
};
const overview = {
  server: { endpoint: '/mcp', protocol_versions: ['2026-07-28', '2025-06-18'], transports: ['Streamable HTTP (POST /mcp)', 'stdio: onemind mcp'], instructions: '' },
  tools: [
    { name: 'list_nodes', title: 'List nodes', source: 'core', app_id: null, effect: 'read', scope: 'nodes:read', available: true, enabled: true, disabled_at: null, disabled_by: null },
    { name: 'get_node', title: 'Get node', source: 'core', app_id: null, effect: 'read', scope: 'nodes:read', available: true, enabled: false, disabled_at: '2026-12-06T09:00:00Z', disabled_by: 'owner' },
  ],
  agents: [{ id: 'hermes', source: 'file', names: ['hermes'], scopes: ['instance:read', 'nodes:read'], tools: ['list_nodes'], last_used_at: null }],
  kill_switch: false,
};
const calls = [{ seq: 9, ts: '2026-12-06T10:00:00Z', event: 'mcp.call', agent: 'hermes', tool: 'list_nodes', outcome: 'ok' }];

function gateway(log: Call[]) {
  vi.stubGlobal('fetch', vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    const path = new URL(String(url)).pathname;
    const method = init?.method ?? 'GET';
    if (method !== 'GET') log.push({ path, method, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    if (path === '/v1/fleet') return json(fleet);
    if (path === '/v1/os/fleet') return json({ machines: [], versions: [], active_rollout_id: null });
    if (path === '/v1/os/rollouts') return json([]);
    if (path === '/v1/actions' && method === 'POST') { const b = JSON.parse(String(init!.body)); return json({ id: 'act_9', type: b.type, params: b.params, state: 'awaiting_approval' }, 201); }
    if (path === '/v1/integration-devices/d1' && method === 'DELETE') return new Response(null, { status: 204 });
    if (path === '/v1/mcp/overview') return json(overview);
    if (path === '/v1/mcp/calls') return json(calls);
    if (path.endsWith('/disable')) return json({ tool: 'list_nodes', enabled: false });
    if (path.endsWith('/enable')) return json({ id: 'act_on', type: 'mcp.tool.enable', state: 'awaiting_approval' }, 202);
    return json({ error: 'not_found', message: path }, 404);
  }));
}
afterEach(() => vi.unstubAllGlobals());

it('OneFleet lists every member with health, version and location, and only files the update as a request', async () => {
  const log: Call[] = [];
  gateway(log);
  mount('owner-demo', '/onefleet');
  const list = await screen.findByRole('list', { name: 'Fleet members' });
  expect(within(list).getByText('box-w1')).toBeInTheDocument();
  expect(within(list).getByText(/1\.2\.0 · idle · 1\.3\.0 on offer/)).toBeInTheDocument();
  expect(within(list).getByText(/40\.7128, -74\.0060 \(±5 m\) · from the device/)).toBeInTheDocument();
  expect(screen.getByText(/Not in this list: mesh is off/)).toBeInTheDocument();
  const u = userEvent.setup();
  await u.click(within(list).getByRole('button', { name: 'Ask: Update to 1.3.0' }));
  expect(await screen.findByText(/Update to 1.3.0: box-w1: waiting for an owner/)).toBeInTheDocument();
  expect(log).toHaveLength(1);
  expect(log[0]!.body).toMatchObject({ type: 'os.update.install', params: { node_id: 'w1', version: '1.3.0' }, idempotency_key: expect.any(String) });
  expect(log.some((c) => c.path.includes('approve'))).toBe(false);
  expect(screen.getByRole('link', { name: 'Open it in Approvals' })).toHaveAttribute('href', '/approvals?highlight=act_9');
  // A direct action asks first, then makes the device's own call.
  await u.click(within(list).getByRole('button', { name: 'Remove this device' }));
  await u.click(await screen.findByRole('button', { name: 'Yes, do it' }));
  expect(await screen.findByText('Remove this device: Rover. Done.')).toBeInTheDocument();
  expect(log[1]).toMatchObject({ path: '/v1/integration-devices/d1', method: 'DELETE' });
});

it('OneMCP shows the server, tools, what each agent sees and the calls; switching on only files a request', async () => {
  const log: Call[] = [];
  gateway(log);
  mount('owner-demo', '/onemcp');
  const tools = await screen.findByRole('list', { name: 'MCP tools' });
  expect(within(tools).getByText('list_nodes')).toBeInTheDocument();
  expect(screen.getByText(/onemind mcp config claude-code/)).toBeInTheDocument();
  expect(within(screen.getByRole('list', { name: 'MCP agents' })).getByText(/sees 1 tool/)).toBeInTheDocument();
  expect(within(await screen.findByRole('list', { name: 'MCP calls' })).getByText('list_nodes')).toBeInTheDocument();
  const u = userEvent.setup();
  await u.click(within(tools).getByRole('button', { name: 'Switch off' }));
  expect(log[0]).toMatchObject({ path: '/v1/mcp/tools/list_nodes/disable', method: 'POST' });
  await u.click(within(tools).getByRole('button', { name: 'Ask to switch on' }));
  expect(await screen.findByText(/Switching get_node on: waiting for an owner/)).toBeInTheDocument();
  expect(log[1]).toMatchObject({ path: '/v1/mcp/tools/get_node/enable', method: 'POST' });
  expect(log.some((c) => c.path.includes('approve'))).toBe(false);
});
