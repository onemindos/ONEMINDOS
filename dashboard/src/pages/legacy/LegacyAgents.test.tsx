// SPDX-License-Identifier: Apache-2.0
import { ToastProvider } from '@onemind/ui';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { LegacyAgents } from './LegacyAgents';

const auth = vi.hoisted(() => ({ role: 'owner', signOut: vi.fn() }));
vi.mock('../../shell/Shell', () => ({ useShell: () => ({ role: auth.role }) }));
vi.mock('../../session', () => ({ useSignedIn: () => ({ token: 'fixture', mock: false }), useSession: () => auth }));

const agent = {
  id: 'agent:hermes-agent', registration: 'a'.repeat(64), first_seen: '2026-11-30T12:00:00Z', last_seen: '2026-11-30T12:00:00Z',
  signal: 'heartbeat', state: 'asks_to_join', scopes: ['nodes:read'], credential_issued: false,
};
const response = (body: unknown) => new Response(JSON.stringify(body), {
  headers: { 'content-type': 'application/json', date: 'Mon, 30 Nov 2026 12:00:00 GMT' },
});

const candidate = {
  nkey: `U${'A'.repeat(55)}`, pairing_code: 'TGAB-6R7V', first_seen: '2026-11-30T12:00:00Z', expires_at: '2026-11-30T12:15:00Z',
  last_heartbeat: null, heartbeat_subject: `agents.hb.lobby.U${'A'.repeat(55)}.*`,
};
const lobbyOff = { enabled: false, open: false, ttl_seconds: 900, limit: 16, candidates: [] };
let lobby: Record<string, unknown> = lobbyOff;
let nodes: Record<string, unknown>[] = [];
let filedAction: Record<string, unknown> | undefined;

function gateway(joined = false, extra: Record<string, unknown> = {}) {
  let agents = [{ ...agent, state: joined ? 'joined' : agent.state, ...extra }];
  let stop: Record<string, unknown> | undefined;
  let attempts = 0;
  const fetch = vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url).pathname;
    if (path === '/v1/agents/discovered') return response({ connection: 'live', agents });
    if (path === '/v1/agents/lobby') return response(lobby);
    if (path === '/v1/nodes') return response(nodes);
    if (path === '/v1/agents/lobby/approve' && init?.method === 'POST') {
      lobby = { ...lobby, candidates: [] };
      return response({ id: JSON.parse(String(init.body)).name, nkey: candidate.nkey });
    }
    if (path === '/v1/instance') return response({ name: 'Fixture hub' });
    if (path === '/v1/actions' && init?.method === 'POST') filedAction = JSON.parse(String(init.body));
    if (path === '/v1/actions') return response(init?.method === 'POST' ? { id: 'act_1', state: 'awaiting_approval' } : []);
    if (path === '/v1/stop' && init?.method === 'POST') {
      stop = { ...JSON.parse(String(init.body)), id: 'stop_1', active: true, targets: [{ kind: 'nats', status: 'unconfirmed' }] };
      agents = []; // discovery no longer hears it
      return response(stop);
    }
    if (path === '/v1/stop') return response(stop ? [stop] : []);
    if (path === '/v1/stop/stop_1' && init?.method === 'DELETE') {
      stop = { ...stop, active: false };
      return response(stop);
    }
    if (path === '/v1/agents/agent%3Ahermes-agent/nats-key' && init?.method === 'DELETE') {
      agents = [];
      return response({ nkey: null, disconnect_confirmed: ++attempts === 2 });
    }
    throw new Error(`Unexpected request ${init?.method} ${path}`);
  });
  vi.stubGlobal('fetch', fetch);
  return fetch;
}

function mount() {
  render(<MemoryRouter><ToastProvider><LegacyAgents /></ToastProvider></MemoryRouter>);
  return userEvent.setup();
}

afterEach(() => { auth.role = 'owner'; lobby = lobbyOff; nodes = []; filedAction = undefined; vi.unstubAllGlobals(); });

it('says unknown keys are refused when the lobby is off', async () => {
  gateway();
  mount();
  expect(await screen.findByText('Unknown agent keys are refused on this hub (the lobby needs the NATS auth callout).')).toBeInTheDocument();
});

