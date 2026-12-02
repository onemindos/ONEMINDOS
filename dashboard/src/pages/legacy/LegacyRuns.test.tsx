// SPDX-License-Identifier: Apache-2.0
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { LegacyRuns } from './LegacyRuns';

const auth = vi.hoisted(() => ({ role: 'owner', signOut: vi.fn() }));
vi.mock('../../shell/Shell', () => ({ useShell: () => ({ role: auth.role }) }));
vi.mock('../../session', () => ({ useSignedIn: () => ({ token: 'fixture', mock: false }), useSession: () => auth }));

const response = (body: unknown) => new Response(JSON.stringify(body), {
  headers: { 'content-type': 'application/json', date: 'Mon, 30 Nov 2026 12:00:00 GMT' },
});
const record = (seq: number, kind: string, detail: object = {}, signature = 'verified') => ({ seq, kind, at: '2026-11-30T12:00:00Z', detail, signature });

function gateway(history: Record<string, unknown>) {
  const fetch = vi.fn(async (url: string) => {
    const path = new URL(url).pathname;
    if (path === '/v1/agents/discovered') return response({ connection: 'live', agents: [{ id: 'agent:hermes' }] });
    const match = /^\/v1\/agents\/([^/]+)\/runs$/.exec(path);
    if (match) return response(history[decodeURIComponent(match[1]!)] ?? { state: 'ready', runs: [] });
    throw new Error(`Unexpected request ${path}`);
  });
  vi.stubGlobal('fetch', fetch);
  return fetch;
}

afterEach(() => { auth.role = 'owner'; vi.unstubAllGlobals(); });

it('shows each run with its state, why it failed, and how it was signed', async () => {
  gateway({ legacy: { state: 'ready', runs: [
    { run_id: 'r2', agent: 'legacy', started_at: '2026-11-30T12:05:00Z', state: 'failed', reason: 'gateway_restarted',
      records: [record(3, 'prompt'), record(4, 'outcome', { outcome: 'failed' })] },
    { run_id: 'r1', agent: 'legacy', started_at: '2026-11-30T12:00:00Z', state: 'completed', reason: null,
      records: [record(1, 'prompt'), record(2, 'chunk', { chunks: 2, characters: 11 }, 'unsigned')] },
  ] } });
  render(<LegacyRuns />);
  expect(await screen.findByText('Failed')).toBeInTheDocument();
  expect(screen.getByText('Completed')).toBeInTheDocument();
  expect(screen.getByText('The hub restarted while it ran. It was not retried.')).toBeInTheDocument();
  expect(screen.getByText(/2 steps, 2 reply chunks/)).toHaveTextContent('Not signed');
  expect(screen.getAllByText(/Signed by the hub/)).toHaveLength(2);
});

it('says so when there are no runs or the ledger cannot be read, and reads another agent on request', async () => {
  const fetch = gateway({ hermes: { state: 'unavailable', runs: [] } });
  render(<LegacyRuns />);
  expect(await screen.findByText('No runs recorded for legacy yet.')).toBeInTheDocument();
  await userEvent.setup().selectOptions(await screen.findByRole('combobox', { name: /Agent/ }), 'hermes');
  expect(await screen.findByText('The run ledger cannot be read right now.')).toBeInTheDocument();
  expect(fetch.mock.calls.map(([url]) => new URL(url).pathname)).toContain('/v1/agents/hermes/runs');
});

it('is for the owner of a connected hub only', () => {
  auth.role = 'adult';
  const fetch = gateway({});
  render(<LegacyRuns />);
  expect(screen.getByText(/owner reads agent runs/)).toBeInTheDocument();
  expect(fetch).not.toHaveBeenCalled();
});
