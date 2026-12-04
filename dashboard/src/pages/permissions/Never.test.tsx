// SPDX-License-Identifier: Apache-2.0
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { PermissionsPage } from './PermissionsPage';

const shell = vi.hoisted(() => ({ role: 'owner' as string | undefined }));
const webauthn = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock('../../session', () => ({
  useSession: () => ({ signOut: vi.fn() }),
  useSignedIn: () => ({ token: 'owner-session', signIn: vi.fn(), api: { logout: vi.fn() }, principal: { id: 'u-owner', kind: 'person', role: 'owner' }, anon: {} }),
}));
vi.mock('../../shell/Shell', () => ({ useShell: () => ({ role: shell.role }) }));
vi.mock('../../lib/webauthn', () => ({ webauthnSupported: () => true, getPasskey: webauthn.get }));

type Call = { method: string; path: string; body?: unknown; step: string | null };
let calls: Call[] = [];
let denies: Array<Record<string, unknown>> = [];

beforeEach(() => {
  shell.role = 'owner';
  calls = [];
  webauthn.get.mockReset();
  webauthn.get.mockResolvedValue({ id: 'cred' });
  denies = [{ id: 'den_1', principal: 'agent:helper', action_type: null, tier: 'T3', reason: 'never delete', created_by: { id: 'owner' }, created_at: '2026-11-01T00:00:00Z' }];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit) => {
    const call = { method: init.method ?? 'GET', path: new URL(url).pathname, body: init.body ? JSON.parse(String(init.body)) : undefined,
      step: new Headers(init.headers).get('OneMind-Step-Up') };
    calls.push(call);
    if (call.path === '/v1/auth/step-up/options') return Response.json({ challenge_id: 's', challenge: 'c1', expires_at: '2099-01-01T00:00:00Z', required_level: 'L2', grace: false, publicKey: { challenge: 'y' } });
    if (call.path === '/v1/auth/step-up') return Response.json({ step_up: 'grant-1', expires_at: '2099-01-01T00:02:00Z', level: 'L2' });
    if (call.path === '/v1/approval-denies' && call.method === 'GET') return Response.json(denies);
    if (call.path === '/v1/approval-denies' && call.method === 'POST') {
      const row = { id: 'den_2', created_by: { id: 'owner' }, created_at: '2026-11-02T00:00:00Z', action_type: null, tier: null, reason: null, ...(call.body as object) };
      denies = [...denies, row];
      return Response.json(row, { status: 201 });
    }
    if (call.method === 'DELETE') {
      if (call.step !== 'grant-1') return Response.json({ error: 'unauthenticated', message: 'needs L2', reason: 'step_up_required',
        details: [{ step_up: { op: 'approvals.denies.delete', target: call.path.split('/').pop(), body: {}, required_level: 'L2' } }] }, { status: 401 });
      denies = [];
      return new Response(null, { status: 204 });
    }
    if (call.path === '/v1/agents') return Response.json([{ id: 'helper', budget_per_day: 1, used_24h: 0, pending_approvals: 0, cancelled: false }]);
    if (call.path === '/v1/actions') return Response.json([]);
    return Response.json({ error: 'not_found', message: 'no' }, { status: 404 });
  }));
});
afterEach(() => vi.unstubAllGlobals());

const page = () => render(
  <MemoryRouter initialEntries={['/settings/permissions/never']}>
    <Routes><Route path="/settings/:section/:tab?/:item?" element={<PermissionsPage />} /></Routes>
  </MemoryRouter>,
);

it('lists never rules in words and adds one for a request type with no passkey', async () => {
  page();
  expect(await screen.findByText(/may never: Deleting things \(T3\)/)).toBeVisible();
  const user = userEvent.setup();
  await user.type(screen.getByLabelText('Who'), 'agent:helper');
  await user.click(screen.getByLabelText('One request type'));
  await user.type(screen.getByLabelText('Request type'), 'app.install');
  await user.type(screen.getByLabelText('Why (optional)'), 'ask me');
  await user.click(screen.getByRole('button', { name: 'Add never rule' }));
  expect(await screen.findByRole('status')).toHaveTextContent('helper can no longer have that approved without you.');
  expect(calls.find((c) => c.method === 'POST')!.body).toEqual({ principal: 'agent:helper', action_type: 'app.install', reason: 'ask me' });
  expect(webauthn.get).not.toHaveBeenCalled();
  expect(await screen.findByText(/may never: app.install/)).toBeVisible();
  expect(screen.getByLabelText('Who')).toHaveValue(''); // cleared, so a second press sends nothing twice
  expect(screen.getByLabelText('Request type')).toHaveValue('');
  expect(screen.getByLabelText('Why (optional)')).toHaveValue('');
});

it('keeps the form when adding fails', async () => {
  const real = fetch;
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit) => (init.method === 'POST'
    ? Response.json({ error: 'permission_denied', message: 'not yours' }, { status: 403 }) : real(url, init))));
  page();
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText('Who'), 'agent:other');
  await user.click(screen.getByRole('button', { name: 'Add never rule' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('You are not allowed to change this.');
  expect(screen.getByLabelText('Who')).toHaveValue('agent:other');
});

it('removing one loosens: it asks first, and nothing is sent on Cancel', async () => {
  page();
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Remove: helper may never Deleting things (T3)' }));
  const dialog = screen.getByRole('alertdialog');
  expect(dialog).toHaveTextContent('Allow helper to have Deleting things (T3) approved again?');
  await user.click(screen.getByRole('button', { name: 'Cancel' }));
  expect(screen.queryByRole('alertdialog')).toBeNull();
  expect(calls.filter((c) => c.method === 'DELETE')).toHaveLength(0);
  expect(screen.getByText(/may never: Deleting things \(T3\)/)).toBeVisible();
});

it('does not offer Remove to anyone but the owner', async () => {
  shell.role = 'adult';
  page();
  expect(await screen.findByText(/may never: Deleting things \(T3\)/)).toBeVisible();
  expect(screen.queryByRole('button', { name: /^Remove/ })).toBeNull();
});

it('removing one needs the proven key (L2): it asks first, then the gateway asks, and the DELETE is sent again with the grant', async () => {
  page();
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Remove: helper may never Deleting things (T3)' }));
  expect(screen.getByRole('alertdialog')).toHaveTextContent('proven key (L2)');
  await user.click(screen.getByRole('button', { name: 'Remove with proven key' }));
  expect(await screen.findByRole('status')).toHaveTextContent('Removed the rule for helper.');
  expect(calls.filter((c) => c.method === 'DELETE').map((c) => c.step)).toEqual([null, 'grant-1']);
  expect(screen.getByText('No never rules yet.')).toBeVisible();
});

it('a removal whose key was not used removes nothing and says so', async () => {
  webauthn.get.mockRejectedValue(Object.assign(new Error('cancelled'), { name: 'NotAllowedError' }));
  page();
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Remove: helper may never Deleting things (T3)' }));
  await user.click(screen.getByRole('button', { name: 'Remove with proven key' }));
  expect(await screen.findByRole('alert')).toBeVisible();
  expect(calls.filter((c) => c.method === 'DELETE').map((c) => c.step)).toEqual([null]);
  expect(denies).toHaveLength(1);
});
