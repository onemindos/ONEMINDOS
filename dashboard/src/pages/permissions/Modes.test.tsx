// SPDX-License-Identifier: Apache-2.0
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { toRoute } from '../../shell/routes';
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
let modes: Array<Record<string, unknown>> = [];

const mode = (principal: string, m: string, own = true, passkey = true) =>
  ({ principal, mode: m, own, household_default: 'ask', owner_passkey: passkey, set_by: null, set_at: null, reason: null });

function gateway(put: (c: Call) => Response) {
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit) => {
    const path = new URL(url).pathname;
    const call = { method: init.method ?? 'GET', path, body: init.body ? JSON.parse(String(init.body)) : undefined,
      step: new Headers(init.headers).get('OneMind-Step-Up') };
    calls.push(call);
    if (path === '/v1/auth/step-up/options') return Response.json({ challenge_id: 's', challenge: 'c1', expires_at: '2099-01-01T00:00:00Z', required_level: 'L2', grace: false, publicKey: { challenge: 'y' } });
    if (path === '/v1/auth/step-up') return Response.json({ step_up: 'grant-1', expires_at: '2099-01-01T00:02:00Z', level: 'L2' });
    if (call.method === 'PUT') return put(call);
    if (path === '/v1/permission-modes') return Response.json(modes);
    if (path.startsWith('/v1/permission-modes/')) { const key = decodeURIComponent(path.slice('/v1/permission-modes/'.length)); return Response.json(modes.find((m) => m.principal === key) ?? mode(key, 'ask', false)); }
    if (path === '/v1/agents') return Response.json([{ id: 'notes-helper', budget_per_day: 50, used_24h: 0, pending_approvals: 0, cancelled: false }]);
    if (path === '/v1/users') return Response.json([{ id: 'u-owner', display_name: 'Sam', role: 'owner' }, { id: 'u-kid', display_name: 'Robin', role: 'child' }]);
    return Response.json({ error: 'not_found', message: 'no' }, { status: 404 });
  }));
}

const page = () => render(
  <MemoryRouter initialEntries={['/settings/permissions/modes']}>
    <Routes><Route path="/settings/:section/:tab?" element={<PermissionsPage />} /></Routes>
  </MemoryRouter>,
);

beforeEach(() => {
  shell.role = 'owner';
  calls = [];
  modes = [mode('*', 'ask'), mode('agent:notes-helper', 'remember')];
  webauthn.get.mockReset();
  webauthn.get.mockResolvedValue({ id: 'cred' });
});
afterEach(() => vi.unstubAllGlobals());

it('lists the household default, each agent and person, and exempts the owner', async () => {
  gateway(() => Response.json({}));
  page();
  const list = await screen.findByRole('list', { name: 'Permission modes' });
  expect(within(list).getByText('Household default')).toBeVisible();
  expect(screen.getByLabelText('Mode for notes-helper')).toHaveValue('remember');
  expect(screen.getByLabelText('Mode for Robin')).toHaveValue('ask');
  expect(within(list).getByText(/follows the household default/)).toBeVisible();
  expect(screen.queryByLabelText('Mode for Sam')).toBeNull();
  expect(screen.getByText('Owner: runs directly')).toBeVisible();
  expect(screen.getByRole('link', { name: 'Modes' })).toHaveAttribute('aria-current', 'page');
});

it('tightens at once with no passkey and says so', async () => {
  gateway((c) => Response.json(mode(decodeURIComponent(c.path.split('/').pop()!), 'locked')));
  page();
  const user = userEvent.setup();
  await user.selectOptions(await screen.findByLabelText('Mode for notes-helper'), 'locked');
  await user.type(screen.getByLabelText(/Why/), 'acting up');
  await user.click(screen.getByRole('button', { name: 'Change mode' }));
  expect(await screen.findByText('notes-helper is now on Locked.')).toBeVisible();
  const put = calls.find((c) => c.method === 'PUT')!;
  expect(put.path).toBe('/v1/permission-modes/agent%3Anotes-helper');
  expect(put.body).toEqual({ mode: 'locked', reason: 'acting up' });
  expect(webauthn.get).not.toHaveBeenCalled();
  expect(put.step).toBeNull();
});

const needsL2 = (c: Call, then: () => Response) => c.step !== 'grant-1'
  ? Response.json({ error: 'unauthenticated', message: 'needs L2', reason: 'step_up_required',
    details: [{ step_up: { op: 'permissions.modes.set', target: 'agent:notes-helper', body: c.body, required_level: 'L2' } }] }, { status: 401 })
  : then();