it('approves a waiting key with the code the agent shows and a name', async () => {
  lobby = { ...lobbyOff, enabled: true, open: true, candidates: [candidate] };
  const fetch = gateway();
  const user = mount();
  expect(await screen.findByText(/no heartbeat yet/)).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Approve TGAB-6R7V' }));
  const dialog = within(screen.getByRole('dialog', { name: 'Approve an unknown agent' }));
  expect(dialog.getByRole('button', { name: 'Approve' })).toBeDisabled();
  await user.type(dialog.getByLabelText('Pairing code from the agent'), 'tgab 6r7v');
  await user.type(dialog.getByLabelText('Agent name (a-z, 0-9, _ and -)'), 'newbie');
  await user.click(dialog.getByRole('button', { name: 'Approve' }));
  expect(await screen.findByText('No unknown agent is waiting.')).toBeInTheDocument();
  const posted = fetch.mock.calls.find(([url, init]) => new URL(url).pathname === '/v1/agents/lobby/approve' && init?.method === 'POST');
  expect(JSON.parse(String(posted?.[1]?.body))).toEqual({ pairing_code: 'tgab 6r7v', name: 'agent:newbie' });
});

it('shows the lobby closed while agents are stopped', async () => {
  lobby = { ...lobbyOff, enabled: true, open: false };
  gateway();
  mount();
  expect(await screen.findByText('The lobby is closed while agents are stopped.')).toBeInTheDocument();
  expect(screen.getByText('No unknown agent is waiting.')).toBeInTheDocument();
});

it('files the selected scopes and limits for owner approval', async () => {
  const fetch = gateway();
  const user = mount();
  await user.click(await screen.findByRole('button', { name: 'Review access for hermes-agent' }));
  const dialog = within(screen.getByRole('dialog', { name: 'Access for hermes-agent' }));
  await user.click(dialog.getByRole('checkbox', { name: 'Read nodes' }));
  await user.click(dialog.getByRole('checkbox', { name: 'Request starting apps' }));
  await user.type(dialog.getByLabelText('App IDs (comma separated)'), 'ntfy');
  await user.click(dialog.getByRole('button', { name: 'Send to Approvals' }));
  expect(await dialog.findByRole('link', { name: 'Review in Approvals' })).toHaveAttribute('href', '/approvals?highlight=act_1');
  const calls = fetch.mock.calls.filter(([, init]) => init?.method === 'POST');
  expect(calls).toHaveLength(1);
  expect(new URL(calls[0]![0]).pathname).toBe('/v1/actions');
  expect(JSON.parse(String(calls[0]![1]?.body))).toMatchObject({
    type: 'agent.join', params: { agent_id: agent.id, registration: agent.registration,
      scopes: ['actions:request:app.start', 'instance:read', 'nodes:read'], apps: ['ntfy'], places: [] },
  });
});

it('shows the bus subjects a bound key asks to join on', async () => {
  gateway(false, { binding: { harness: 'hermes', owner: 'zeus', instance: '*' } });
  const user = mount();
  const text = 'Bus subjects agents.*.hermes.zeus.* (every session)';
  expect(await screen.findByText(text)).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Review access for hermes-agent' }));
  const dialog = within(screen.getByRole('dialog', { name: 'Access for hermes-agent' }));
  expect(dialog.getByText(`${text}. This approval covers only this key on these subjects.`)).toBeInTheDocument();
});

it('shows no bus subjects for a key registered before MH-3', async () => {
  gateway();
  mount();
  expect(await screen.findByRole('button', { name: 'Review access for hermes-agent' })).toBeInTheDocument();
  expect(screen.queryByText(/^Bus subjects/)).not.toBeInTheDocument();
});

it('pauses just one agent and keeps a scoped Resume after its heartbeat disappears', async () => {
  const fetch = gateway(true);
  const user = mount();
  await user.click(await screen.findByRole('button', { name: 'Pause hermes-agent' }));
  expect(await screen.findByText('The gateway is paused for this agent. The broker cutoff is unconfirmed.')).toBeInTheDocument();
  const paused = fetch.mock.calls.find(([, init]) => init?.method === 'POST');
  expect(JSON.parse(String(paused?.[1]?.body))).toEqual({ scope: { kind: 'started_by', id: agent.id }, level: 'pause', duration: 'until_resumed' });
  await user.click(screen.getByRole('button', { name: 'Discover agents' }));
  await user.click(await screen.findByRole('button', { name: 'Resume hermes-agent' }));
  expect(await screen.findByText('Pause cleared for hermes-agent.')).toBeInTheDocument();
  expect(fetch.mock.calls.some(([url, init]) => new URL(url).pathname === '/v1/stop/stop_1' && init?.method === 'DELETE')).toBe(true);
});

