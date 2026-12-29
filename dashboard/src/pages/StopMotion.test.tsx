// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { StopMotion } from './StopMotion';

vi.mock('../session', () => ({ useSignedIn: () => ({ token: 'fixture', mock: false, signOut: vi.fn() }), useSession: () => ({ signOut: vi.fn() }) }));
afterEach(() => vi.unstubAllGlobals());

function hub() {
  let locked = false;
  const puts: unknown[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(String(url)).pathname;
    if (path === '/v1/physical/lockout' && init?.method === 'PUT') { const b = JSON.parse(String(init.body)); puts.push(b); locked = b.locked; return Response.json({ locked, reason: b.reason ?? null }); }
    if (path === '/v1/physical/lockout') return Response.json({ locked, reason: null });
    if (path === '/v1/fabric/policy') return Response.json({ schema: 'v1', epoch: 7, stop: { motion_lockout: locked, agents: false }, revoked_kids: ['a', 'b'], allowed_kinds: null, published: { hub: 7 }, error: null });
    return Response.json({}, { status: 404 });
  }));
  return puts;
}

it('locks physical actions with a reason and shows what the machines were told', async () => {
  const puts = hub();
  render(<StopMotion />);
  const user = userEvent.setup();
  expect(await screen.findByText('Allowed')).toBeVisible();
  expect(await screen.findByText('2')).toBeVisible(); // revoked job keys
  await user.type(screen.getByLabelText(/Reason/), 'Robot is being serviced');
  await user.click(screen.getByRole('button', { name: 'Lock everything that moves' }));
  await waitFor(() => expect(puts).toEqual([{ locked: true, reason: 'Robot is being serviced' }]));
  expect(await screen.findByText('Physical actions are locked out.')).toBeVisible();
  expect(await screen.findByRole('button', { name: 'Allow physical actions again' })).toBeVisible();
});

it('says plainly when the policy copy could not be made', async () => {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => new URL(String(url)).pathname === '/v1/fabric/policy'
    ? Response.json({ schema: 'v1', epoch: 1, stop: { motion_lockout: false, agents: true }, revoked_kids: [], allowed_kinds: null, published: {}, error: 'signing key busy' })
    : Response.json({ locked: false })));
  render(<StopMotion />);
  expect(await screen.findByText(/signing key busy/)).toBeVisible();
  expect(screen.getByText('None yet')).toBeVisible();
});
