// SPDX-License-Identifier: Apache-2.0
// Places, window-wide uploads, and backup facts from the hub's own runs and file change times.
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { App } from '../../App';
import { DEMO_TOKENS } from '../../api/fixtures';
import { MockApi } from '../../api/mock';
import { SessionProvider } from '../../session';
import { seriousViolations } from '../../test/helpers';
import { toBackupState, copiesOf, EXPORT_FILE } from './backupFacts';
import { primaryFact } from './FilesAtlas';

const LAST = '2026-11-21T02:10:00Z';
const NEXT = '2026-11-22T02:10:00Z';
const roots = [
  { root: 'home:owner', kind: 'home', name: 'My files', path: '/', access: 'read-write', writable: true, used_bytes: 2000, quota_bytes: null, free_bytes: 5_000_000 },
  { root: 'shared', kind: 'shared', name: 'Shared', path: '/', access: 'read-write', writable: true, used_bytes: 1000, quota_bytes: null, free_bytes: 5_000_000 },
];
const entries = [
  { name: 'Seeds', path: '/Seeds', type: 'dir', size: null, mtime: '2026-11-19T10:00:00Z' },
  { name: 'plan.pdf', path: '/plan.pdf', type: 'file', size: 480_000, mtime: '2026-11-20T10:00:00Z' },
  { name: 'vent-rules.yaml', path: '/vent-rules.yaml', type: 'file', size: 3_000, mtime: '2026-11-21T09:00:00Z' },
];
const status = (over: Record<string, unknown> = {}) => ({
  health: 'ok', next_run_at: NEXT, copies: 2,
  destinations: [{ id: 'd1', kind: 'usb', label: 'black-usb', primary: true }, { id: 'd2', kind: 'peer', label: 'rosa-box', primary: false }],
  badges: { box: { state: 'ok' }, system: { state: 'ok', last_success_at: LAST }, apps: {} },
  builtin_units: [{ unit: 'gateway', in_snapshot: true }, { unit: 'builtin:files', in_snapshot: true, dirs: [{ name: 'ONEMIND_FILES_ROOT', configured: true, carried: true }] }],
  ...over,
});
/** One run as GET /v1/backups/runs returns it (core backups/store.py run_json). */
const run = (dest: string, startedAt: string, opts: { system?: string; exportOk?: boolean; state?: string } = {}) => ({
  id: `run-${dest}-${startedAt}`, destination_id: dest, state: opts.state ?? 'succeeded', started_at: startedAt, finished_at: startedAt,
  units: [{ unit: 'system', state: opts.system ?? 'succeeded' }], hooks: [{ unit: 'builtins', phase: 'pre', command: EXPORT_FILE, ok: opts.exportOk ?? true }],
});
const RUNS = [run('d1', LAST)];
type Call = { method: string; path: string; search: URLSearchParams };
const json = (v: unknown, code = 200, headers: Record<string, string> = {}) => new Response(JSON.stringify(v), { status: code, headers: { 'content-type': 'application/json', ...headers } });

