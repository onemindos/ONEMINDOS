// SPDX-License-Identifier: Apache-2.0
// The Backups screens added for the screen-gap pass: per-destination status, removing a destination, one backup run, one
// restore point (folders and a file download), one restore, an independent copy and finding a copy on a fresh box.
import { configure, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../../App';
import { DEMO_TOKENS } from '../../api/fixtures';
import { MockApi } from '../../api/mock';
import { SessionProvider } from '../../session';

configure({ asyncUtilTimeout: 8000 });
const DEST = 'dst_0123456789abcdef';
const SNAP = 'a'.repeat(64);
const KEY = 'ABCD-'.repeat(12) + 'ABCD'; // the shape of a kit recovery key, not a real one
const json = (body: unknown, code = 200) => new Response(JSON.stringify(body), { status: code, headers: { 'content-type': 'application/json' } });
type Call = { method: string; path: string; search: string; body: Record<string, unknown>; idem: string | null };

function mount(token = 'owner-demo', extra?: (path: string, init?: RequestInit) => Response | undefined) {
  const calls: Call[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    const u = new URL(String(url));
    const path = u.pathname;
    calls.push({ method: init?.method ?? 'GET', path, search: u.search, body: init?.body ? JSON.parse(String(init.body)) : {}, idem: new Headers(init?.headers).get('Idempotency-Key') });
    const custom = extra?.(path, init);
    if (custom) return custom;
    if (path === '/v1/backups/status') return json({ health: 'ok', reason: null, last_success_at: '2026-11-14T12:00:00Z', last_verified_restore_at: null, next_run_at: '2026-12-07T03:00:00Z', badges: { box: { state: 'backed_up' } },
      destinations: [{ id: DEST, status: 'partial', last_success_at: '2026-11-13T03:00:00Z' }] });
    if (path === '/v1/backups/destinations') return json([{ id: DEST, label: 'Garage disk', kind: 'usb', primary: true, append_only: false }]);
    if (path === '/v1/backups/runs') return json([{ id: 'run_9', destination_id: DEST, state: 'failed', started_at: '2026-11-14T03:00:00Z', finished_at: '2026-11-14T03:05:00Z', error: 'disk full' }]);
    if (path === '/v1/backups/runs/run_9') return json({ id: 'run_9', action_id: 'act_run', destination_id: DEST, state: 'failed', started_at: '2026-11-14T03:00:00Z', finished_at: '2026-11-14T03:05:00Z', bytes_done: 1500000, units: [{ unit: 'app:notes', state: 'succeeded' }, { unit: 'system', state: 'failed', error: 'disk full' }], error: 'disk full' });
    if (path === '/v1/backups/snapshots') return json([{ id: SNAP, short_id: 'aaaaaaaa', unit: 'app:notes', app_id: 'notes', taken_at: '2026-11-20T03:00:00Z', reason: 'scheduled', paths: ['/data/notes'], verified_at: null }]);
    if (path === `/v1/backups/snapshots/${SNAP}`) return json({ id: SNAP, short_id: 'aaaaaaaa', unit: 'app:notes', app_id: 'notes', taken_at: '2026-11-20T03:00:00Z', reason: 'scheduled', paths: ['/data/notes'], verified_at: null });
    if (path === `/v1/backups/snapshots/${SNAP}/tree`) return json(u.searchParams.get('path') === '/' ? [{ name: 'data', path: '/data', type: 'dir', size: 0 }] : [{ name: 'todo.txt', path: '/data/todo.txt', type: 'file', size: 2048 }]);
    if (path === '/v1/restores') return json([{ id: 'rst_1', action_id: 'act_9', state: 'rolled_back', plan: { summary: 'Restore notes to an earlier day' }, error: null }]);
    if (path === '/v1/restores/rst_1') return json({ id: 'rst_1', action_id: 'act_9', state: 'rolled_back', target: 'in_place', plan: { summary: 'Restore notes to an earlier day', warnings: ['crash-consistent only'] }, steps: [{ name: 'stop notes', state: 'succeeded' }, { name: 'put the data back', state: 'failed' }], created_at: '2026-11-21T03:00:00Z', error: 'health check failed' });
    if (path === '/v1/backups/verifications' || path === '/v1/backups/content') return json([]);
    return json({ error: 'not_found', message: path }, 404);
  }));
  window.sessionStorage.setItem('onemind.token', token);
  render(<MemoryRouter initialEntries={['/backups']}><SessionProvider deps={{ mock: false, makeApi: () => new MockApi(token), knownPrincipal: () => DEMO_TOKENS[token] }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return calls;
}
afterEach(() => { vi.unstubAllGlobals(); window.sessionStorage.clear(); });

it('shows each destination with its own result, last success and next run, in plain words', async () => {
  mount();
  const item = (await screen.findByText('Garage disk')).closest('li')!;
  expect(within(item).getByText('Partly worked')).toBeInTheDocument();
  expect(within(item).getByText(/Did not work/)).toBeInTheDocument();
  expect(within(item).getByText(/disk full/)).toBeInTheDocument();
  expect(within(item).getByText('Next run').nextSibling).not.toHaveTextContent('Not scheduled');
  expect(document.body.textContent).not.toContain(DEST);
  expect(document.body.textContent).not.toContain('run_9');
});

it('opens one backup run with what it saved, and no internal ids', async () => {
  const calls = mount();
  const u = userEvent.setup();
  await u.click((await screen.findAllByRole('button', { name: /Details of the run/ }))[0]!);
  const dialog = await screen.findByRole('dialog', { name: 'Backup run' });
  expect(await within(dialog).findByText('notes (app data) · Worked')).toBeInTheDocument();
  expect(within(dialog).getByText('The box itself (settings and system data) · Did not work · disk full')).toBeInTheDocument();
  expect(within(dialog).getByText('1.5 MB')).toBeInTheDocument();
  expect(within(dialog).getByRole('link', { name: 'Open the request in Approvals' })).toHaveAttribute('href', '/approvals?highlight=act_run');
  expect(calls.some((c) => c.path === '/v1/backups/runs/run_9' && c.method === 'GET')).toBe(true);
});

it('files a removal request for a destination: DELETE, one key, never approved', async () => {
  const calls = mount('owner-demo', (path, init) => path === `/v1/backups/destinations/${DEST}` && init?.method === 'DELETE'
    ? json({ id: 'act_rm', type: 'backup.destination.remove', state: 'awaiting_approval', idempotency_key: new Headers(init.headers).get('Idempotency-Key') }, 202) : undefined);
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Remove Garage disk' }));
  const dialog = await screen.findByRole('alertdialog');
  expect(within(dialog).getByText(/never deletes them/)).toBeInTheDocument();
  await u.click(within(dialog).getByRole('button', { name: 'File removal request' }));
  expect(await screen.findByText(/stays until an owner approves it/)).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Open it in Approvals' })).toHaveAttribute('href', '/approvals?highlight=act_rm');
  const del = calls.find((c) => c.method === 'DELETE')!;
  expect(del.idem).toBeTruthy();
  expect(calls.some((c) => c.path.includes('/approve'))).toBe(false);
});

it('browses a restore point (owner): folders, then a file download, all through the gateway', async () => {
  const calls = mount('owner-demo', (path) => path.endsWith('/file') ? new Response('hello', { status: 200, headers: { 'content-type': 'application/octet-stream' } }) : undefined);
  vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: () => 'blob:x', revokeObjectURL: () => undefined }));
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: /Look inside the restore point of notes/ }));
  const dialog = await screen.findByRole('dialog', { name: 'Restore point' });
  expect(await within(dialog).findByText('notes (app data)')).toBeInTheDocument();
  await u.click(await within(dialog).findByRole('button', { name: 'Open folder data' }));
  await u.click(await within(dialog).findByRole('button', { name: 'Download todo.txt' }));
  await waitFor(() => expect(calls.some((c) => c.path.endsWith('/file') && c.search === '?path=%2Fdata%2Ftodo.txt')).toBe(true));
  expect(calls.some((c) => c.path.endsWith('/tree') && c.search === '?path=%2Fdata')).toBe(true);
});

