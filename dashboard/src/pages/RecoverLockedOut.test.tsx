// SPDX-License-Identifier: Apache-2.0
// The locked-out recovery steps on the sign-in page (design 25e). What these tests pin: nothing is sent with a saved key at
// the start, a remote recovery needs password AND authenticator code, the request key is held only until the recovery ends,
// the wait is never skipped on the client, and completion signs the person in.
import { configure, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { App } from '../App';
import { DEMO_TOKENS } from '../api/fixtures';
import { MockApi } from '../api/mock';
import { SessionProvider } from '../session';
import { RecoverLockedOut } from './RecoverLockedOut';

vi.mock('../lib/webauthn', async (orig) => ({ ...(await orig<typeof import('../lib/webauthn')>()), webauthnSupported: () => true, createPasskey: vi.fn(async () => ({ id: 'new-key', type: 'public-key' })) }));
configure({ asyncUtilTimeout: 8000 });
const json = (body: unknown, code = 200) => new Response(JSON.stringify(body), { status: code, headers: { 'content-type': 'application/json' } });
type Call = { method: string; path: string; body: Record<string, unknown>; auth: string | null };
const past = () => new Date(Date.now() - 3600_000).toISOString();
const future = () => new Date(Date.now() + 72 * 3600_000).toISOString();

function view(over: Record<string, unknown> = {}) {
  return { id: 'rec_1', path: 'contact', state: 'awaiting_contact', created_at: past(), vouch_expires_at: null, vouched_at: null, vouch_method: null, wait_hours: null, liveness_raised: false, not_before: null, ended_at: null, end_reason: null, source: 'web', matching_number: '47', request_code: 'WXYZ-1234', ...over };
}
function stub(handler: (c: Call) => Response | undefined) {
  const calls: Call[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    const c: Call = { method: init?.method ?? 'GET', path: new URL(String(url)).pathname, body: init?.body ? JSON.parse(String(init.body)) : {}, auth: new Headers(init?.headers).get('authorization') };
    calls.push(c);
    return handler(c) ?? json({ error: 'not_found', message: c.path }, 404);
  }));
  return calls;
}
function mount() {
  const onSession = vi.fn(async () => undefined);
  const onBack = vi.fn();
  render(<MemoryRouter><SessionProvider deps={{ mock: false, makeApi: () => new MockApi('x') }}><RecoverLockedOut onBack={onBack} onSession={onSession} /></SessionProvider></MemoryRouter>);
  return { onSession, onBack };
}
// Node 26 shadows jsdom's localStorage with its own (undefined without a file), so the test supplies a plain one.
beforeEach(() => {
  const data = new Map<string, string>();
  Object.defineProperty(window, 'localStorage', { configurable: true, value: { getItem: (k: string) => data.get(k) ?? null, setItem: (k: string, v: string) => void data.set(k, v), removeItem: (k: string) => void data.delete(k), clear: () => data.clear() } });
});
afterEach(() => { vi.unstubAllGlobals(); window.localStorage.clear(); window.sessionStorage.clear(); });

it('starts a contact recovery with only the username, sends no key, shows the number to read out and keeps the key until it ends', async () => {
  const calls = stub((c) => {
    if (c.method === 'POST' && c.path === '/v1/auth/recovery') return json({ ...view(), one_time: { request_token: 'omr_secret' } }, 201);
    if (c.path === '/v1/auth/recovery/requests/rec_1') return json(view());
  });
  mount();
  const u = userEvent.setup();
  await u.type(screen.getByLabelText('Your username'), 'zeus');
  await u.click(screen.getByRole('button', { name: 'Start recovery' }));
  expect(await screen.findByLabelText('Number your contact must pick')).toHaveTextContent('47');
  expect(screen.getByText('WXYZ-1234')).toBeInTheDocument();
  const start = calls.find((c) => c.path === '/v1/auth/recovery' && c.method === 'POST')!;
  expect(start.body).toEqual({ path: 'contact', username: 'zeus' });
  expect(start.auth).toBeNull(); // a locked-out person never sends a saved key
  expect(JSON.parse(window.localStorage.getItem('onemind.recovery')!)).toEqual({ id: 'rec_1', token: 'omr_secret', path: 'contact' });
  expect(calls.find((c) => c.method === 'GET')!.auth).toBe('Bearer omr_secret');
  expect(document.body.textContent).not.toContain('omr_secret');
});