function mount(opts: { backups?: unknown; runs?: unknown; backupsStatus?: number; token?: keyof typeof DEMO_TOKENS; noPrincipal?: boolean } = {}) {
  const calls: Call[] = [];
  const token = opts.token ?? 'owner-demo';
  vi.stubGlobal('fetch', vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    const u = new URL(String(url), 'http://hub.test');
    const c: Call = { method: init?.method ?? 'GET', path: u.pathname, search: u.searchParams };
    calls.push(c);
    if (c.path === '/v1/files/roots') return json(roots);
    if (c.path === '/v1/files/list') return json(entries);
    if (c.path === '/v1/backups/runs') return json(opts.runs ?? RUNS);
    if (c.path === '/v1/backups/status') return opts.backupsStatus ? json({ error: 'permission_denied', message: 'no' }, opts.backupsStatus) : json(opts.backups ?? status());
    if (c.path === '/v1/storage/devices') return json([{ path: '/dev/nvme0n1', model: 'hub NVMe', role: 'data', size_bytes: 2_000_000_000_000, health: { verdict: 'ok', temperature_c: 41 } }]);
    if (c.path === '/v1/files/uploads' && c.method === 'POST') return new Response('{}', { status: 201, headers: { Location: '/v1/files/uploads/upl_1', 'Upload-Offset': '0' } });
    if (c.path === '/v1/files/uploads/upl_1' && c.method === 'PATCH') return new Response(null, { status: 204, headers: { 'Upload-Offset': '3' } });
    return json([]);
  }));
  window.sessionStorage.setItem('onemind.token', token);
  const api = Object.assign(new MockApi(token), {
    me: async () => ({ principal: DEMO_TOKENS[token], token: null, session: null, passkeys: 0, scopes: DEMO_TOKENS[token]?.role === 'owner' ? ['*'] : [], capabilities: [], step_up: { passkeys_active: false, require_passkey_approval: false } }),
  });
  render(<MemoryRouter initialEntries={['/files']}><SessionProvider deps={{ mock: false, makeApi: () => api, knownPrincipal: () => (opts.noPrincipal ? undefined : DEMO_TOKENS[token]) }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return calls;
}
afterEach(() => {
  window.localStorage.removeItem('onemind.files.view');
  vi.unstubAllGlobals();
});

describe('backup facts', () => {
  const now = Date.parse(LAST);
  it('names the last run to the primary that carried Files', () => {
    const st = toBackupState(status(), RUNS);
    expect(st.lastPrimaryCopyAt).toBe(new Date(LAST).toISOString());
    expect(primaryFact(st, now)).toMatch(/^Last backup to black-usb at /);
    expect(st.others.map((d) => d.label)).toEqual(['rosa-box']);
  });
  it('a failed primary run, a run elsewhere, no run, or folders that do not travel give no time', () => {
    for (const runs of [[run('d1', LAST, { system: 'failed', state: 'failed' })], [run('d1', LAST, { exportOk: false })], [run('d2', LAST)], []])
      expect(toBackupState(status(), runs).lastPrimaryCopyAt).toBeNull();
    expect(toBackupState(status({ builtin_units: [{ unit: 'builtin:files', dirs: [{ configured: true, carried: false }] }] }), RUNS).lastPrimaryCopyAt).toBeNull();
    expect(() => toBackupState([], [])).toThrow();
  });
  it('a failing system badge says backups need attention instead of a time', () => {
    const st = toBackupState(status({ badges: { system: { state: 'failing', last_success_at: LAST } } }), RUNS);
    expect(primaryFact(st, now)).toBe('Backups need attention: open Backups');
    expect(primaryFact(toBackupState(status({ destinations: [] }), RUNS), now)).toBe('No backup destination yet');
  });
});

describe('Atlas Files', () => {
  it('opens at the permitted places and links to storage and backup details from the footer', async () => {
    const calls = mount();
    const nav = within(await screen.findByRole('navigation', { name: 'Places' }));
    expect(await nav.findByRole('button', { name: 'My files' })).toHaveAttribute('aria-pressed', 'true');
    expect(nav.getByRole('button', { name: 'Shared' })).toBeInTheDocument();
    expect(nav.getByRole('link', { name: 'Photos' })).toHaveAttribute('href', '/photos');
    expect(nav.getByRole('link', { name: 'Notes' })).toHaveAttribute('href', '/apps/notes');
    expect(nav.queryByText('hub NVMe')).toBeNull();
    expect(nav.queryByText('rosa-box')).toBeNull();
    const footer = within((await screen.findByText(/Last backup to black-usb at/)).closest('footer')!);
    expect(footer.getByRole('link', { name: 'Storage' })).toHaveAttribute('href', '/storage');
    expect(footer.getByRole('link', { name: 'Backups' })).toHaveAttribute('href', '/backups');
    expect(calls.some(c => c.path === '/v1/storage/devices')).toBe(false);
    expect(screen.queryByText(/\bcop(y|ies)\b/)).toBeNull();
    expect(await seriousViolations(screen.getByRole('main'))).toEqual([]);
  });

  it('offers maintenance links and verified backup facts when the hub supplies the owner role', async () => {
    const calls = mount({ noPrincipal: true });
    const footer = within((await screen.findByText(/Last backup to black-usb at/)).closest('footer')!);
    expect(footer.getByRole('link', { name: 'Storage' })).toHaveAttribute('href', '/storage');
    expect(calls.some(c => c.path === '/v1/backups/runs')).toBe(true);
    expect(calls.some(c => c.path === '/v1/storage/devices')).toBe(false);
  });

  it('picking a space in the sidebar lists that space', async () => {
    const calls = mount();
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'Shared' }));
    await waitFor(() => expect(calls.some((c) => c.path === '/v1/files/list' && c.search.get('root') === 'shared')).toBe(true));
  });

  it('a role that may not read backups gets no backup facts, and nothing is guessed', async () => {
    mount({ backupsStatus: 403 });
    await screen.findByRole('button', { name: 'Open plan.pdf' });
    expect(screen.queryByText(/Last backup to/)).toBeNull();
    expect(screen.queryByRole('list', { name: 'Backup destinations' })).toBeNull();
  });

  it('dropping a file uploads it over tus into the open folder', async () => {
    const calls = mount();
    await screen.findByRole('button', { name: 'Open plan.pdf' });
    const zone = screen.getByRole('region', { name: 'Browse files' });
    fireEvent.drop(zone, { dataTransfer: { types: ['Files'], files: [new File(['abc'], 'drop.txt', { type: 'text/plain' })] } });
    await waitFor(() => expect(calls.some((c) => c.method === 'PATCH' && c.path === '/v1/files/uploads/upl_1')).toBe(true));
  });
});

