// SPDX-License-Identifier: Apache-2.0
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { ToastProvider } from '@onemind/ui';
import { MockApi } from '../../api/mock';
import { SessionProvider } from '../../session';
import { Tak } from './Tak';

afterEach(() => vi.unstubAllGlobals());

it('uses catalog status and never supplies a connected-device count', async () => {
  // The TAK link card (TakLink.test.tsx) reads /v1/tak/bridge; this test is about the catalog, so that read is refused.
  const fetch = vi.fn(async (input: string) => new URL(input, window.location.origin).pathname === '/v1/apps'
    ? new Response(JSON.stringify([
      { id: 'tak-server', status: 'not_installed', installed: false, tier: 'blocked' },
      { id: 'cloudtak', status: 'installed', installed: true, tier: 'community' },
    ]), { headers: { 'Content-Type': 'application/json' } })
    : new Response(JSON.stringify({ error: 'permission_denied', message: 'owner only' }), { status: 403, headers: { 'Content-Type': 'application/json' } }));
  vi.stubGlobal('fetch', fetch);
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  render(<MemoryRouter><SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'),
    knownPrincipal: () => ({ id: 'owner', kind: 'person', role: 'owner' }) }}>
    <ToastProvider><Tak /></ToastProvider>
  </SessionProvider></MemoryRouter>);
  expect(await screen.findByText('Market is withholding installation for this release.')).toBeVisible();
  expect(screen.getByRole('link', { name: 'View TAK Server in Market' })).toHaveAttribute('href', '/market/tak-server');
  expect(screen.getByText('The gateway has no authenticated connected-device readings from this service.')).toBeVisible();
});
