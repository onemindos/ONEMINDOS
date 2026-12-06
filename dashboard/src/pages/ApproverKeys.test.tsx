// SPDX-License-Identifier: Apache-2.0
// Settings > Sign-in keys > Phone approval keys: list and revoke (GET and DELETE /v1/auth/approver-keys, M7).
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../test/helpers';

const key = (id: string, label: string, over: Record<string, unknown> = {}) => ({ key_id: id, label, key_kind: 'hardware-attested', fingerprint: 'ab12', level: 'L2', level_reason: 'attested', security_level: 'strongbox', model: 'Pixel 9', created_at: '2026-11-20T10:00:00Z', last_used_at: null, revoked_at: null, ...over });
function gateway(keys: unknown[]) {
  const calls: { path: string; method: string }[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url, 'http://hub.test').pathname;
    const method = init?.method ?? 'GET';
    calls.push({ path, method });
    if (path === '/v1/auth/approver-keys' && method === 'GET') return Response.json(keys);
    if (path === '/v1/auth/approver-keys/ak_1' && method === 'DELETE') { keys.shift(); return new Response(null, { status: 204 }); }
    const body: Record<string, unknown> = { '/v1/auth/passkeys': [], '/v1/verification-requirements': { rows: [], types: [], household_level: 'L1', grace: true, recovery_needed: false, box_confirm: true }, '/v1/auth/authenticator-allowlist': [] };
    return path in body ? Response.json(body[path]) : Response.json({ error: 'not_found', message: 'no' }, { status: 404 });
  }));
  return calls;
}
afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); window.sessionStorage.clear(); });
const T = { timeout: 5000 };
const open = () => renderApp({ token: 'owner-demo', mock: false, knownRole: false, route: '/settings/sign-in-keys' });

it('lists the phone keys with what each proved, and hides revoked ones', async () => {
  gateway([key('ak_1', 'Pixel 9'), key('ak_2', 'Old phone', { revoked_at: '2026-11-21T00:00:00Z' })]);
  open();
  const list = await screen.findByRole('list', { name: 'Phone approval keys' }, T);
  expect(within(list).getByText('Pixel 9', { selector: 'strong' })).toBeVisible();
  expect(within(list).getByText('Proven key')).toBeVisible();
  expect(within(list).getByText(/dedicated security chip/)).toBeVisible();
  expect(within(list).queryByText('Old phone')).toBeNull();
  expect(list.textContent).not.toContain('ak_1');
});

it('says so when no phone has a key', async () => {
  gateway([]);
  open();
  expect(await screen.findByText(/No phone has an approval key yet/, {}, T)).toBeVisible();
});

it('takes a key away only after a confirmation', async () => {
  const calls = gateway([key('ak_1', 'Pixel 9')]);
  open();
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Take away Pixel 9' }, T));
  expect(calls.filter((c) => c.method === 'DELETE')).toHaveLength(0);
  await u.click(screen.getByRole('button', { name: 'Confirm taking away Pixel 9' }));
  await waitFor(() => expect(calls.filter((c) => c.method === 'DELETE')).toEqual([{ path: '/v1/auth/approver-keys/ak_1', method: 'DELETE' }]), T);
  expect(await screen.findByText(/No phone has an approval key yet/, {}, T)).toBeVisible();
});
