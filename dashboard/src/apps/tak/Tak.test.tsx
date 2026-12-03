// SPDX-License-Identifier: Apache-2.0
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { MockApi } from '../../api/mock';
import { SessionProvider } from '../../session';
import { Tak } from './Tak';

afterEach(() => vi.unstubAllGlobals());

it('uses catalog status and never supplies a connected-device count', async () => {
  const fetch = vi.fn(async () => new Response(JSON.stringify([
    { id: 'tak-server', status: 'not_installed', installed: false, tier: 'blocked' },
    { id: 'cloudtak', status: 'installed', installed: true, tier: 'community' },
  ]), { headers: { 'Content-Type': 'application/json' } }));
  vi.stubGlobal('fetch', fetch);
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  render(<MemoryRouter><SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'),
    knownPrincipal: () => ({ id: 'owner', kind: 'person', role: 'owner' }) }}>
    <Tak />
  </SessionProvider></MemoryRouter>);
  expect(await screen.findByText('Market is withholding installation for this release.')).toBeVisible();
  expect(screen.getByRole('link', { name: 'View TAK Server in Market' })).toHaveAttribute('href', '/market/tak-server');
  expect(screen.getByText('The gateway has no authenticated connected-device readings from this service.')).toBeVisible();
});
