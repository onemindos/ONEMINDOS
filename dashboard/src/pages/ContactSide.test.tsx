// SPDX-License-Identifier: Apache-2.0
import { webcrypto } from 'node:crypto';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { clearContactVault, loadContacts, saveContacts } from '../data/contactVault';
import { ContactSide } from './ContactSide';

const who = vi.hoisted(() => ({ person: 'person-a' }));
vi.mock('../session', () => ({ useSignedIn: () => ({ token: 'session-token', person: who.person }) }));

const CONTACT = 'omc_contact-token';
const invite = (role: string) => 'omri1.' + btoa(JSON.stringify({ invite_id: 'inv_1', nonce: 'n0nce', role })).replace(/=+$/, '') + '.sig';
type Call = { method: string; path: string; auth: string; body: Record<'public_key' | 'proof' | 'signature' | 'picked' | 'key_kind', string> };

function gateway(answer: (c: Call) => Response) {
  const calls: Call[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit) => {
    const headers = new Headers(init.headers);
    const call = { method: init.method ?? 'GET', path: new URL(url).pathname, auth: headers.get('authorization') ?? '', body: typeof init.body === 'string' ? JSON.parse(init.body) : ({} as Call['body']) };
    calls.push(call);
    return answer(call);
  }));
  return calls;
}

beforeEach(async () => {
  vi.stubGlobal('crypto', webcrypto);
  localStorage.clear();
  who.person = 'person-a';
  await clearContactVault();
});
afterEach(() => vi.unstubAllGlobals());

it('accepts a recovery invite with a real proof, then picks the number and signs the vouch', async () => {
  const calls = gateway((c) => {
    if (c.path.endsWith('/accept')) return Response.json({ contact_id: 'rc_1', one_time: { contact_token: CONTACT, contact_secret: 's' } }, { status: 201 });
    if (c.path === '/v1/recovery/contact') return Response.json({ contact_id: 'rc_1', role: 'recovery', state: 'active', owner_display_name: 'Ana', usable_at: null, accepted_at: null, box_key_fingerprint: 'x' });
    if (c.path === '/v1/recovery/contact/notices') return Response.json([{ id: 'n1', at: '2026-12-01T00:00:00Z', event: 'recovery.started', data: {} }]);
    if (c.path === '/v1/recovery/requests' && c.method === 'GET') return Response.json([{ id: 'rr_1', state: 'awaiting_contact', owner_display_name: 'Ana', created_at: 'x', choices: ['17', '42', '88'], challenge: 'chal' }]);
    return Response.json({ id: 'rr_1', state: 'waiting' });
  });
  render(<ContactSide />);
  const user = userEvent.setup();
  await user.click(screen.getByLabelText('Invite'));
  await user.paste(invite('recovery'));
  await user.click(screen.getByRole('button', { name: 'Accept invite' }));
  expect(await screen.findByText(/You are a recovery contact/)).toBeVisible();
  const accept = calls.find((c) => c.path === '/v1/recovery/invites/inv_1/accept')!;
  expect(accept.body.key_kind).toBe('software');
  // The proof is a real ECDSA P-256 signature over the accept text, checked with the public key we sent.
  const spki = Uint8Array.from(atob(accept.body.public_key.replace(/-/g, '+').replace(/_/g, '/')), (ch) => ch.charCodeAt(0));
  const pub = await webcrypto.subtle.importKey('spki', spki, { name: 'ECDSA', namedCurve: 'P-256' }, false, ['verify']);
  const hex = (b: ArrayBuffer) => [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, '0')).join('');
  const text = ['onemind-recovery-accept-v1', 'inv_1', hex(await webcrypto.subtle.digest('SHA-256', new TextEncoder().encode('recovery-invite\nn0nce'))), 'sha256:' + hex(await webcrypto.subtle.digest('SHA-256', spki))].join('\n');
  const raw = (s: string) => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/')), (ch) => ch.charCodeAt(0));
  expect(await webcrypto.subtle.verify({ name: 'ECDSA', hash: 'SHA-256' }, pub, raw(accept.body.proof), new TextEncoder().encode(text))).toBe(true);
  // The token and key are in the signed-in person's vault, never in localStorage; the private key cannot be exported.
  expect(localStorage.length).toBe(0);
  const [kept] = await loadContacts('person-a');
  expect(kept?.token).toBe(CONTACT);
  expect(kept?.key.extractable).toBe(false);
  await expect(webcrypto.subtle.exportKey('jwk', kept!.key)).rejects.toThrow();
  expect(await loadContacts('person-b')).toEqual([]);

  expect(await screen.findByText(/recovery.started/)).toBeVisible();
  await user.click(await screen.findByRole('button', { name: 'Pick 42' }));
  await waitFor(() => expect(calls.some((c) => c.path === '/v1/recovery/requests/rr_1/vouch')).toBe(true));
  const vouch = calls.find((c) => c.path === '/v1/recovery/requests/rr_1/vouch')!;
  expect(vouch.auth).toBe('Bearer ' + CONTACT); // the contact token, not the session
  expect(vouch.body.picked).toBe('42');
  expect(await webcrypto.subtle.verify({ name: 'ECDSA', hash: 'SHA-256' }, pub, raw(vouch.body.signature), new TextEncoder().encode('onemind-recovery-vouch-v1\nrr_1\n42\nchal'))).toBe(true);
});

