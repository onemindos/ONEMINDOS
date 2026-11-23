// SPDX-License-Identifier: Apache-2.0
// #775: Settings → Accounts & connections lists, connects (sealed), checks and disconnects via @onemind/sdk.
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../App';
import { DEMO_TOKENS } from '../api/fixtures';
import { MockApi } from '../api/mock';
import { SessionProvider } from '../session';
import { errorWords } from './Connections';

const subtle = globalThis.crypto.subtle;
const b64u = (bytes: Uint8Array) => btoa(String.fromCharCode(...bytes)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const providers = [{ id: 'openai', name: 'OpenAI' }, { id: 'github', name: 'GitHub' }];
const con = (over: Record<string, unknown> = {}) => ({
  id: 'con_0123456789abcdef', provider: 'openai', provider_name: 'OpenAI', label: 'Work key', state: 'live',
  created_at: '2026-11-11T22:00:00Z', last_sync_at: '2026-11-11T22:00:00Z', last_check_at: '2026-11-11T22:00:00Z', last_error: null, ...over,
});
function response(value: unknown, status = 200) { return new Response(JSON.stringify(value), { status, headers: { 'content-type': 'application/json' } }); }

async function mount(token: 'owner-demo' | 'guest-demo', initial: unknown[] = []) {
  const pair = (await subtle.generateKey({ name: 'X25519' }, true, ['deriveBits'])) as CryptoKeyPair;
  const pub = new Uint8Array(await subtle.exportKey('raw', pair.publicKey));
  let list = [...initial];
  const calls: Array<{ method: string; path: string; body: string | undefined }> = [];
  const fetch = vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    const path = new URL(String(url)).pathname;
    const method = init?.method ?? 'GET';
    const body = init?.body ? String(init.body) : undefined;
    calls.push({ method, path, body });
    if (path === '/v1/secrets/public-key') return response({ alg: 'X25519', key: b64u(pub), key_id: 'sk_test', sealed_alg: 'X25519-AES256GCM' });
    if (path === '/v1/connections' && method === 'POST') { const c = con({ state: 'stale', last_sync_at: null }); list = [c]; return response(c, 201); }
    if (path.endsWith('/check')) { list = [con({ state: 'needs-sign-in', last_error: 'key_refused' })]; return response(list[0]); }
    if (method === 'DELETE') { list = []; return response({ id: 'con_0123456789abcdef', removed: true }); }
    return response({ connections: list, providers, stale_after_s: 86400 });
  });
  vi.stubGlobal('fetch', fetch);
  window.sessionStorage.setItem('onemind.token', token);
  render(<MemoryRouter initialEntries={['/settings/connections']}><SessionProvider deps={{ mock: false, makeApi: () => new MockApi(token), knownPrincipal: () => DEMO_TOKENS[token] }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return calls;
}
afterEach(() => vi.unstubAllGlobals());

it('connects with a sealed key that never travels in clear, then shows the gateway state', async () => {
  const calls = await mount('owner-demo');
  const u = userEvent.setup();
  expect(await screen.findByText('No connections yet.')).toBeInTheDocument();
  const secret = 'sk-test-' + Math.random().toString(36).slice(2);
  await u.selectOptions(screen.getByLabelText('Service'), 'github');
  await u.type(screen.getByLabelText('API key'), secret);
  await u.click(screen.getByRole('button', { name: 'Connect' }));
  const post = await waitFor(() => { const c = calls.find((x) => x.method === 'POST' && x.path === '/v1/connections'); expect(c).toBeDefined(); return c!; });
  expect(post.body).not.toContain(secret);
  expect(JSON.parse(post.body!)).toMatchObject({ provider: 'github', sealed: { alg: 'X25519-AES256GCM', kid: 'sk_test' } });
  const list = await screen.findByRole('list', { name: 'Your connections' });
  expect(within(list).getByText('Stale')).toBeInTheDocument();
  expect(screen.getByLabelText('API key')).toHaveValue('');
});

it('checks and disconnects one connection', async () => {
  const calls = await mount('owner-demo', [con()]);
  const u = userEvent.setup();
  expect(await screen.findByText('Live')).toBeInTheDocument();
  await u.click(screen.getByRole('button', { name: 'Check now' }));
  expect(await screen.findByText('Needs sign-in')).toBeInTheDocument();
  expect(screen.getByText(/refused this key/)).toBeInTheDocument();
  await u.click(screen.getByRole('button', { name: 'Disconnect Work key' }));
  expect(await screen.findByText('No connections yet.')).toBeInTheDocument();
  expect(calls.some((c) => c.method === 'DELETE' && c.path === '/v1/connections/con_0123456789abcdef')).toBe(true);
});

it('hides the connect form from a guest', async () => {
  await mount('guest-demo');
  expect(await screen.findByText('Only an owner or adult can connect accounts.')).toBeInTheDocument();
  expect(screen.queryByLabelText('API key')).toBeNull();
});

it('says each last_error in plain words', () => {
  expect(errorWords(null)).toBeNull();
  expect(errorWords('unreachable')).toMatch(/could not be reached/);
  expect(errorWords('provider_status_500')).toMatch(/500/);
});