it('keeps a revoke unconfirmed until the broker readback verifies the cutoff', async () => {
  const fetch = gateway(true);
  const user = mount();
  await user.click(await screen.findByRole('button', { name: 'Revoke hermes-agent' }));
  expect(fetch.mock.calls.some(([, init]) => init?.method === 'DELETE')).toBe(false);
  await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Revoke access' }));
  expect(await screen.findByText('Broker cutoff unconfirmed')).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Retry broker cutoff for hermes-agent' }));
  expect(await screen.findByText('The hub confirmed that the broker disconnected this agent.')).toBeInTheDocument();
});

it('does not query the owner registry for another household role', () => {
  auth.role = 'adult';
  const fetch = gateway();
  mount();
  expect(screen.getByText('The hub owner manages agents on a connected hub.')).toBeInTheDocument();
  expect(fetch).not.toHaveBeenCalled();
});

const studio = { node_id: 'box-1', hostname: 'studio', presence: 'online', status: 'online', last_seen: '2026-11-30T12:00:00Z',
  agents_found: [{ harness: 'claude', via: 'login_shell' }, { harness: 'codex', via: 'path' }] };

it('says honestly that no agent program was found', async () => {
  nodes = [{ ...studio, agents_found: undefined }];
  gateway();
  mount();
  expect(await screen.findByText('No agent program was found on your machines.')).toBeInTheDocument();
});

it('lists programs found on a machine and files an approval for Connect, never connecting by itself', async () => {
  nodes = [studio, { ...studio, node_id: 'box-2', hostname: 'nas', presence: 'offline', agents_found: [{ harness: 'hermes', via: 'path' }] }];
  gateway();
  const user = mount();
  expect(await screen.findByText('claude: found, not connected (on the login shell path)')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Connect hermes on nas' })).toBeDisabled();
  expect(filedAction).toBeUndefined();
  await user.click(screen.getByRole('button', { name: 'Connect claude on studio' }));
  expect(await screen.findByRole('link', { name: 'Review approval for claude on studio' })).toBeInTheDocument();
  expect(filedAction).toMatchObject({ type: 'agent.connect', params: { node_id: 'box-1', harness: 'claude' } });
  expect(screen.getByRole('button', { name: 'Connect codex on studio' })).toBeEnabled();
});

it('lists a waiting key under Asking to join with its pairing code and an unknown-key badge', async () => {
  lobby = { ...lobbyOff, enabled: true, open: true, candidates: [candidate] };
  gateway(false, { trust: 'claimed' });
  mount();
  const asking = within(await screen.findByRole('region', { name: 'Asking to join' }));
  expect(await asking.findByText(/Code TGAB-6R7V/)).toBeInTheDocument();
  expect(asking.getByText('Unknown key')).toBeInTheDocument();
  expect(asking.getByText('Claimed, not proven')).toBeInTheDocument();
});

it('groups joined agents by machine and splits Allowed, Ask first and Off grid with physical locked', async () => {
  gateway(true, { trust: 'verified', scopes: ['nodes:read', 'actions:request:app.start'], binding: { harness: 'hermes', owner: 'workstation', instance: 'main' } });
  mount();
  const machine = within(await screen.findByRole('region', { name: 'Machine workstation' }));
  expect(machine.getByText('Verified')).toBeInTheDocument();
  const access = within(machine.getByLabelText('Access'));
  expect(access.getByText('Read nodes')).toBeInTheDocument();
  expect(access.getByText('Request starting apps')).toBeInTheDocument();
  expect(access.getByText('Read apps')).toBeInTheDocument();
  expect(access.getByText('Locked: a person always approves.')).toBeInTheDocument();
  expect(screen.queryByRole('region', { name: 'Asking to join' })?.textContent).not.toContain('hermes-agent');
});

it('says honestly when nothing has joined and a key without a binding has no machine', async () => {
  gateway(true, { binding: null });
  mount();
  expect(await screen.findByRole('region', { name: 'Machine Machine not reported' })).toBeInTheDocument();
});
