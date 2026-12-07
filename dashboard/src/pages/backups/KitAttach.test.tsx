// SPDX-License-Identifier: Apache-2.0
// Backups > "Attach your kit to new destinations": the owner types the printed key back (POST /v1/backups/kit/attach).
import { configure, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../../App';
import { DEMO_TOKENS } from '../../api/fixtures';
import { MockApi } from '../../api/mock';
import { SessionProvider } from '../../session';
import { splitKey } from './KitAttach';

configure({ asyncUtilTimeout: 8000 });
const DEST = 'dst_0123456789abcdef';
const KEY = 'ABCD-'.repeat(13) + 'EFGH'; // the shape of a printed key and its check group, not a real one
const json = (body: unknown, code = 200) => new Response(JSON.stringify(body), { status: code, headers: { 'content-type': 'application/json' } });
type Call = { method: string; path: string; body: Record<string, unknown>; idem: string | null };
const kit = (uncovered: string[]) => ({ state: 'confirmed', issued_at: '2026-11-01T00:00:00Z', confirmed_at: '2026-11-01T00:10:00Z', fingerprint: 'f'.repeat(64), positions: [1, 2], disk_key_included: false, disk_key_kit: null, uncovered_destinations: uncovered });

function mount(token: string, attach: () => Response, uncovered = [DEST]) {
  const calls: Call[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    const path = new URL(String(url)).pathname;
    calls.push({ method: init?.method ?? 'GET', path, body: init?.body ? JSON.parse(String(init.body)) : {}, idem: new Headers(init?.headers).get('Idempotency-Key') });
    if (path === '/v1/backups/status') return json({ health: 'ok', reason: null, last_success_at: null, last_verified_restore_at: null, next_run_at: null, badges: { box: { state: 'backed_up' } }, destinations: [] });
    if (path === '/v1/backups/destinations') return json([{ id: DEST, label: 'Garage disk', kind: 'usb', primary: true, append_only: false }]);
    if (path === '/v1/backups/kit') return json(kit(uncovered));
    if (path === '/v1/backups/kit/attach') return attach();
    if (['/v1/backups/runs', '/v1/backups/verifications', '/v1/backups/content'].includes(path)) return json([]);
    return json({ error: 'not_found', message: path }, 404);
  }));
  window.sessionStorage.setItem('onemind.token', token);
  render(<MemoryRouter initialEntries={['/backups']}><SessionProvider deps={{ mock: false, makeApi: () => new MockApi(token), knownPrincipal: () => DEMO_TOKENS[token] }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return calls;
}
afterEach(() => { vi.unstubAllGlobals(); window.sessionStorage.clear(); });

it('splits the printed key into 13 groups and the check group, ignoring dashes, spaces and case', () => {
  expect(splitKey(KEY.toLowerCase().replace(/-/g, ' '))).toEqual({ groups: Array(13).fill('ABCD'), check: 'EFGH' });
  expect(splitKey('ABCD-EFGH')).toBeUndefined();
  expect(splitKey('1BCD-'.repeat(14))).toBeUndefined();
});

it('names the destinations the kit does not cover yet and attaches it with the typed key, then forgets the key', async () => {
  const calls = mount('owner-demo', () => json({ action: { id: 'act_attach', state: 'succeeded' }, kit: kit([]) }));
  const u = userEvent.setup();
  const card = within(await screen.findByRole('region', { name: 'Attach your kit to new destinations' }));
  expect(card.getByText(/Garage disk/)).toBeInTheDocument();
  await u.click(card.getByRole('button', { name: 'Attach the kit…' }));
  const dialog = await screen.findByRole('alertdialog');
  const send = within(dialog).getByRole('button', { name: 'Attach the kit' });
  const field = within(dialog).getByLabelText('Printed key');
  expect(field).toHaveAttribute('type', 'password');
  expect(send).toBeDisabled();
  await u.type(field, KEY);
  await u.click(send);
  expect(await screen.findByText('The kit now covers every destination.')).toBeInTheDocument();
  const post = calls.find((c) => c.path === '/v1/backups/kit/attach')!;
  expect(post.body).toEqual({ groups: Array(13).fill('ABCD'), check: 'EFGH' });
  expect(post.idem).toBeTruthy();
  expect(document.body.textContent).not.toContain(KEY);
  expect(document.body.textContent).not.toContain(DEST);
});

it('says in plain words when the key is not this box’s current kit, and when approval is still needed', async () => {
  let answer = json({ error: 'conflict', message: 'x', reason: 'kit_key_wrong' }, 409);
  mount('owner-demo', () => answer);
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Attach the kit…' }));
  const dialog = await screen.findByRole('alertdialog');
  await u.type(within(dialog).getByLabelText('Printed key'), KEY);
  await u.click(within(dialog).getByRole('button', { name: 'Attach the kit' }));
  expect(await within(dialog).findByRole('alert')).toHaveTextContent('not the current kit');
  answer = json({ error: 'unauthenticated', message: 'step up', reason: 'step_up_required' }, 401);
  await u.click(within(dialog).getByRole('button', { name: 'Try again' }));
  expect(await screen.findByText(/waits for your approval/)).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Open it in Approvals' })).toHaveAttribute('href', '/approvals');
});

it('shows nothing when every destination is covered', async () => {
  mount('owner-demo', () => json({}), []);
  await screen.findByText('Garage disk');
  expect(screen.queryByRole('region', { name: 'Attach your kit to new destinations' })).not.toBeInTheDocument();
});