it('a remote recovery needs the password and the authenticator code together', async () => {
  const calls = stub((c) => (c.method === 'POST' && c.path === '/v1/auth/recovery' ? json({ ...view({ path: 'remote', state: 'waiting', not_before: future(), matching_number: null, request_code: null }), one_time: { request_token: 'omr_r' } }, 201) : c.path.startsWith('/v1/auth/recovery/requests') ? json(view({ path: 'remote', state: 'waiting', not_before: future() })) : undefined));
  mount();
  const u = userEvent.setup();
  await u.click(screen.getByRole('radio', { name: /I have no contact/ }));
  await u.type(screen.getByLabelText('Your username'), 'zeus');
  const go = screen.getByRole('button', { name: 'Start recovery' });
  expect(go).toBeDisabled();
  await u.type(screen.getByLabelText('Your password'), 'correct horse battery');
  expect(go).toBeDisabled(); // a password alone never starts one
  await u.type(screen.getByLabelText('Your authenticator code (6 digits)'), '123456');
  expect(go).toBeEnabled();
  await u.click(go);
  expect(await screen.findByText(/You can finish after/)).toBeInTheDocument();
  expect(calls.find((c) => c.method === 'POST')!.body).toEqual({ path: 'remote', username: 'zeus', password: 'correct horse battery', totp: '123456' });
  expect(screen.queryByRole('region', { name: 'Finish recovering' })).not.toBeInTheDocument(); // the wait is not skipped
});

it('types the contact code to the request, with the request key and nothing else', async () => {
  window.localStorage.setItem('onemind.recovery', JSON.stringify({ id: 'rec_1', token: 'omr_secret', path: 'contact' }));
  let confirmed = false;
  const calls = stub((c) => {
    if (c.path === '/v1/auth/recovery/requests/rec_1/code') { confirmed = true; return json(view({ state: 'waiting', vouch_method: 'code', not_before: future() })); }
    if (c.path === '/v1/auth/recovery/requests/rec_1') return json(confirmed ? view({ state: 'waiting', vouch_method: 'code', not_before: future() }) : view());
  });
  mount();
  const u = userEvent.setup();
  const send = await screen.findByRole('button', { name: 'Send code' });
  expect(send).toBeDisabled();
  await u.type(screen.getByLabelText(/8-digit code/), '12345678');
  await u.click(send);
  expect(await screen.findByText(/Your contact confirmed it with the code/)).toBeInTheDocument();
  const post = calls.find((c) => c.path.endsWith('/code'))!;
  expect(post.body).toEqual({ code: '12345678' });
  expect(post.auth).toBe('Bearer omr_secret');
});

it('after the wait, a contact recovery proves the current password, sets a new one and signs in; the key is removed', async () => {
  window.localStorage.setItem('onemind.recovery', JSON.stringify({ id: 'rec_1', token: 'omr_secret', path: 'contact' }));
  const calls = stub((c) => {
    if (c.method === 'POST' && c.path === '/v1/auth/recovery/requests/rec_1/complete') return json({ access_token: 'omt_new', session: { id: 's' } });
    if (c.path === '/v1/auth/recovery/requests/rec_1') return json(view({ state: 'waiting', vouch_method: 'online', not_before: past() }));
  });
  const { onSession } = mount();
  const u = userEvent.setup();
  const finish = await screen.findByRole('region', { name: 'Finish recovering' });
  const go = within(finish).getByRole('button', { name: 'Set the new password and sign in' });
  expect(go).toBeDisabled();
  await u.type(within(finish).getByLabelText('Your current password'), 'old password here');
  await u.type(within(finish).getByLabelText(/A new password/), 'short');
  expect(go).toBeDisabled(); // at least 12 characters
  await u.clear(within(finish).getByLabelText(/A new password/));
  await u.type(within(finish).getByLabelText(/A new password/), 'a brand new passphrase');
  await u.type(within(finish).getByLabelText('The new password again'), 'a brand new passphrase');
  await u.click(go);
  await waitFor(() => expect(onSession).toHaveBeenCalledWith('omt_new'));
  expect(calls.find((c) => c.path.endsWith('/complete'))!.body).toEqual({ current_password: 'old password here', new_password: 'a brand new passphrase', client: 'browser' });
  expect(window.localStorage.getItem('onemind.recovery')).toBeNull();
});