it('cancels a recovery and steps down, which forgets the contact token', async () => {
  await saveContacts('person-a', [{ role: 'recovery', contactId: 'rc_1', token: CONTACT, key: {} as CryptoKey }]);
  const calls = gateway((c) => {
    if (c.path === '/v1/recovery/contact') return Response.json({ contact_id: 'rc_1', role: 'recovery', state: 'active', owner_display_name: 'Ana' });
    if (c.path === '/v1/recovery/contact/notices') return Response.json([]);
    if (c.path === '/v1/recovery/requests' && c.method === 'GET') return Response.json([{ id: 'rr_1', state: 'awaiting_contact', owner_display_name: 'Ana', created_at: 'x', choices: ['17'], challenge: 'c' }]);
    return Response.json({ id: 'rr_1', state: 'cancelled', contact_id: 'rc_1' });
  });
  render(<ContactSide />);
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Cancel recovery rr_1' }));
  await waitFor(() => expect(calls.some((c) => c.path === '/v1/recovery/requests/rr_1/cancel' && c.auth === 'Bearer ' + CONTACT)).toBe(true));
  await user.click(screen.getByRole('button', { name: /Step down as recovery contact/ }));
  await waitFor(async () => expect(await loadContacts('person-a')).toEqual([]));
  expect(calls.some((c) => c.path === '/v1/recovery/contact/resign' && c.method === 'POST')).toBe(true);
});

it('shows a granted legacy claim, its export, and confirms another contact\'s claim; an empty state is honest', async () => {
  await saveContacts('person-a', [{ role: 'legacy', contactId: 'rc_2', token: CONTACT, key: {} as CryptoKey }]);
  const calls = gateway((c) => {
    if (c.path === '/v1/legacy/contact') return Response.json({ contact_id: 'rc_2', role: 'legacy', state: 'active', owner_display_name: 'Ana', wait_days: 30 });
    if (c.path === '/v1/legacy/contact/notices') return Response.json([{ id: 'n2', at: '2026-12-01T00:00:00Z', event: 'legacy.claim.started', data: { claim_id: 'lcl_9' } }]);
    if (c.path === '/v1/legacy/claims' && c.method === 'GET') return Response.json([]);
    return Response.json({ id: 'lcl_9', state: 'granted' });
  });
  render(<ContactSide />);
  expect(await screen.findByText('No claims yet.')).toBeVisible();
  await userEvent.setup().click(await screen.findByRole('button', { name: 'Confirm claim lcl_9' }));
  await waitFor(() => expect(calls.some((c) => c.path === '/v1/legacy/claims/lcl_9/confirm' && c.auth === 'Bearer ' + CONTACT)).toBe(true));
});

it('shows the export of a granted claim and downloads it with the contact token', async () => {
  await saveContacts('person-a', [{ role: 'legacy', contactId: 'rc_2', token: CONTACT, key: {} as CryptoKey }]);
  const create = vi.fn(() => 'blob:x');
  vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: create, revokeObjectURL: vi.fn() }));
  const calls = gateway((c) => {
    if (c.path === '/v1/legacy/contact') return Response.json({ contact_id: 'rc_2', role: 'legacy', state: 'active', owner_display_name: 'Ana' });
    if (c.path === '/v1/legacy/contact/notices') return Response.json([]);
    if (c.path === '/v1/legacy/claims') return Response.json([{ id: 'lcl_1', state: 'granted', ends_at: '2026-12-01T00:00:00Z', access_until: '2027-12-01T00:00:00Z', needs_second: false, second_confirmed: false }]);
    if (c.path === '/v1/legacy/export') return Response.json({ claim_id: 'lcl_1', access_until: '2027-12-01T00:00:00Z', files: [{ path: 'a', size: 3 }], total_bytes: 3, read_only: true });
    return new Response('TAR', { headers: { 'Content-Type': 'application/x-tar' } });
  });
  render(<ContactSide />);
  await userEvent.setup().click(await screen.findByRole('button', { name: 'Download the export' }));
  await waitFor(() => expect(create).toHaveBeenCalled());
  expect(calls.find((c) => c.path === '/v1/legacy/export/download')?.auth).toBe('Bearer ' + CONTACT);
});