it('does not offer the inside of a backup to an adult', async () => {
  const calls = mount('adult-demo');
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: /Look inside the restore point of notes/ }));
  const dialog = await screen.findByRole('dialog', { name: 'Restore point' });
  expect(await within(dialog).findByText('Only an owner can look inside a backup.')).toBeInTheDocument();
  expect(calls.some((c) => c.path.endsWith('/tree'))).toBe(false);
});

it('opens one restore with its steps and why it was undone', async () => {
  mount();
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: /Details of the restore Restore notes/ }));
  const dialog = await screen.findByRole('dialog', { name: 'Restore' });
  expect(await within(dialog).findByText('put the data back · Did not work')).toBeInTheDocument();
  expect(within(dialog).getByText('Undone automatically')).toBeInTheDocument();
  expect(within(dialog).getByText('health check failed')).toBeInTheDocument();
  expect(within(dialog).getByText('Back inside the app')).toBeInTheDocument();
});

it('asks for an independent copy with a write-only recovery key, then clears it', async () => {
  const calls = mount('owner-demo', (path, init) => path === '/v1/backups/copies' && init?.method === 'POST'
    ? json({ id: 'act_copy', type: 'box.export', state: 'awaiting_approval' }, 202) : undefined);
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Ask for an independent copy on Garage disk' }));
  const dialog = await screen.findByRole('alertdialog');
  const send = within(dialog).getByRole('button', { name: 'File request' });
  expect(send).toBeDisabled();
  const key = within(dialog).getByLabelText('Recovery key (from your kit)');
  expect(key).toHaveAttribute('type', 'password');
  await u.type(key, 'short');
  expect(send).toBeDisabled();
  await u.clear(key);
  await u.type(key, KEY);
  await u.click(send);
  expect(await screen.findByText(/nothing is copied until an owner approves it/)).toBeInTheDocument();
  const post = calls.find((c) => c.path === '/v1/backups/copies')!;
  expect(post.body).toEqual({ destination_id: DEST, recovery_key: KEY });
  expect(post.idem).toBeTruthy();
  expect(document.body.textContent).not.toContain(KEY);
});