it('loosening needs the proven key (L2): it says so first, the gateway asks, and the change is sent again with the grant', async () => {
  gateway((c) => needsL2(c, () => Response.json(mode('agent:notes-helper', 'auto'))));
  page();
  const user = userEvent.setup();
  await user.selectOptions(await screen.findByLabelText('Mode for notes-helper'), 'auto');
  expect(screen.getByText(/do more without asking you/)).toHaveTextContent('proven key (L2)');
  await user.click(screen.getByRole('button', { name: 'Confirm with proven key' }));
  expect(await screen.findByText('notes-helper is now on Auto within rules.')).toBeVisible();
  expect(calls.filter((c) => c.method === 'PUT').map((c) => c.step)).toEqual([null, 'grant-1']);
  expect(webauthn.get).toHaveBeenCalledWith({ challenge: 'y' });
});

it('a loosening whose key was not used changes nothing and says so', async () => {
  webauthn.get.mockRejectedValue(Object.assign(new Error('The operation was cancelled.'), { name: 'NotAllowedError' }));
  gateway((c) => needsL2(c, () => Response.json(mode('agent:notes-helper', 'auto'))));
  page();
  const user = userEvent.setup();
  await user.selectOptions(await screen.findByLabelText('Mode for notes-helper'), 'auto');
  await user.click(screen.getByRole('button', { name: 'Confirm with proven key' }));
  expect(await screen.findByRole('alert')).toBeVisible();
  expect(screen.queryByText(/is now on Auto/)).toBeNull();
  expect(calls.filter((c) => c.method === 'PUT').map((c) => c.step)).toEqual([null]); // never sent again without a grant
});

it('refuses a loosening with a key that is not proven (L2) in plain words and keeps the dialog open', async () => {
  gateway(() => Response.json({ error: 'conflict', message: 'no L2 key', reason: 'verification_level_unmet' }, { status: 409 }));
  page();
  const user = userEvent.setup();
  await user.selectOptions(await screen.findByLabelText('Mode for notes-helper'), 'auto');
  await user.click(screen.getByRole('button', { name: 'Confirm with proven key' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('needs your proven key (L2)');
  expect(screen.queryByText(/is now on Auto/)).toBeNull();
});

it('explains a refusal in plain words and keeps the dialog open', async () => {
  modes = [mode('*', 'ask', false, false)];
  gateway(() => Response.json({ error: 'conflict', message: 'add a passkey first', reason: 'no_owner_passkey' }, { status: 409 }));
  page();
  expect(await screen.findByText(/No owner passkey yet/)).toBeVisible();
  const user = userEvent.setup();
  await user.selectOptions(screen.getByLabelText('Mode for Robin'), 'auto');
  await user.click(screen.getByRole('button', { name: 'Confirm with proven key' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Add a passkey first');
});

it('opens permission tabs and rules from notification links, and nothing else', () => {
  expect(toRoute('/settings/permissions/rules/pol_abc')).toBe('/settings/permissions/rules/pol_abc');
  expect(toRoute('/settings/permissions/auto-approved')).toBe('/settings/permissions/auto-approved');
  expect(toRoute('/settings/permissions/rules/a%2F..')).toBe('/settings/permissions');
});

it.each([['adult'], ['child'], [undefined]])('offers a non-owner (%s) only tighter modes and shows the household default as text', async (role) => {
  shell.role = role;
  gateway((c) => Response.json(mode(decodeURIComponent(c.path.split('/').pop()!), 'locked')));
  page();
  const list = await screen.findByRole('list', { name: 'Permission modes' });
  expect(screen.queryByLabelText('Mode for Household default')).toBeNull();
  expect(within(list).getByText('Only the owner changes this.')).toBeVisible();
  const agent = screen.getByLabelText('Mode for notes-helper');
  const offered = within(agent).getAllByRole('option').map((o) => o.getAttribute('value'));
  expect(offered).toEqual(['locked', 'ask', 'remember']); // current is remember: nothing looser
  expect(within(screen.getByLabelText('Mode for Robin')).getAllByRole('option').map((o) => o.getAttribute('value'))).toEqual(['locked', 'ask']);
  const user = userEvent.setup();
  await user.selectOptions(agent, 'locked');
  expect(screen.getByRole('button', { name: 'Change mode' })).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Confirm with proven key' })).toBeNull();
});

it('offers the owner every mode, the household default included', async () => {
  gateway(() => Response.json({}));
  page();
  const select = await screen.findByLabelText('Mode for Household default');
  expect(within(select).getAllByRole('option').map((o) => o.getAttribute('value'))).toEqual(['locked', 'ask', 'remember', 'auto', 'headless']);
  expect(within(screen.getByLabelText('Mode for notes-helper')).getAllByRole('option')).toHaveLength(5);
});

it('reads the requester\'s mode fresh when a change dialog opens, before it is confirmed', async () => {
  gateway(() => Response.json({}));
  page();
  await userEvent.setup().selectOptions(await screen.findByLabelText('Mode for Robin'), 'locked');
  expect(await screen.findByText(/Right now: Always ask \(follows the household default\)/)).toBeVisible();
  expect(calls.some((c) => c.method === 'GET' && c.path === '/v1/permission-modes/person%3Au-kid')).toBe(true);
});