describe('per-file copy count (ctime, never mtime)', () => {
  const changed = (iso: string) => ({ changed_at: iso });
  const state = toBackupState(status(), [run('d1', '2026-11-21T02:10:00Z'), run('d2', '2026-11-20T02:10:00Z')]);
  it('counts the destinations whose newest Files run started after the file last changed', () => {
    expect(copiesOf(state, '2026-11-19T10:00:00Z')).toEqual({ have: 2, of: 2, holding: ['black-usb', 'rosa-box'], missing: [] });
    expect(copiesOf(state, '2026-11-20T12:00:00Z')).toMatchObject({ have: 1, holding: ['black-usb'], missing: ['rosa-box'] });
    expect(copiesOf(state, '2026-11-21T09:00:00Z')).toMatchObject({ have: 0, of: 2 });
  });
  it('says nothing without ctime or a destination, and a failed run does not count', () => {
    expect(copiesOf(state, undefined)).toBeUndefined();
    expect(copiesOf(state, 'not a date')).toBeUndefined();
    expect(copiesOf(toBackupState(status({ destinations: [] }), []), '2026-11-19T10:00:00Z')).toBeUndefined();
    expect(copiesOf(toBackupState(status(), [run('d1', LAST, { system: 'failed', state: 'failed' })]), '2026-11-19T10:00:00Z')).toMatchObject({ have: 0 });
  });
  it('selection shows how many backups hold each file, from the box\'s own change time', async () => {
    const withCtime = [
      { name: 'plan.pdf', path: '/plan.pdf', type: 'file', size: 480_000, mtime: '2020-01-01T00:00:00Z', ...changed('2026-11-19T10:00:00Z') },
      { name: 'new.txt', path: '/new.txt', type: 'file', size: 10, mtime: '2020-01-01T00:00:00Z', ...changed('2026-11-21T09:00:00Z') }];
    vi.stubGlobal('fetch', vi.fn(async (url: string | URL | Request) => {
      const path = new URL(String(url), 'http://hub.test').pathname;
      if (path === '/v1/files/roots') return json(roots);
      if (path === '/v1/files/list') return json(withCtime);
      if (path === '/v1/backups/runs') return json([run('d1', LAST), run('d2', '2026-11-20T02:10:00Z')]);
      if (path === '/v1/backups/status') return json(status());
      return json([]);
    }));
    window.sessionStorage.setItem('onemind.token', 'owner-demo');
    render(<MemoryRouter initialEntries={['/files']}><SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'), knownPrincipal: () => DEMO_TOKENS['owner-demo'] }}><App mock={false} /></SessionProvider></MemoryRouter>);
    const plan = await screen.findByRole('button', { name: 'Open plan.pdf' });
    await screen.findByText(/Last backup to black-usb at/);
    fireEvent.click(plan, { detail: 1 });
    const selected = within(screen.getByRole('group', { name: 'Selection actions' }));
    expect(selected.getByText('2 of 2 copies of this version')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Open new.txt' }), { detail: 1 });
    expect(selected.getByText('Not backed up since it changed')).toBeInTheDocument();
  });
});