it('finds a copy on a fresh box and reports a refusal in plain words when the box is already set up', async () => {
  let answer: Response = json({ candidate: { copy_id: 'c'.repeat(32), created_at: '2026-11-10T03:00:00Z', backed_up_at: '2026-11-09T03:00:00Z' }, rejected_candidates: 1 });
  const calls = mount('owner-demo', (path) => path === '/v1/onboarding/restore/copy' ? answer : undefined);
  const u = userEvent.setup();
  const card = within(await screen.findByRole('region', { name: 'Find a whole-box copy' }));
  await u.type(card.getByLabelText('Old box ID'), 'box-old');
  await u.type(card.getByLabelText(/Old box fingerprint/), 'f'.repeat(64));
  await u.type(card.getByLabelText('Recovery key (from the kit)'), KEY);
  await u.click(card.getByRole('button', { name: 'Look for the copy' }));
  expect(await card.findByText(/Found a copy that matches your kit/)).toBeInTheDocument();
  expect(card.getByText(/1 other copy\(ies\) did not check out/)).toBeInTheDocument();
  expect(calls.find((c) => c.path === '/v1/onboarding/restore/copy')!.body).toMatchObject({ destination_id: DEST, box_id: 'box-old', root_fingerprint: 'f'.repeat(64) });
  answer = json({ error: 'stale_precondition', message: 'sovereign copy discovery is for a fresh box' }, 409);
  await u.type(card.getByLabelText('Recovery key (from the kit)'), KEY);
  await u.click(card.getByRole('button', { name: 'Look for the copy' }));
  expect(await card.findByRole('alert')).toHaveTextContent('already set up');
});
