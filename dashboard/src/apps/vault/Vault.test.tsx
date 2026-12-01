// SPDX-License-Identifier: Apache-2.0
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../../App';
import { DEMO_TOKENS } from '../../api/fixtures';
import { MockApi } from '../../api/mock';
import { SessionProvider } from '../../session';

const { sealValues } = vi.hoisted(() => ({ sealValues: vi.fn() }));
vi.mock('@onemind/ui', async (original) => ({
  ...await original<typeof import('@onemind/ui')>(),
  sealValues,
}));

afterEach(() => { vi.unstubAllGlobals(); sealValues.mockReset(); });

function mount(token: 'adult-demo' | 'owner-demo') {
  const sent: { ciphertext: string; key: string | null }[] = [];
  const fetch = vi.fn(async (input: string | URL | Request, init?: RequestInit) => {
    const path = new URL(String(input)).pathname;
    if (path === '/v1/secrets/public-key') return Response.json({ key_id: 'fixture-public-key' });
    if (path === '/v1/vault/credentials') {
      if (init?.method === 'POST') {
        sent.push({ ciphertext: String(init.body), key: new Headers(init.headers).get('Idempotency-Key') });
        return Response.json({ id: 'act_fixture' }, { status: 202 });
      }
      return Response.json([{ name: 'fixture', version: 2, updated_at: '2026-01-02T00:00:00Z' }]);
    }
    return Response.json([]);
  });
  vi.stubGlobal('fetch', fetch);
  window.sessionStorage.setItem('onemind.token', token);
  render(<MemoryRouter initialEntries={['/apps/vault']}><SessionProvider deps={{ mock: false, makeApi: () => new MockApi(token),
    knownPrincipal: () => DEMO_TOKENS[token] }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return { sent, fetch };
}

it('opens Vault and requests a rotation using only the sealed value and the listed version', async () => {
  const { sent } = mount('owner-demo');
  const sealed = { alg: 'X25519-AES256GCM', epk: 'synthetic', ct: 'opaque-fixture' };
  sealValues.mockResolvedValue(sealed);
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Rotate fixture' }));
  const password = screen.getByLabelText('New value');
  expect(password).toHaveAttribute('type', 'password');
  await user.type(password, 'fixture input only');
  await user.click(screen.getByRole('button', { name: 'Request rotation' }));
  const link = await screen.findByRole('link', { name: 'Review in Approvals' });
  expect(link).toHaveAttribute('href', '/approvals?highlight=act_fixture');
  expect(sealValues).toHaveBeenCalledWith({ key_id: 'fixture-public-key' }, '@vault/fixture',
    { credential: { value: 'fixture input only' } });
  expect(sent).toEqual([{ ciphertext: JSON.stringify({ name: 'fixture', expected_version: 2, sealed }), key: expect.any(String) }]);
  expect(sent[0]!.ciphertext).not.toContain('fixture input only');
});

it('keeps non-owners out without fetching credential metadata', async () => {
  const { fetch } = mount('adult-demo');
  expect(await screen.findByText('Only an owner can open Vault.')).toBeInTheDocument();
  expect(fetch.mock.calls.some(([url]) => String(url).endsWith('/v1/vault/credentials'))).toBe(false);
});
