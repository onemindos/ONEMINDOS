// SPDX-License-Identifier: Apache-2.0
// #1735: Settings > Sign-in keys (where the D-046 reminder in Settings > Permissions links) offers the
// authenticator app, optional, with the recovery codes left from GET /v1/me.
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { expect, it, vi } from 'vitest';

const fetchFn = vi.hoisted(() => vi.fn(async (url: string) => {
  const path = new URL(url).pathname;
  if (path === '/v1/me') return Response.json({ principal: { id: 'person:zeus', kind: 'person', role: 'owner' }, display_name: null, email: null,
    email_verified: false, totp: true, totp_recovery_codes_left: 7, setup_pending: false, token: null, session: null, passkeys: 0, scopes: [], capabilities: [] });
  return Response.json({});
}));
vi.mock('../session', async () => {
  const { HttpApi: Api } = await import('../api/client');
  const api = new Api({ token: 'fixture', fetchFn });
  return { useSignedIn: () => ({ token: 'fixture', mock: false, api }), useSession: () => ({ signOut: vi.fn() }) };
});

it('shows the authenticator card with the recovery codes left', async () => {
  const { AuthenticatorCard } = await import('./SignInKeys');
  render(<MemoryRouter><AuthenticatorCard /></MemoryRouter>);
  expect(await screen.findByRole('heading', { name: 'Authenticator app (optional)' })).toBeVisible();
  expect(await screen.findByText('7 recovery codes left.')).toBeVisible();
  expect(screen.getByRole('button', { name: 'Make new recovery codes' })).toBeVisible();
});
