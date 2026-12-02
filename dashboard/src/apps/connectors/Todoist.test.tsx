// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { ToastProvider } from '@onemind/ui';
import { MemoryRouter } from 'react-router';
import { MockApi } from '../../api/mock';
import { SessionProvider } from '../../session';
import { TodoistConnect } from './Todoist';

afterEach(() => vi.unstubAllGlobals());

it('seals the key, sends a keyed start request, then exposes the copy and move offer', async () => {
  const pair = (await crypto.subtle.generateKey({ name: 'X25519' }, true, ['deriveBits'])) as CryptoKeyPair;
  const raw = new Uint8Array(await crypto.subtle.exportKey('raw', pair.publicKey));
  const key = btoa(String.fromCharCode(...raw)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  const stub = new MockApi('owner-demo');
  Object.assign(stub, { secretsPublicKey: async () => ({ alg: 'X25519', key, key_id: 'fixture', sealed_alg: 'X25519-AES256GCM' }) });
  const input = 'synthetic-connector-test-value';
  let connected = false;
  const fake = vi.fn(async (url: string, init?: RequestInit) => {
    if (new URL(url).pathname === '/v1/connectors/todoist/start' && init?.method === 'POST') connected = true;
    return Response.json({ provider: 'todoist', connected, move_offer: connected,
      last: connected ? { tasks: 3, created: 2, projects: 1, snapshot_path: '/Imports/todoist/fixture' } : null });
  });
  vi.stubGlobal('fetch', fake);
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  render(<MemoryRouter><SessionProvider deps={{
    mock: false, makeApi: () => stub, knownPrincipal: () => ({ id: 'owner', kind: 'person', role: 'owner' }),
  }}><ToastProvider><TodoistConnect /></ToastProvider></SessionProvider></MemoryRouter>);
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText('API key'), input);
  await user.click(screen.getByRole('button', { name: 'Test connection and import' }));
  await waitFor(() => expect(connected).toBe(true));
  const post = fake.mock.calls.find(([, init]) => init?.method === 'POST');
  expect(String(post?.[1]?.body)).not.toContain(input);
  expect(JSON.parse(String(post?.[1]?.body)).sealed).toMatchObject({ alg: 'X25519-AES256GCM', kid: 'fixture' });
  expect(new Headers(post?.[1]?.headers).get('Idempotency-Key')).toBeTruthy();
  expect(await screen.findByRole('link', { name: 'Continue in OneMind Projects' })).toHaveAttribute('href', '/work');
  expect(screen.getByText('/Imports/todoist/fixture', { exact: false })).toBeInTheDocument();
  expect(screen.getByLabelText('API key')).toHaveValue('');
});