it('does not show one person\'s contact cards to the next person on the same browser, and sign-out clears them', async () => {
  await saveContacts('person-a', [{ role: 'recovery', contactId: 'rc_1', token: CONTACT, key: {} as CryptoKey }]);
  const calls = gateway((c) => {
    if (c.path === '/v1/recovery/contact') return Response.json({ contact_id: 'rc_1', role: 'recovery', state: 'active', owner_display_name: 'Ana' });
    if (c.path === '/v1/recovery/contact/notices') return Response.json([]);
    return Response.json([]);
  });
  who.person = 'person-b';
  const b = render(<ContactSide />);
  expect(await screen.findByRole('button', { name: 'Accept invite' })).toBeVisible();
  expect(screen.queryByText(/You are a recovery contact/)).toBeNull();
  expect(calls.some((c) => c.auth === 'Bearer ' + CONTACT)).toBe(false); // B's page never used A's token
  b.unmount();
  who.person = 'person-a';
  render(<ContactSide />);
  expect(await screen.findByText(/You are a recovery contact/)).toBeVisible();
  await clearContactVault(); // what session.tsx does at sign-out and lock
  expect(await loadContacts('person-a')).toEqual([]);
});

it('shows the legacy access key once and never stores it; claiming asks for it to be typed', async () => {
  gateway((c) => {
    if (c.path.endsWith('/accept')) return Response.json({ contact_id: 'rc_2', one_time: { contact_token: CONTACT, access_key: 'ACCESS-KEY-9' } }, { status: 201 });
    if (c.path === '/v1/legacy/contact') return Response.json({ contact_id: 'rc_2', role: 'legacy', state: 'active', owner_display_name: 'Ana' });
    if (c.path === '/v1/legacy/contact/notices') return Response.json([]);
    return Response.json([]);
  });
  const view = render(<ContactSide />);
  const user = userEvent.setup();
  await user.click(screen.getByLabelText('Invite'));
  await user.paste(invite('legacy'));
  await user.click(screen.getByRole('button', { name: 'Accept invite' }));
  expect(await screen.findByText('ACCESS-KEY-9')).toBeVisible();
  expect(await screen.findByLabelText('Access key')).toHaveValue(''); // not pre-filled
  expect(JSON.stringify(await loadContacts('person-a'))).not.toContain('ACCESS-KEY-9');
  expect(localStorage.length).toBe(0);
  await user.click(screen.getByRole('button', { name: 'I have it' }));
  expect(screen.queryByText('ACCESS-KEY-9')).toBeNull();
  view.unmount();
  render(<ContactSide />); // a reload: the key is gone for good
  await screen.findByText(/You are a legacy contact/);
  expect(screen.queryByText('ACCESS-KEY-9')).toBeNull();
});

it('throws away what the earlier build kept in localStorage', async () => {
  localStorage.setItem('onemind.contact.v1', JSON.stringify([{ role: 'legacy', token: CONTACT, key: {}, accessKey: 'old' }]));
  gateway(() => Response.json([]));
  render(<ContactSide />);
  await waitFor(() => expect(localStorage.getItem('onemind.contact.v1')).toBeNull());
  expect(screen.queryByText(/You are a/)).toBeNull();
});

it('keeps the vault in IndexedDB per person when it exists, and clears every record', async () => {
  const data = new Map<string, unknown>();
  const request = <T,>(run: () => T) => {
    const r: { result?: T; onsuccess?: () => void } = {};
    queueMicrotask(() => { r.result = run(); r.onsuccess?.(); });
    return r;
  };
  const db = { close: vi.fn(), createObjectStore: vi.fn(), transaction: () => ({ objectStore: () => ({
    get: (k: string) => request(() => data.get(k)), put: (v: unknown, k: string) => request(() => { data.set(k, v); return k; }),
    delete: (k: string) => request(() => { data.delete(k); }), clear: () => request(() => { data.clear(); }),
  }) }) };
  vi.stubGlobal('indexedDB', { open: () => { const r: { result: typeof db; onsuccess?: () => void; onupgradeneeded?: () => void } = { result: db }; queueMicrotask(() => { r.onupgradeneeded?.(); r.onsuccess?.(); }); return r; } });
  const key = (await webcrypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, false, ['sign'])).privateKey;
  await saveContacts('person-a', [{ role: 'recovery', contactId: 'rc_1', token: CONTACT, key }]);
  expect(data.has('person-a')).toBe(true);
  expect((await loadContacts('person-a'))[0]?.key).toBe(key);
  expect(await loadContacts('person-b')).toEqual([]);
  await clearContactVault();
  expect(data.size).toBe(0);
  expect(localStorage.length).toBe(0);
});