it('a remote recovery finishes only by adding a passkey', async () => {
  window.localStorage.setItem('onemind.recovery', JSON.stringify({ id: 'rec_1', token: 'omr_r', path: 'remote' }));
  const calls = stub((c) => {
    if (c.path.endsWith('/complete/options')) return json({ challenge_id: 'ch', publicKey: { challenge: 'abc' } });
    if (c.path.endsWith('/complete')) return json({ access_token: 'omt_remote' });
    if (c.path === '/v1/auth/recovery/requests/rec_1') return json(view({ path: 'remote', state: 'waiting', not_before: past() }));
  });
  const { onSession } = mount();
  const u = userEvent.setup();
  const finish = await screen.findByRole('region', { name: 'Finish recovering' });
  expect(within(finish).queryByLabelText(/A new password/)).not.toBeInTheDocument();
  await u.click(within(finish).getByRole('button', { name: 'Add a new passkey and sign in' }));
  await waitFor(() => expect(onSession).toHaveBeenCalledWith('omt_remote'));
  expect(calls.find((c) => c.path.endsWith('/complete'))!.body).toMatchObject({ credential: { id: 'new-key' }, client: 'browser' });
  expect(calls.find((c) => c.path.endsWith('/complete'))!.body).not.toHaveProperty('new_password');
  expect(window.localStorage.getItem('onemind.recovery')).toBeNull();
});

it('drops the key when the gateway no longer accepts it, and cancelling removes it too', async () => {
  window.localStorage.setItem('onemind.recovery', JSON.stringify({ id: 'rec_1', token: 'omr_secret', path: 'contact' }));
  stub((c) => (c.path === '/v1/auth/recovery/requests/rec_1' ? json({ error: 'unauthenticated', message: 'no' }, 401) : undefined));
  mount();
  expect(await screen.findByText(/no longer open/)).toBeInTheDocument();
  expect(window.localStorage.getItem('onemind.recovery')).toBeNull();
  vi.unstubAllGlobals();

  window.localStorage.setItem('onemind.recovery', JSON.stringify({ id: 'rec_1', token: 'omr_secret', path: 'contact' }));
  const calls = stub((c) => (c.path.endsWith('/cancel') ? json(view({ state: 'cancelled' })) : c.path === '/v1/auth/recovery/requests/rec_1' ? json(view()) : undefined));
  document.body.innerHTML = '';
  render(<MemoryRouter><SessionProvider deps={{ mock: false, makeApi: () => new MockApi('x') }}><RecoverLockedOut onBack={() => undefined} onSession={() => undefined} /></SessionProvider></MemoryRouter>);
  await userEvent.setup().click(await screen.findByRole('button', { name: 'Cancel this recovery' }));
  expect(await screen.findByText(/This recovery was cancelled/)).toBeInTheDocument();
  expect(calls.find((c) => c.path.endsWith('/cancel'))!.auth).toBe('Bearer omr_secret');
  expect(window.localStorage.getItem('onemind.recovery')).toBeNull();
});

it('is reachable from the sign-in page', async () => {
  stub((c) => (c.path === '/v1/setup/status' ? json({ state: 'ready', screen: false }) : undefined));
  render(<MemoryRouter><SessionProvider deps={{ mock: false, makeApi: () => new MockApi('') , knownPrincipal: () => DEMO_TOKENS['owner-demo'] }}><App mock={false} /></SessionProvider></MemoryRouter>);
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Need help?' }));
  await u.click(screen.getByRole('button', { name: 'I am locked out' }));
  expect(await screen.findByRole('heading', { name: 'Recover your account' })).toBeInTheDocument();
});
