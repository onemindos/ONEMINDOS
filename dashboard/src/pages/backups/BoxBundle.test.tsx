// SPDX-License-Identifier: Apache-2.0
// Backups > Box bundle: export (preview, request, one download) and import (inspect, then a plan-bound request).
import { configure, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../../App';
import { DEMO_TOKENS } from '../../api/fixtures';
import { MockApi } from '../../api/mock';
import { SessionProvider } from '../../session';

configure({ asyncUtilTimeout: 8000 });
const KEY = 'ABCD-'.repeat(12) + 'ABCD';
const json = (body: unknown, code = 200) => new Response(JSON.stringify(body), { status: code, headers: { 'content-type': 'application/json' } });
type Call = { method: string; path: string; body: Record<string, unknown>; idem: string | null };
const PLAN = [
  { section: 'box', field: 'box_name', current: 'Home', incoming: 'Cabin', action: 'change' },
  { section: 'box', field: 'time_zone', current: 'UTC', incoming: 'UTC', action: 'same' },
  { section: 'updates', field: 'policy', current: {}, incoming: { mode: 'manual' }, action: 'change' },
  { section: 'backups', field: 'choice', current: 'a', incoming: 'b', action: 'needs_owner' }];

function mount(extra: (path: string) => Response | undefined = () => undefined) {
  const calls: Call[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    const path = new URL(String(url)).pathname;
    calls.push({ method: init?.method ?? 'GET', path, body: init?.body ? JSON.parse(String(init.body)) : {}, idem: new Headers(init?.headers).get('Idempotency-Key') });
    const custom = extra(path);
    if (custom) return custom;
    if (path === '/v1/backups/status') return json({ health: 'ok', reason: null, last_success_at: null, last_verified_restore_at: null, next_run_at: null, badges: { box: { state: 'backed_up' } }, destinations: [] });
    if (['/v1/backups/destinations', '/v1/backups/runs', '/v1/backups/verifications', '/v1/backups/content'].includes(path)) return json([]);
    if (path === '/v1/box/bundle/preview') return json({ layers: [{ id: 'box_config', items: 3 }], excluded: [{ what: 'backup destination dst_x: password', why: 'secrets never leave the box' }], not_yet: ['people', 'apps'] });
    if (path === '/v1/box/imports/inspect') return json({ bundle_sha256: 'a'.repeat(64), source: { box_name: 'Cabin box', instance_id: 'inst', created_at: '2026-12-01T10:00:00Z' }, layers: [{ id: 'box_config', importable: true }, { id: 'apps', importable: false }], unknown_layers: [], excluded: [], skipped: [], plan: PLAN });
    if (path === '/v1/box/imports') return json({ id: 'act_import', type: 'box.import', state: 'awaiting_approval' }, 202);
    if (path === '/v1/box/exports') return json({ id: 'act_export', type: 'box.export', state: 'awaiting_approval' }, 202);
    return json({ error: 'not_found', message: path }, 404);
  }));
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  render(<MemoryRouter initialEntries={['/backups']}><SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'), knownPrincipal: () => DEMO_TOKENS['owner-demo'] }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return calls;
}
afterEach(() => { vi.unstubAllGlobals(); window.sessionStorage.clear(); });

it('shows what a bundle would hold, in plain words, with what is left out', async () => {
  mount();
  const card = within(await screen.findByRole('region', { name: 'Export a bundle' }));
  expect(await card.findByText(/Box settings: name, time zone/)).toBeInTheDocument();
  expect(card.getByText(/secrets never leave the box/)).toBeInTheDocument();
  expect(card.getByText(/Not in a bundle yet: People and their sign-in; Installed apps/)).toBeInTheDocument();
});

it('files an export with the kit key, then downloads the approved file once', async () => {
  const calls = mount((path) => path === '/v1/box/exports/act_export/file'
    ? json({ filename: 'box.omb', sha256: 'b'.repeat(64), size: 3, bundle: btoa('abc') }) : undefined);
  const u = userEvent.setup();
  const card = within(await screen.findByRole('region', { name: 'Export a bundle' }));
  await u.click(card.getByRole('button', { name: 'Export now…' }));
  const dialog = await screen.findByRole('alertdialog');
  const send = within(dialog).getByRole('button', { name: 'File request' });
  expect(send).toBeDisabled();
  await u.type(within(dialog).getByLabelText('Recovery key (from your kit)'), KEY);
  await u.click(send);
  expect(await card.findByText(/Your export request is filed/)).toBeInTheDocument();
  const post = calls.find((c) => c.path === '/v1/box/exports')!;
  expect(post.body).toEqual({ recovery_key: KEY });
  expect(post.idem).toBeTruthy();
  expect(document.body.textContent).not.toContain(KEY);
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined);
  (URL as unknown as { createObjectURL: () => string }).createObjectURL = () => 'blob:x';
  (URL as unknown as { revokeObjectURL: () => void }).revokeObjectURL = () => undefined;
  await u.click(card.getByRole('button', { name: 'Download the bundle' }));
  expect(await card.findByText(/Saved box.omb/)).toBeInTheDocument();
  expect(card.queryByRole('button', { name: 'Download the bundle' })).not.toBeInTheDocument();
});

it('says the export is not approved yet when the file is not ready', async () => {
  mount((path) => path === '/v1/box/exports/act_export/file' ? json({ error: 'not_found', message: 'no' }, 404) : undefined);
  const u = userEvent.setup();
  const card = within(await screen.findByRole('region', { name: 'Export a bundle' }));
  await u.click(card.getByRole('button', { name: 'Export now…' }));
  await u.type(within(await screen.findByRole('alertdialog')).getByLabelText('Recovery key (from your kit)'), KEY);
  await u.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'File request' }));
  await u.click(await card.findByRole('button', { name: 'Download the bundle' }));
  expect(await card.findByText(/has to be approved first/)).toBeInTheDocument();
});

it('looks inside a bundle, shows the plan, and files an import of the chosen parts only', async () => {
  const calls = mount();
  const u = userEvent.setup();
  const card = within(await screen.findByRole('region', { name: 'Restore a OneMind box' }));
  const file = new File([new Uint8Array([1, 2, 3])], 'box.omb', { type: 'application/octet-stream' });
  await u.upload(card.getByLabelText('Bundle file (.omb)'), file);
  await u.type(card.getByLabelText('Recovery key (from the kit)'), KEY);
  await waitFor(() => expect(card.getByRole('button', { name: 'Look inside' })).toBeEnabled());
  await u.click(card.getByRole('button', { name: 'Look inside' }));
  expect(await card.findByText(/From the box “Cabin box”/)).toBeInTheDocument();
  const table = card.getByRole('table', { name: 'What an import would do' });
  expect(within(table).getAllByText('Would change')).toHaveLength(2);
  expect(within(table).getByText('Only you can finish this')).toBeInTheDocument();
  expect(card.getByText(/cannot import yet are shown to you but never applied: Installed apps/)).toBeInTheDocument();
  expect(calls.find((c) => c.path === '/v1/box/imports/inspect')!.body).toMatchObject({ bundle: btoa('\x01\x02\x03'), recovery_key: KEY });
  await u.click(card.getByRole('checkbox', { name: 'Update policy' }));
  await u.click(card.getByRole('button', { name: 'Ask to import' }));
  expect(await card.findByText(/nothing changes until you approve it/)).toBeInTheDocument();
  const post = calls.find((c) => c.path === '/v1/box/imports')!;
  expect(post.body).toMatchObject({ sections: ['box'], recovery_key: KEY });
  expect(document.body.textContent).not.toContain(KEY);
});
