// SPDX-License-Identifier: Apache-2.0
import { ToastProvider } from '@onemind/ui';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { LegacyTeams } from './LegacyTeams';

const auth = vi.hoisted(() => ({ role: 'owner', signOut: vi.fn() }));
vi.mock('../../shell/Shell', () => ({ useShell: () => ({ role: auth.role }) }));
vi.mock('../../session', () => ({ useSignedIn: () => ({ token: 'fixture', mock: false }), useSession: () => auth }));

const response = (body: unknown) => new Response(JSON.stringify(body), {
  headers: { 'content-type': 'application/json', date: 'Mon, 30 Nov 2026 12:00:00 GMT' },
});

const team = {
  name: 'ops', controller: 'agent:lead', scopes: ['apps:read', 'nodes:read'], updated_at: '2026-11-30T12:00:00Z',
  members: [
    { id: 'agent:worker', scopes: ['nodes:read'], budget_per_day: 5, used_24h: 2, session: 's1', approved_by: 'owner' },
    { id: 'agent:other', scopes: ['apps:read'], budget_per_day: 9, used_24h: 0, session: null, approved_by: 'owner' },
  ],
  pending_hires: [{ action_id: 'act-9', member: 'agent:late', scopes: ['nodes:read'], budget_per_day: 4, session: null, requested_by: 'agent:lead' }],
  sessions: [{ session: 's1', members: ['agent:worker'] }, { session: null, members: ['agent:other'] }],
};

function gateway(teams: unknown[]) {
  const calls: { method: string; path: string; body?: unknown }[] = [];
  const fetch = vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url).pathname;
    const method = init?.method ?? 'GET';
    if (path !== '/v1/agents/teams' || method !== 'GET') calls.push({ method, path, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    if (path === '/v1/agents/teams' && method === 'GET') return response({ teams });
    if (path.endsWith('/budget')) return response({ ...team });
    if (method === 'DELETE' && path === '/v1/agents/teams/ops') return response({ name: 'ops', deleted: true });
    return response(team);
  });
  vi.stubGlobal('fetch', fetch);
  return calls;
}

const show = () => render(<MemoryRouter><ToastProvider><LegacyTeams /></ToastProvider></MemoryRouter>);
afterEach(() => { vi.unstubAllGlobals(); auth.role = 'owner'; });

it('says honestly when there are no teams', async () => {
  gateway([]);
  show();
  expect(await screen.findByText(/No agent teams yet/)).toBeTruthy();
});

it('draws the controller, ceiling, members by session and the hire waiting for approval', async () => {
  gateway([team]);
  show();
  expect(await screen.findByText('lead')).toBeTruthy();
  expect(screen.getByText(/Ceiling: apps:read, nodes:read/)).toBeTruthy();
  expect(screen.getByText('Session s1')).toBeTruthy();
  expect(screen.getByText('No session set')).toBeTruthy();
  expect(screen.getByText(/worker: nodes:read\. 2 of 5 requests today/)).toBeTruthy();
  expect(screen.getByRole('link', { name: 'Review hire of late' }).getAttribute('href')).toContain('act-9');
});

it('saves a member budget, removes a member and dissolves a team through the gateway', async () => {
  const calls = gateway([team]);
  show();
  const box = await screen.findByLabelText('Daily budget for worker');
  await userEvent.clear(box);
  await userEvent.type(box, '0');
  await userEvent.click(screen.getByRole('button', { name: 'Save budget for worker' }));
  await waitFor(() => expect(calls).toContainEqual({ method: 'PUT', path: '/v1/agents/teams/ops/members/agent%3Aworker/budget', body: { budget_per_day: 0 } }));
  await userEvent.click(screen.getByRole('button', { name: 'Remove other' }));
  await waitFor(() => expect(calls.some((c) => c.method === 'DELETE' && c.path === '/v1/agents/teams/ops/members/agent%3Aother')).toBe(true));
  await userEvent.click(screen.getByRole('button', { name: 'Dissolve ops' }));
  await waitFor(() => expect(calls.some((c) => c.method === 'DELETE' && c.path === '/v1/agents/teams/ops')).toBe(true));
});

it('creates a team from the form', async () => {
  const calls = gateway([]);
  show();
  await userEvent.type(await screen.findByLabelText(/Team name/), 'ops');
  await userEvent.type(screen.getByLabelText(/Controller agent/), 'agent:lead');
  await userEvent.type(screen.getByLabelText(/Ceiling scopes/), 'nodes:read, apps:read');
  await userEvent.click(screen.getByRole('button', { name: 'Save team' }));
  await waitFor(() => expect(calls).toContainEqual({ method: 'PUT', path: '/v1/agents/teams/ops', body: { controller: 'agent:lead', scopes: ['nodes:read', 'apps:read'] } }));
});

it('is for the owner only', () => {
  auth.role = 'adult';
  gateway([]);
  show();
  expect(screen.getByText(/hub owner manages agent teams/)).toBeTruthy();
});
