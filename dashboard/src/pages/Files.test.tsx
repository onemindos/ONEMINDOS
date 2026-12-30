// SPDX-License-Identifier: Apache-2.0
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { BrowserRouter, MemoryRouter } from 'react-router';
import { afterEach, expect, it, onTestFinished, vi } from 'vitest';
import { App } from '../App';
import { MockApi } from '../api/mock';
import * as webauthn from '../lib/webauthn';
import { SessionProvider } from '../session';
import { seriousViolations } from '../test/helpers';
import { newSpacesDocument, spacesResponse } from '../test/spacesHub';
import { fileDay, fileWhen } from './files/FileRow';
import { postDocument } from '../files/office';

const roots = [{ root: 'home:owner', kind: 'home', name: 'My files', path: '/', access: 'read-write', writable: true, used_bytes: 2000, quota_bytes: null, free_bytes: 5_000_000 }];
const entries = [
  { name: 'Docs', path: '/Docs', type: 'dir', size: null, mtime: '2026-11-20T10:00:00Z' },
  { name: 'notes.txt', path: '/notes.txt', type: 'file', size: 12, mtime: '2026-11-20T10:00:00Z', mime: 'text/plain' },
];
const shellReads = [
  '/v1/agents', '/v1/agents/kill-switch', '/v1/alerts', '/v1/audit/verify', '/v1/builtin-apps', '/v1/events',
  '/v1/instance/mode', '/v1/instance/screen', '/v1/integration-devices', '/v1/legacy/briefing', '/v1/map/packs',
  '/v1/map/twin', '/v1/me', '/v1/me/home', '/v1/me/spaces', '/v1/sites', '/v1/status',
];
const ownerShellReads = [...shellReads, '/v1/find', '/v1/network', '/v1/physical/lockout', '/v1/stop', '/v1/system/display'];
const filesDesktop = newSpacesDocument({ spaces: newSpacesDocument().spaces.map(space => ({ ...space, kind: 'desktop' })) });
const request = { id: 'frq_1', type: 'files.grant.create', plan: { summary: 'app photos gets read-only access to shared:/' }, risk: 'write', state: 'awaiting_approval', reason: null, requested_by: { id: 'agent-1', kind: 'agent' }, expires_at: '2026-11-22T10:00:00Z', plan_sha256: 'sha256:abc', deny_reason: null };
type Call = { method: string; path: string; search: URLSearchParams; headers: Headers; body: string };
const json = (v: unknown, status = 200, headers: Record<string, string> = {}) => new Response(JSON.stringify(v), { status, headers: { 'content-type': 'application/json', ...headers } });
const createdShare = {
  ...request, id: 'frq_share', type: 'files.shares.create',
  one_time: { token: 'oms_x', path: '/v1/share/oms_x', url: 'https://hub.test/v1/share/oms_x' },
};

function mount(handler: (c: Call) => Response | Promise<Response> | undefined = () => undefined, who = 'owner-demo', meReady?: Promise<void>, route = '/files', browserHistory = false) {
  const calls: Call[] = [];
  const fetch = vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    const u = new URL(String(url), 'http://hub.test');
    const c: Call = { method: init?.method ?? 'GET', path: u.pathname, search: u.searchParams, headers: new Headers(init?.headers), body: typeof init?.body === 'string' ? init.body : '' };
    calls.push(c);
    const custom = handler(c);
    if (custom) return custom;
    if (c.method === 'GET' && c.path === '/v1/me/spaces') return spacesResponse(filesDesktop);
    if (c.method === 'GET' && c.path === '/v1/builtin-apps') return json([]);
    const one = c.method === 'GET' ? /^\/v1\/files\/requests\/([^/]+)$/.exec(c.path) : null;
    if (one) { // GET /v1/files/requests/{id}: the request as the list this test serves holds it
      const listed = handler({ ...c, path: '/v1/files/requests' });
      const rows = (listed ? await (await listed).json() : [request]) as { id: string }[];
      const found = rows.find((r) => r.id === decodeURIComponent(one[1]!));
      return found ? json(found) : json({ error: 'not_found', message: 'no such request' }, 404);
    }
    if (c.path === '/v1/files/roots') return json(roots);
    if (c.path === '/v1/files/list') return json(c.search.get('path') === '/Docs' ? [] : entries);
    if (c.path === '/v1/files/preview') return json({ mime: 'text/plain', kind: 'text', size: 12, inline_safe: true, text: { excerpt: 'hello notes', truncated: false } });
    if (c.path === '/v1/files/trash') return json([{ id: 'tr_1', trash: 'home', root: 'home:owner', path: '/old.txt', name: 'old.txt', type: 'file', size: 5, trashed_at: '2026-11-19T10:00:00Z', purge_at: '2026-12-19T10:00:00Z' }]);
    if (c.path === '/v1/files/grants') return json([]);
    if (c.path === '/v1/files/requests') return json([request]);
    return json({ error: 'not_found', message: 'no' }, 404);
  });
  vi.stubGlobal('fetch', fetch);
  window.sessionStorage.setItem('onemind.token', who);
  const api = new MockApi(who);
  if (meReady) {
    const me = api.me.bind(api);
    vi.spyOn(api, 'me').mockImplementation(async () => {
      await meReady;
      return me();
    });
  }
  const app = <SessionProvider deps={{ mock: false, makeApi: () => api }}><App mock={false} /></SessionProvider>;
  if (browserHistory) {
    window.history.replaceState(null, '', route);
    render(<BrowserRouter>{app}</BrowserRouter>);
  } else render(<MemoryRouter initialEntries={[route]}>{app}</MemoryRouter>);
  return calls;
}
afterEach(() => {
  window.sessionStorage.removeItem('onemind.kiosk');
  window.localStorage.removeItem('onemind.files.view');
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

it.each(['owner-demo', 'adult-demo', 'child-demo', 'guest-demo'])('offers ordered and permitted Files actions to %s', async who => {
  if (who === 'guest-demo') mount(c => c.path === '/v1/files/roots' ? json([{ ...roots[0], root: 'shared', kind: 'shared', name: 'Shared', writable: false }]) : undefined, who);
  else mount(() => undefined, who);
  const file = await screen.findByRole('button', { name: 'Open notes.txt' });
  fireEvent.contextMenu(file);
  const menu = screen.getByRole('menu', { name: 'notes.txt' });
  const names = () => within(menu).getAllByRole('menuitem').map(item => item.getAttribute('aria-label'));
  expect(names()).toEqual(['Open', 'Download', ...(['owner-demo', 'adult-demo'].includes(who) ? ['Send to…', 'Share link'] : []),
    ...(who === 'guest-demo' ? [] : ['Rename']), 'History', ...(who === 'guest-demo' ? [] : ['Move to…', 'Move to trash']), ...(who === 'owner-demo' ? ['Add to Home'] : []), 'Select']);
  if (who === 'owner-demo') {
    fireEvent.click(within(menu).getByRole('menuitem', { name: 'Add to Home' }));
    const picker = await screen.findByRole('dialog', { name: 'Add to Home' });
    fireEvent.click(within(picker).getByRole('button', { name: 'Cancel' }));
    fireEvent.contextMenu(file);
  }
  fireEvent.click(within(screen.getByRole('menu', { name: 'notes.txt' })).getByRole('menuitem', { name: 'Open' }));
  expect(await screen.findByText('hello notes')).toBeVisible();
  fireEvent.click(screen.getByRole('button', { name: 'Close preview' }));

  const docs = await screen.findByRole('button', { name: 'Open Docs' });
  fireEvent.contextMenu(docs);
  const folder = screen.getByRole('menu', { name: 'Docs' });
  expect(within(folder).getAllByRole('menuitem').map(item => item.getAttribute('aria-label')))
    .toEqual(who === 'guest-demo' ? ['Open', 'Select'] : ['Open', 'Rename', 'Move to…', 'Move to trash', 'Select']);
  fireEvent.click(within(folder).getByRole('menuitem', { name: 'Open' }));
  expect(await screen.findByText('This folder is empty.')).toBeVisible();
  fireEvent.contextMenu(screen.getByRole('region', { name: 'Folder contents' }));
  expect(within(screen.getByRole('menu', { name: 'Folder actions' })).getAllByRole('menuitem').map(item => item.getAttribute('aria-label')))
    .toEqual([...(who === 'guest-demo' ? [] : ['New folder', 'Upload files']), 'Refresh files', 'Up one folder']);
});

it('hides transfer actions on the box and leaves the browser menu on an input', async () => {
  window.sessionStorage.setItem('onemind.kiosk', '1');
  mount();
  const file = await screen.findByRole('button', { name: 'Open notes.txt' });
  expect(screen.queryByRole('button', { name: 'Upload files' })).toBeNull();
  fireEvent.contextMenu(file, { shiftKey: true });
  const menu = within(screen.getByRole('menu', { name: 'notes.txt' }));
  expect(menu.queryByRole('menuitem', { name: 'Download' })).toBeNull();
  expect(menu.queryByRole('menuitem', { name: 'Add to Home' })).toBeNull();
  fireEvent.keyDown(menu.getByRole('menuitem', { name: 'Open' }), { key: 'Escape' });
  fireEvent.contextMenu(screen.getByRole('region', { name: 'Folder contents' }));
  const folder = within(screen.getByRole('menu', { name: 'Folder actions' }));
  expect(folder.queryByRole('menuitem', { name: 'Upload files' })).toBeNull();
  fireEvent.click(folder.getByRole('menuitem', { name: 'New folder' }));
  expect(fireEvent.contextMenu(await screen.findByRole('textbox', { name: 'Folder name' }))).toBe(true);
});

async function selectFile(entry: string) {
  const target = await screen.findByRole('button', { name: `Open ${entry}` });
  fireEvent.click(target, { detail: 1 });
  expect(target).toHaveAttribute('aria-pressed', 'true');
}

async function openFile(entry: string) {
  const target = await screen.findByRole('button', { name: `Open ${entry}` });
  fireEvent.keyDown(target, { key: 'Enter' });
}

async function filesMenu(u: ReturnType<typeof userEvent.setup>) {
  const frame = within(await screen.findByRole('region', { name: 'Browse files' }));
  await u.click(await frame.findByRole('button', { name: 'Files menu' }));
  return within(await screen.findByRole('menu', { name: 'Files menu' }));
}

const filesPlaces = () => within(screen.getByRole('navigation', { name: 'Places' }));
const findFilesPlaces = async () => within(await screen.findByRole('navigation', { name: 'Places' }));

async function selectionMenu(u: ReturnType<typeof userEvent.setup>) {
  await u.click(await screen.findByRole('button', { name: 'More selection actions' }));
  return within(await screen.findByRole('menu', { name: 'More selection actions' }));
}

async function pickSelection(u: ReturnType<typeof userEvent.setup>, name: string) {
  await u.click((await selectionMenu(u)).getByRole('menuitem', { name }));
}

async function fileAction(u: ReturnType<typeof userEvent.setup>, entry: string, via: string, label: string, button: string) {
  if (via === 'button') {
    await selectFile(entry);
    if (['Send to…', 'History', 'Rename'].includes(label)) await pickSelection(u, label);
    else await u.click(await screen.findByRole('button', { name: button }));
  }
  else {
    const target = await screen.findByRole('button', { name: `Open ${entry}` });
    fireEvent.contextMenu(target);
    await u.click(within(screen.getByRole('menu', { name: entry })).getByRole('menuitem', { name: label }));
  }
}

it('keeps Shift+F10 in an existing file menu', async () => {
  mount();
  fireEvent.contextMenu(await screen.findByRole('button', { name: 'Open notes.txt' }));
  const menu = screen.getByRole('menu', { name: 'notes.txt' });
  const send = within(menu).getByRole('menuitem', { name: 'Send to…' });
  fireEvent.keyDown(send, { key: 'F10', shiftKey: true });
  expect(screen.getAllByRole('menu')).toEqual([menu]);
});

it('waits for a separate press before running a held menu item', async () => {
  mount();
  const file = await screen.findByRole('button', { name: 'Open notes.txt' });
  fireEvent.contextMenu(file);
  const row = file.closest('[data-file-path]');
  expect(row).not.toBeNull();
  row?.setAttribute('data-context-held', '');
  const menu = screen.getByRole('menu', { name: 'notes.txt' });
  const open = within(menu).getByRole('menuitem', { name: 'Open' });
  fireEvent.click(open, { detail: 1 });
  expect(menu).toBeVisible();
  expect(screen.queryByRole('dialog', { name: 'Preview: notes.txt' })).toBeNull();
  fireEvent.pointerDown(open);
  fireEvent.click(open, { detail: 1 });
  expect(await screen.findByRole('dialog', { name: 'Preview: notes.txt' })).toBeVisible();
});

it.each(['right-click', 'Shift+F10'])('keeps %s in the Send to dialog', async gesture => {
  mount(c => c.path === '/v1/share/targets' ? json({ type: 'file', targets: [] }) : undefined);
  await selectFile('notes.txt');
  await pickSelection(userEvent.setup(), 'Send to…');
  const dialog = await screen.findByRole('dialog', { name: /send notes.txt/i });
  if (gesture === 'right-click') fireEvent.contextMenu(dialog);
  else fireEvent.keyDown(dialog, { key: 'F10', shiftKey: true });
  expect(screen.queryByRole('menu')).toBeNull();
  expect(dialog).toBeVisible();
});

it.each(['button', 'menu'])('restores the same Trash entry via %s', async via => {
  const calls = mount(c => c.path === '/v1/files/ops' ? json({}) : undefined);
  fireEvent.click(await (await findFilesPlaces()).findByRole('button', { name: 'Trash' }));
  const restore = await screen.findByRole('button', { name: 'Restore old.txt' });
  if (via === 'menu') fireEvent.contextMenu(restore);
  fireEvent.click(via === 'menu' ? screen.getByRole('menuitem', { name: 'Restore' }) : restore);
  await waitFor(() => expect(calls.filter(c => c.method === 'POST').map(c => JSON.parse(c.body)))
    .toEqual([{ op: 'restore_trash', trash_id: 'tr_1' }]));
});

it('browses real folders from the routes, previews a text file and passes axe', async () => {
  const calls = mount();
  const u = userEvent.setup();
  expect(await screen.findByRole('region', { name: 'Browse files' })).toBeInTheDocument();
  await openFile('notes.txt');
  expect(await screen.findByText('hello notes')).toBeInTheDocument();
  await u.click(screen.getByRole('button', { name: 'Close preview' }));
  await openFile('Docs');
  expect(await screen.findByText('This folder is empty.')).toBeInTheDocument();
  expect(calls.find((c) => c.path === '/v1/files/list' && c.search.get('path') === '/Docs')?.search.get('root')).toBe('home:owner');
  // Browsing makes no writes. The modern shell also reads the bar and Home status alongside Files.
  expect(calls.filter(c => c.method !== 'GET'
    || (!c.path.startsWith('/v1/files/') && ![...ownerShellReads, '/v1/backups/status', '/v1/backups/runs'].includes(c.path)))
    .map(({ method, path }) => [method, path])).toEqual([]);
  expect(await seriousViolations(screen.getByRole('main'))).toEqual([]);
});

it('opens Files and the Stop menu in the real Spaces shell without sending a Stop request', async () => {
  const calls = mount();
  const u = userEvent.setup();
  expect(await screen.findByRole('button', { name: /^Space menu, current Space: / })).toBeVisible();
  expect(await screen.findByRole('region', { name: 'Browse files' })).toBeVisible();
  await u.click(await screen.findByRole('button', { name: 'STOP' }));
  expect(await screen.findByRole('link', { name: 'Open the Stop page' })).toHaveAttribute('href', '/stop');
  expect(calls.some(c => c.method !== 'GET')).toBe(false);
});

it('opens Files when the hub explicitly selects the classic desktop', async () => {
  mount(c => c.path === '/v1/me/spaces' ? spacesResponse(newSpacesDocument({ classic_desktop: true })) : undefined);
  expect(await screen.findByRole('region', { name: 'Browse files' })).toBeVisible();
  await waitFor(() => expect(screen.getByRole('navigation', { name: 'Main' })).not.toHaveClass('dsk-dock-spaces'));
  expect(screen.queryByRole('button', { name: /^Space menu, current Space: / })).toBeNull();
  expect(await screen.findByRole('button', { name: 'Open notes.txt' })).toBeVisible();
});

it.each(['button', 'menu'])('uploads via %s over tus: create, then PATCH from the returned offset', async via => {
  const calls = mount((c) => {
    if (c.path === '/v1/files/uploads' && c.method === 'POST') return new Response('{}', { status: 201, headers: { Location: '/v1/files/uploads/upl_1', 'Upload-Offset': '0' } });
    if (c.path === '/v1/files/uploads/upl_1' && c.method === 'PATCH') return new Response(null, { status: 204, headers: { 'Upload-Offset': '3' } });
  });
  const u = userEvent.setup();
  const input = await screen.findByLabelText('Choose files to upload');
  const picker = vi.spyOn(input, 'click');
  if (via === 'menu') fireEvent.contextMenu(screen.getByRole('region', { name: 'Folder contents' }));
  else await filesMenu(u);
  await u.click(screen.getByRole('menuitem', { name: 'Upload files' }));
  expect(picker).toHaveBeenCalledOnce();
  await u.upload(input, new File(['abc'], 'a b.txt', { type: 'text/plain' }));
  await waitFor(() => expect(calls.some((c) => c.method === 'PATCH')).toBe(true));
  const create = calls.find((c) => c.method === 'POST')!;
  expect(create.headers.get('Tus-Resumable')).toBe('1.0.0');
  expect(create.headers.get('Upload-Length')).toBe('3');
  expect(create.headers.get('Upload-Metadata')).toContain(`filename ${btoa('a b.txt')}`);
  expect(create.headers.get('Authorization')).toBe('Bearer owner-demo');
  const patch = calls.find((c) => c.method === 'PATCH')!;
  expect(patch.headers.get('Upload-Offset')).toBe('0');
  expect(patch.headers.get('Content-Type')).toBe('application/offset+octet-stream');
});

it.each(['button', 'menu'])('requests the same download from the gateway via %s', async via => {
  const calls = mount(c => c.path === '/v1/files/download' ? json({ reason: 'download_refused' }, 403) : undefined);
  await fileAction(userEvent.setup(), 'notes.txt', via, 'Download', 'Download notes.txt');
  await waitFor(() => expect(calls.filter(c => c.path === '/v1/files/download').map(c =>
    Object.fromEntries(c.search))).toEqual([{ root: 'home:owner', path: '/notes.txt' }]));
});

it.each(['button', 'menu'])('moves to the trash via %s only after a confirmation, with the exact path', async via => {
  const calls = mount((c) => c.path === '/v1/files/ops' ? json({}) : undefined);
  const u = userEvent.setup();
  await fileAction(u, 'notes.txt', via, 'Move to trash', 'Move notes.txt to trash');
  expect(calls.some((c) => c.path === '/v1/files/ops')).toBe(false);
  await u.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Move to trash' }));
  await waitFor(() => expect(calls.find((c) => c.path === '/v1/files/ops')).toBeDefined());
  expect(JSON.parse(calls.find((c) => c.path === '/v1/files/ops')!.body)).toEqual({ op: 'trash', root: 'home:owner', path: '/notes.txt' });
});

it('files a trash-empty request, never an approval, with one idempotency key', async () => {
  const calls = mount((c) => c.path === '/v1/files/trash/empty' ? json({ ...request, id: 'frq_2' }, 202) : undefined);
  const u = userEvent.setup();
  await u.click(await (await findFilesPlaces()).findByRole('button', { name: 'Trash' }));
  expect(await screen.findByText('old.txt')).toBeInTheDocument();
  await u.click(screen.getByRole('button', { name: 'Ask to empty this trash' }));
  await u.click(screen.getByRole('button', { name: 'File the request' }));
  expect(await screen.findByText(/Request frq_2 filed/)).toBeInTheDocument();
  const sent = calls.find((c) => c.path === '/v1/files/trash/empty')!;
  expect(JSON.parse(sent.body)).toEqual({ trash: 'home', approve: false });
  expect(sent.headers.get('Idempotency-Key')).toBeTruthy();
  expect(calls.some((c) => c.path.endsWith('/approve'))).toBe(false);
});

it('approves exactly the plan it showed and shows a refusal when the plan moved', async () => {
  const calls = mount((c) => c.path.endsWith('/approve') ? json({ error: 'stale_precondition', message: 'the request differs from the one you were shown', reason: 'plan_changed' }, 409) : undefined);
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Sharing' }));
  await u.click(await screen.findByRole('button', { name: 'Review request frq_1' }));
  expect(within(screen.getByRole('alertdialog')).getByText(/read-only access to shared/)).toBeInTheDocument();
  await u.click(screen.getByRole('button', { name: 'Approve this plan' }));
  await waitFor(() => expect(calls.find((c) => c.path === '/v1/files/requests/frq_1/approve')).toBeDefined());
  expect(JSON.parse(calls.find((c) => c.path.endsWith('/approve'))!.body)).toEqual({ plan_sha256: 'sha256:abc' });
  expect(await screen.findByText(/differs from the one you were shown/)).toBeInTheDocument();
});

it('confirms a file approval with the request-specific sign-in proof', async () => {
  const sign = vi.spyOn(webauthn, 'getPasskey').mockResolvedValue({ id: 'test-credential' });
  const calls = mount((c) => {
    if (c.path === '/v1/actions/frq_1/approve-options') {
      return json({ challenge: 'request-challenge', plan_sha256: request.plan_sha256,
        publicKey: { challenge: 'request-challenge' }, required_level: 'L1' });
    }
    if (c.path === '/v1/files/requests/frq_1/approve') {
      return JSON.parse(c.body).webauthn ? json({ ...request, state: 'succeeded' }) :
        json({ error: 'unauthenticated', reason: 'step_up_required', message: 'Confirm this approval' }, 401);
    }
  });
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Sharing' }));
  await u.click(await screen.findByRole('button', { name: 'Review request frq_1' }));
  await u.click(screen.getByRole('button', { name: 'Approve this plan' }));
  await waitFor(() => expect(calls.filter((c) => c.path.endsWith('/approve'))).toHaveLength(2));
  expect(sign).toHaveBeenCalledWith({ challenge: 'request-challenge' });
  const final = calls.filter((c) => c.path.endsWith('/approve'))[1]!;
  expect(JSON.parse(final.body)).toEqual({ plan_sha256: request.plan_sha256, webauthn: { id: 'test-credential' } });
});

it('files a grant request with approve=false', async () => {
  const calls = mount((c) => c.path === '/v1/files/grants' && c.method === 'POST' ? json(request, 202) : undefined);
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Sharing' }));
  await u.click(await screen.findByRole('button', { name: 'Request folder access' }));
  await u.type(screen.getByLabelText('App id'), 'photos');
  await u.click(screen.getByRole('button', { name: 'File the request' }));
  await waitFor(() => expect(calls.some((c) => c.method === 'POST' && c.path === '/v1/files/grants')).toBe(true));
  expect(JSON.parse(calls.find((c) => c.method === 'POST')!.body)).toEqual({ subject: { kind: 'app', id: 'photos' }, root: 'home:owner', path: '/', access: 'r', approve: false });
});

it('waits for /v1/me before showing the owner Files controls', async () => {
  let resolveMe!: () => void;
  const meReady = new Promise<void>((resolve) => { resolveMe = resolve; });
  const calls = mount(undefined, 'owner-demo', meReady);
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Sharing' }));
  expect(await screen.findByText(/app photos gets read-only access/)).toBeInTheDocument();
  const frame = within(screen.getByRole('region', { name: 'Browse files' }));
  for (const name of ['Trash', 'Storage limits', 'Request folder access', 'Review request frq_1']) {
    expect(frame.queryByRole('button', { name })).not.toBeInTheDocument();
  }
  expect(calls.some((c) => c.path === '/v1/files/trash')).toBe(false);

  resolveMe();
  expect(await screen.findByRole('button', { name: 'Request folder access' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Review request frq_1' })).toBeInTheDocument();
  expect((await filesMenu(u)).getByRole('menuitem', { name: 'Storage limits' })).toBeInTheDocument();
  await u.keyboard('{Escape}');
  await u.click(filesPlaces().getByRole('button', { name: 'Trash' }));
  expect(screen.getByRole('button', { name: 'Shared trash' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Ask to empty this trash' })).toBeInTheDocument();
});

it('lets an owner review and approve a request they filed themselves', async () => {
  const own = { ...request, requested_by: { id: 'owner', kind: 'person' } };
  const calls = mount((c) => c.path === '/v1/files/requests' ? json([own]) : c.path.endsWith('/approve') ? json({ ...own, state: 'approved' }) : undefined);
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Sharing' }));
  expect(await screen.findByRole('button', { name: 'Cancel request frq_1' })).toBeInTheDocument();
  await u.click(screen.getByRole('button', { name: 'Review request frq_1' }));
  await u.click(screen.getByRole('button', { name: 'Approve this plan' }));
  await waitFor(() => expect(calls.find((c) => c.path === '/v1/files/requests/frq_1/approve')).toBeDefined());
  expect(JSON.parse(calls.find((c) => c.path.endsWith('/approve'))!.body)).toEqual({ plan_sha256: 'sha256:abc' });
});

it.each(['button', 'menu'])('sends a file via %s to an app that accepts files: a pointer, keyed once, never the content', async via => {
  const calls = mount((c) => {
    if (c.path === '/v1/share/targets') return json({ type: 'file', targets: [{ app_id: 'photos', name: 'Photos', verbs: ['open', 'add'] }] });
    if (c.path === '/v1/share/types') return json({ types: [{ name: 'file', title: 'A file', data_class: 'files', ref: 'file' }, { name: 'note', title: 'A note', data_class: 'notes', ref: 'note' }] });
    if (c.path === '/v1/share' && c.method === 'POST') return json({ id: 'evt1', to: 'photos', verb: 'add', object: { type: 'file', ref: 'home:owner:/notes.txt' }, link: 'onemind://photos/file/x', sent_at: '2026-11-26T12:00:00Z' }, 201);
    return undefined;
  });
  const u = userEvent.setup();
  await fileAction(u, 'notes.txt', via, 'Send to…', 'Send notes.txt to an app');
  expect(calls.find((c) => c.path === '/v1/share/targets')!.search.get('type')).toBe('file');
  const dialog = within(await screen.findByRole('dialog'));
  // What apps can hand to each other, from GET /v1/share/types, in words (no internal type ids).
  await u.click(await dialog.findByText('What apps can hand to each other'));
  expect(await dialog.findByText('A note')).toBeInTheDocument();
  expect(dialog.getByText(/the receiving app needs access to your notes/)).toBeInTheDocument();
  await u.click(dialog.getByRole('button', { name: 'Add to Photos' }));
  // No app on a box picks up a share by itself yet (nothing consumes share.sent), so the screen must not claim it did.
  expect(await dialog.findByText(/Photos does not pick up shared files by itself yet, so nothing was added to it/)).toBeInTheDocument();
  expect(dialog.queryByText(/was added to Photos/)).not.toBeInTheDocument();
  const post = calls.find((c) => c.path === '/v1/share' && c.method === 'POST')!;
  expect(JSON.parse(post.body)).toEqual({ to: 'photos', verb: 'add', object: { type: 'file', ref: 'home:owner:/notes.txt' } });
  expect(post.headers.get('Idempotency-Key')).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Send Docs to an app' })).not.toBeInTheDocument(); // folders are not sent
});

it('says plainly when no app accepts files', async () => {
  mount((c) => (c.path === '/v1/share/targets' ? json({ type: 'file', targets: [] }) : undefined));
  await selectFile('notes.txt');
  await pickSelection(userEvent.setup(), 'Send to…');
  expect(await screen.findByText(/No app on this box accepts files yet/)).toBeInTheDocument();
});

it('shows a retry as the same share: the second press reuses the key', async () => {
  let n = 0;
  const calls = mount((c) => {
    if (c.path === '/v1/share/targets') return json({ type: 'file', targets: [{ app_id: 'photos', name: 'Photos', verbs: ['open'] }] });
    if (c.path === '/v1/share' && c.method === 'POST') return ++n === 1 ? json({ error: 'unavailable', message: 'try later' }, 400) : json({ id: 'evt1', to: 'photos', verb: 'open', object: { type: 'file', ref: 'home:owner:/notes.txt' }, link: 'onemind://photos/file/x', sent_at: '2026-11-26T12:00:00Z' }, 201);
    return undefined;
  });
  const u = userEvent.setup();
  await selectFile('notes.txt');
  await pickSelection(u, 'Send to…');
  const dialog = within(await screen.findByRole('dialog'));
  await u.click(dialog.getByRole('button', { name: 'Open in Photos' }));
  expect(await dialog.findByText(/retries this one share/)).toBeInTheDocument();
  await u.click(dialog.getByRole('button', { name: 'Open in Photos' }));
  expect(await dialog.findByText(/Photos does not pick up shared files by itself yet, so it has not opened it/)).toBeInTheDocument();
  const keys = calls.filter((c) => c.path === '/v1/share' && c.method === 'POST').map((c) => c.headers.get('Idempotency-Key'));
  expect(keys).toHaveLength(2);
  expect(keys[0]).toBe(keys[1]);
});

it.each(['child-demo', 'guest-demo'])('does not offer Send to as %s: only an owner or an adult sends', async (token) => {
  const calls = mount(() => undefined, token);
  await selectFile('notes.txt');
  expect(await screen.findByRole('button', { name: 'Download notes.txt' })).toBeInTheDocument();
  expect((await selectionMenu(userEvent.setup())).queryByRole('menuitem', { name: 'Send to…' })).not.toBeInTheDocument();
  expect(calls.some((c) => c.path.startsWith('/v1/share'))).toBe(false);
});

it('offers Send to as an adult', async () => {
  mount(() => undefined, 'adult-demo');
  await selectFile('notes.txt');
  expect((await selectionMenu(userEvent.setup())).getByRole('menuitem', { name: 'Send to…' })).toBeInTheDocument();
});

it('uses the reviewed Files plan for passkey approval', async () => {
  const pending = { ...createdShare, one_time: undefined };
  const publicKey = { challenge: 'file-challenge' };
  const assertion = { id: 'credential' };
  const sign = vi.spyOn(webauthn, 'getPasskey').mockResolvedValue(assertion);
  const calls = mount((c) => {
    if (c.path === '/v1/files/requests') return json([pending]);
    if (c.path === '/v1/actions/frq_share/approve-options') return json({ plan_sha256: pending.plan_sha256, publicKey });
    if (c.path.endsWith('/approve')) {
      return JSON.parse(c.body).webauthn
        ? json({ ...pending, state: 'succeeded' })
        : json({ error: 'unauthenticated', reason: 'step_up_required', message: 'Use a passkey' }, 401);
    }
  });
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Sharing' }));
  await u.click(await screen.findByRole('button', { name: 'Review request frq_share' }));
  await u.click(screen.getByRole('button', { name: 'Approve this plan' }));
  const approvals = () => calls.filter((c) => c.path === '/v1/files/requests/frq_share/approve');
  await waitFor(() => expect(approvals()).toHaveLength(2));
  expect(sign).toHaveBeenCalledOnce();
  expect(sign).toHaveBeenCalledWith(publicKey);
  expect(approvals().map((c) => JSON.parse(c.body))).toEqual([
    { plan_sha256: pending.plan_sha256 }, { plan_sha256: pending.plan_sha256, webauthn: assertion },
  ]);
});

it('lets an owner see storage per person and save one limit, in bytes, with no limit as null', async () => {
  let rows = [
    { person_id: 'owner', root: 'home:owner', limit_bytes: null, used_bytes: 2000 },
    { person_id: 'kid', root: 'home:kid', limit_bytes: 5_000_000_000, used_bytes: 1_500_000 },
    { person_id: null, root: 'shared', limit_bytes: null, used_bytes: 0 },
  ];
  const calls = mount((c) => {
    if (c.path === '/v1/files/quotas' && c.method === 'GET') return json(rows);
    if (c.path === '/v1/files/quotas/kid' && c.method === 'PUT') {
      const limit = JSON.parse(c.body).limit_bytes as number | null;
      rows = rows.map((r) => (r.person_id === 'kid' ? { ...r, limit_bytes: limit } : r));
      return json(rows[1]);
    }
    return undefined;
  });
  const u = userEvent.setup();
  await u.click((await filesMenu(u)).getByRole('menuitem', { name: 'Storage limits' }));
  const list = within(await screen.findByRole('list', { name: 'Storage per person' }));
  expect(list.getByText(/uses 1.5 MB of 5.0 GB/)).toBeInTheDocument();
  expect(list.getByText(/Shared space/)).toBeInTheDocument();
  expect(list.queryByLabelText(/Limit for Shared space/)).not.toBeInTheDocument();
  const kid = list.getByLabelText('Limit for kid in GB (empty for none)');
  await u.clear(kid);
  await u.type(kid, '2');
  await u.click(within(screen.getByRole('form', { name: 'Limit for kid' })).getByRole('button', { name: 'Save limit' }));
  await waitFor(() => expect(calls.filter((c) => c.method === 'PUT').map((c) => [c.path, JSON.parse(c.body)])).toEqual([['/v1/files/quotas/kid', { limit_bytes: 2_000_000_000 }]]));
  await u.clear(screen.getByLabelText('Limit for kid in GB (empty for none)'));
  await u.click(within(screen.getByRole('form', { name: 'Limit for kid' })).getByRole('button', { name: 'Save limit' }));
  await waitFor(() => expect(calls.filter((c) => c.method === 'PUT').map((c) => JSON.parse(c.body).limit_bytes)).toEqual([2_000_000_000, null]));
});

it('refuses a negative or non-numeric limit before sending it', async () => {
  const calls = mount((c) => (c.path === '/v1/files/quotas' ? json([{ person_id: 'kid', root: 'home:kid', limit_bytes: null, used_bytes: 1 }]) : undefined));
  const u = userEvent.setup();
  await u.click((await filesMenu(u)).getByRole('menuitem', { name: 'Storage limits' }));
  await u.type(await screen.findByLabelText('Limit for kid in GB (empty for none)'), '-3');
  expect(screen.getByRole('button', { name: 'Save limit' })).toBeDisabled();
  expect(calls.some((c) => c.method === 'PUT')).toBe(false);
});

it('reads and writes limits in decimal GB, the unit the row and the CLI use', async () => {
  const calls = mount((c) => {
    if (c.path === '/v1/files/quotas' && c.method === 'GET') return json([{ person_id: 'kid', root: 'home:kid', limit_bytes: 5_000_000_000, used_bytes: 1 }]);
    if (c.method === 'PUT') return json({ person_id: 'kid', root: 'home:kid', limit_bytes: JSON.parse(c.body).limit_bytes, used_bytes: 1 });
    return undefined;
  });
  const u = userEvent.setup();
  await u.click((await filesMenu(u)).getByRole('menuitem', { name: 'Storage limits' }));
  const field = await screen.findByLabelText('Limit for kid in GB (empty for none)');
  expect(field).toHaveValue('5');
  expect(screen.getByText(/of 5.0 GB/)).toBeInTheDocument();
  await u.clear(field);
  await u.type(field, '5');
  await u.click(screen.getByRole('button', { name: 'Save limit' }));
  await waitFor(() => expect(calls.filter((c) => c.method === 'PUT').map((c) => JSON.parse(c.body).limit_bytes)).toEqual([5_000_000_000]));
});

it('refuses a limit of 0, which would block every write, and says why', async () => {
  const calls = mount((c) => (c.path === '/v1/files/quotas' ? json([{ person_id: 'kid', root: 'home:kid', limit_bytes: null, used_bytes: 1 }]) : undefined));
  const u = userEvent.setup();
  await u.click((await filesMenu(u)).getByRole('menuitem', { name: 'Storage limits' }));
  await u.type(await screen.findByLabelText('Limit for kid in GB (empty for none)'), '0');
  expect(screen.getByRole('button', { name: 'Save limit' })).toBeDisabled();
  expect(screen.getByRole('alert')).toHaveTextContent(/above 0/);
  await u.click(screen.getByRole('button', { name: 'Save limit' }));
  expect(calls.some((c) => c.method === 'PUT')).toBe(false);
});

it('explains an empty list instead of showing nothing', async () => {
  mount((c) => (c.path === '/v1/files/quotas' ? json([]) : undefined));
  const u = userEvent.setup();
  await u.click((await filesMenu(u)).getByRole('menuitem', { name: 'Storage limits' }));
  expect(await screen.findByText(/No person has a home space yet/)).toBeInTheDocument();
});

it.each(['button', 'menu'])('requests a rename via %s with the new name only, then reloads the folder', async via => {
  const calls = mount((c) => c.path === '/v1/files/ops' ? json({ ...request, id: 'frq_rename', type: 'files.rename' }, 202) : undefined);
  const u = userEvent.setup();
  await fileAction(u, 'notes.txt', via, 'Rename', 'Rename notes.txt');
  const dlg = screen.getByRole('dialog');
  const field = within(dlg).getByLabelText('New name');
  expect(field).toHaveValue('notes.txt');
  expect(within(dlg).getByRole('button', { name: 'Request rename' })).toBeDisabled();
  await u.clear(field); await u.type(field, 'a/b');
  expect(within(dlg).getByRole('button', { name: 'Request rename' })).toBeDisabled();
  await u.clear(field); await u.type(field, 'plan.txt');
  const lists = () => calls.filter((c) => c.method === 'GET' && c.path === '/v1/files/list').length;
  const listsBefore = lists();
  await u.click(within(dlg).getByRole('button', { name: 'Request rename' }));
  await waitFor(() => expect(calls.some((c) => c.path === '/v1/files/ops')).toBe(true));
  const op = calls.find((c) => c.path === '/v1/files/ops')!;
  expect(op.method).toBe('POST');
  expect(JSON.parse(op.body)).toEqual({ op: 'rename', root: 'home:owner', path: '/notes.txt', name: 'plan.txt' });
  expect(await screen.findByText(/Asked. An owner decides. Find request frq_rename in Sharing/)).toBeInTheDocument();
  expect(calls.some((c) => c.path.endsWith('/approve'))).toBe(false);
  await waitFor(() => expect(lists()).toBeGreaterThan(listsBefore));
});

it.each(['button', 'menu'])('requests a share link via %s and shows the secret once, with recipient instructions', async via => {
  const calls = mount((c) => c.path === '/v1/files/shares' && c.method === 'POST'
    ? json(createdShare, 202) : undefined);
  const u = userEvent.setup();
  await fileAction(u, 'notes.txt', via, 'Share link', 'Share link for notes.txt');
  expect(screen.queryByRole('button', { name: 'Share link for Docs' })).toBeNull();
  const dlg = screen.getByRole('dialog');
  await u.selectOptions(within(dlg).getByLabelText('Expires after'), '1 day');
  await u.click(within(dlg).getByRole('button', { name: 'Request link' }));
  const url = await within(screen.getByRole('dialog')).findByDisplayValue('https://hub.test/v1/share/oms_x');
  expect(url).toHaveAttribute('readonly');
  expect(screen.getByText(/Request frq_share is waiting for owner approval/)).toBeInTheDocument();
  expect(screen.getByText(/Recipients use an API client.*OneMind-Share-Password/)).toBeInTheDocument();
  expect(calls.some((c) => c.path.endsWith('/approve'))).toBe(false);
  await u.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Copy link' }));
  expect(await navigator.clipboard.readText()).toBe('https://hub.test/v1/share/oms_x');
  const post = calls.find((c) => c.path === '/v1/files/shares' && c.method === 'POST')!;
  const body = JSON.parse(post.body);
  expect(body.items).toEqual([{ root: 'home:owner', path: '/notes.txt' }]);
  expect(body.name).toBe('notes.txt');
  expect(body.password).toBeUndefined();
  const ms = Date.parse(body.expires_at) - Date.now();
  expect(ms).toBeGreaterThan(23 * 3_600_000); expect(ms).toBeLessThan(25 * 3_600_000);
  // the gateway does not replay share creates by key, so none is sent (a retry could make a second link)
  expect(post.headers.get('Idempotency-Key')).toBeNull();
});

it('shares a file whose name exceeds the gateway label limit', async () => {
  const name = 'a'.repeat(121);
  const path = `/${name}`;
  const calls = mount((c) => {
    if (c.path === '/v1/files/list') return json([{ ...entries[1], name, path }]);
    if (c.path === '/v1/files/shares' && c.method === 'POST') {
      const label = (JSON.parse(c.body) as { name?: string }).name;
      if (label !== undefined && [...label].length > 120) return json({ error: 'conflict', message: 'Label too long' }, 422);
      return json(createdShare, 202);
    }
  });
  const u = userEvent.setup();
  await selectFile(name);
  await u.click(await screen.findByRole('button', { name: `Share link for ${name}` }));
  await u.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Request link' }));
  const post = calls.find((c) => c.path === '/v1/files/shares' && c.method === 'POST')!;
  const body = JSON.parse(post.body);
  expect(body.items).toEqual([{ root: 'home:owner', path }]);
  expect(body.name).toBeUndefined();
  expect(await screen.findByDisplayValue('https://hub.test/v1/share/oms_x')).toBeInTheDocument();
});

it.each(['Escape', 'Close', 'backdrop'])('keeps the pending share open on %s until the URL is shown', async (dismiss) => {
  let release!: (r: Response) => void;
  const slow = new Promise<Response>((res) => { release = res; });
  mount((c) => c.path === '/v1/files/shares' && c.method === 'POST' ? slow : undefined);
  const u = userEvent.setup();
  await selectFile('notes.txt');
  await u.click(await screen.findByRole('button', { name: 'Share link for notes.txt' }));
  const dlg = screen.getByRole('dialog');
  await u.click(within(dlg).getByRole('button', { name: 'Request link' }));
  if (dismiss === 'Escape') await u.keyboard('{Escape}');
  else if (dismiss === 'Close') await u.click(within(dlg).getByRole('button', { name: 'Close' }));
  else await u.click(dlg.parentElement!);
  expect(dlg).toBeInTheDocument();
  release(json(createdShare, 202));
  expect(await within(dlg).findByDisplayValue('https://hub.test/v1/share/oms_x')).toBeInTheDocument();
  await u.click(within(dlg).getByRole('button', { name: 'Done' }));
  expect(dlg).not.toBeInTheDocument();
});

it('sends one POST when Request link is clicked twice while the first is in flight', async () => {
  let release!: (r: Response) => void;
  const slow = new Promise<Response>((res) => { release = res; });
  const calls = mount((c) => c.path === '/v1/files/shares' && c.method === 'POST' ? slow : undefined);
  const u = userEvent.setup();
  await selectFile('notes.txt');
  await u.click(await screen.findByRole('button', { name: 'Share link for notes.txt' }));
  const btn = within(screen.getByRole('dialog')).getByRole('button', { name: 'Request link' });
  await u.click(btn);
  await u.click(btn);
  expect(calls.filter((c) => c.path === '/v1/files/shares' && c.method === 'POST')).toHaveLength(1);
  expect(btn).toBeDisabled();
  release(json({ ...createdShare, one_time: { url: 'https://hub.test/v1/share/oms_y' } }, 202));
  await within(screen.getByRole('dialog')).findByDisplayValue('https://hub.test/v1/share/oms_y');
  expect(calls.filter((c) => c.path === '/v1/files/shares' && c.method === 'POST')).toHaveLength(1);
});

it('counts password characters, not UTF-16 units: 4 emoji are too short', async () => {
  mount();
  const u = userEvent.setup();
  await selectFile('notes.txt');
  await u.click(await screen.findByRole('button', { name: 'Share link for notes.txt' }));
  const dlg = within(screen.getByRole('dialog'));
  await u.type(dlg.getByLabelText(/Password/), '😀😀😀😀');
  expect(dlg.getByRole('button', { name: 'Request link' })).toBeDisabled();
});

it('does not retry a share link create that failed with a server error', async () => {
  const calls = mount((c) => c.path === '/v1/files/shares' && c.method === 'POST' ? json({ error: 'unavailable', message: 'busy' }, 502) : undefined);
  const u = userEvent.setup();
  await selectFile('notes.txt');
  await u.click(await screen.findByRole('button', { name: 'Share link for notes.txt' }));
  await u.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Request link' }));
  await screen.findByRole('alert');
  expect(calls.filter((c) => c.path === '/v1/files/shares' && c.method === 'POST')).toHaveLength(1);
});

it('offers share links only to an owner or an adult', async () => {
  mount(undefined, 'teen-demo');
  await screen.findByRole('button', { name: 'Open notes.txt' });
  await selectFile('notes.txt');
  expect(screen.queryByRole('button', { name: /Share link for/ })).toBeNull();
  const u = userEvent.setup();
  await u.click(screen.getByRole('button', { name: 'Sharing' }));
  await screen.findByRole('heading', { name: 'Requests' });
  expect(screen.queryByRole('heading', { name: 'Share links' })).toBeNull();
});

it('lists share links without secrets and requests to end one after a confirmation', async () => {
  const link = { id: 'shl_1', name: 'trip photos', created_by: 'owner', state: 'active', items: [{ kind: 'file' }], password: true, created_at: '2026-11-27T10:00:00Z', expires_at: '2026-12-04T10:00:00Z', opened_count: 3 };
  const calls = mount((c) => c.path === '/v1/files/shares' ? json([link]) : c.path === '/v1/files/shares/shl_1' && c.method === 'DELETE' ? json({ ...request, id: 'frq_end', type: 'files.shares.revoke' }, 202) : undefined);
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Sharing' }));
  expect(await screen.findByText('trip photos')).toBeInTheDocument();
  await u.click(screen.getByRole('button', { name: 'End share link trip photos' }));
  expect(calls.some((c) => c.method === 'DELETE')).toBe(false);
  await u.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Request to end link' }));
  await waitFor(() => expect(calls.some((c) => c.method === 'DELETE' && c.path === '/v1/files/shares/shl_1')).toBe(true));
  const gets = () => calls.filter((c) => c.method === 'GET' && c.path === '/v1/files/shares').length;
  await waitFor(() => expect(gets()).toBeGreaterThan(1));
  expect(await screen.findByText(/Request frq_end filed/)).toBeInTheDocument();
  expect(screen.getByText('active')).toBeInTheDocument();
  expect(calls.some((c) => c.path.endsWith('/approve'))).toBe(false);
});

it('offers a share link for regular files but not symlinks', async () => {
  mount((c) => c.path === '/v1/files/list'
    ? json([...entries, { ...entries[1], name: 'shortcut', path: '/shortcut', type: 'symlink' }]) : undefined);
  expect(await screen.findByRole('button', { name: 'Select shortcut' })).toBeInTheDocument();
  await selectFile('notes.txt');
  expect(screen.getByRole('button', { name: 'Share link for notes.txt' })).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Select shortcut' }), { detail: 1 });
  expect(screen.queryByRole('button', { name: 'Share link for shortcut' })).toBeNull();
});

// #1232: every household role opens Files and sees only what the hub lists for it; only the owner has the owner tabs.
it.each([['adult-demo', 'alex'], ['teen-demo', 'tess'], ['child-demo', 'kai']])('lets %s browse and upload in their own Files, without the owner tabs or a Review button', async (who, id) => {
  const home = { ...roots[0]!, root: `home:${id}` };
  const calls = mount((c) => c.path === '/v1/files/roots' ? json([home]) : undefined, who);
  const u = userEvent.setup();
  expect(await screen.findByRole('button', { name: 'Open notes.txt' })).toBeInTheDocument();
  expect(screen.queryByText(/not allowed/i)).not.toBeInTheDocument();
  expect((await filesMenu(u)).getByRole('menuitem', { name: 'Upload files' })).toBeInTheDocument();
  await u.keyboard('{Escape}');
  expect(calls.find((c) => c.path === '/v1/files/list')?.search.get('root')).toBe(`home:${id}`);
  expect(filesPlaces().getByRole('button', { name: 'Trash' })).toBeInTheDocument();
  expect((await filesMenu(u)).queryByRole('menuitem', { name: 'Storage limits' })).toBeNull();
  await u.keyboard('{Escape}');
  await u.click(screen.getByRole('button', { name: 'Sharing' }));
  expect(await screen.findByText(/app photos gets read-only access/)).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Review request frq_1' })).not.toBeInTheDocument();
  // Atlas Files (#1350) shows backup facts to the roles the gateway lets read them: an adult's two GETs, nobody else's.
  const backupReads = who === 'adult-demo' ? [...shellReads, '/v1/backups/status', '/v1/backups/runs'] : shellReads;
  expect(calls.filter(c => !c.path.startsWith('/v1/files/') && (c.method !== 'GET' || !backupReads.includes(c.path)))
    .map(({ method, path }) => [method, path])).toEqual([]);
  expect(calls.some((c) => c.path === '/v1/files/quotas')).toBe(false);
});

it('shows a guest only the shared folder, read-only, with no trash of their own', async () => {
  mount((c) => c.path === '/v1/files/roots' ? json([{ root: 'shared', kind: 'shared', name: 'Shared', path: '/', access: 'read', writable: false, used_bytes: 0, quota_bytes: null, free_bytes: null }]) : undefined, 'guest-demo');
  expect(await screen.findByRole('button', { name: 'Open notes.txt' })).toBeInTheDocument();
  expect(screen.getByText('Read-only here.')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Upload files' })).not.toBeInTheDocument();
  expect(filesPlaces().queryByRole('button', { name: 'Trash' })).not.toBeInTheDocument();
  expect((await filesMenu(userEvent.setup())).queryByRole('menuitem', { name: 'Storage limits' })).toBeNull();
});


it.each(['adult-demo', 'teen-demo', 'child-demo', 'guest-demo'])('shows only the Files controls allowed for %s', async (who) => {
  mount(undefined, who);
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Sharing' }));
  expect(await screen.findByText(/app photos gets read-only access/)).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Request folder access' })).not.toBeInTheDocument();
  if (who === 'guest-demo') {
    expect(filesPlaces().queryByRole('button', { name: 'Trash' })).not.toBeInTheDocument();
    return;
  }
  await u.click(filesPlaces().getByRole('button', { name: 'Trash' }));
  expect(screen.getByRole('button', { name: 'My trash' })).toBeInTheDocument();
  expect(await screen.findByRole('button', { name: 'Restore old.txt' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Ask to empty this trash' })).not.toBeInTheDocument();
  const shared = screen.queryByRole('button', { name: 'Shared trash' });
  if (who === 'adult-demo') {
    expect(shared).toBeInTheDocument();
  } else {
    expect(shared).not.toBeInTheDocument();
  }
});

it('offers Documents only for the configured engine and launches through a POST into the editor frame', async () => {
  const origin = 'https://office.example.test';
  const wopiSrc = '/v1/files/wopi/files/wf_abc';
  const src = new URL(origin + '/browser/testbuild/cool.html');
  src.searchParams.set('WOPISrc', 'https://hub.example.test' + wopiSrc);
  const fixtureToken = 'temporary-fixture';
  const submitted: { action: string; method: string; target: string; fields: Record<string, FormDataEntryValue> }[] = [];
  vi.spyOn(HTMLFormElement.prototype, 'submit').mockImplementation(function (this: HTMLFormElement) {
    submitted.push({ action: this.action, method: this.method, target: this.target, fields: Object.fromEntries(new FormData(this)) });
  });
  const doc = { name: 'Budget.DOCX', path: '/Budget.DOCX', type: 'file', size: 100, mtime: '2026-11-20T10:00:00Z' };
  const calls = mount((c) => {
    if (c.path === '/v1/files/wopi/editor') return json({ origin, extensions: ['docx'] });
    if (c.path === '/v1/files/list') return json([...entries, doc]);
    if (c.path === '/v1/files/wopi/tokens') {
      return json({ access_token: fixtureToken, access_token_ttl: 1790000000000, wopi_src: wopiSrc, launch_url: src.href }, 201);
    }
  });
  const u = userEvent.setup();
  await u.click((await filesMenu(u)).getByRole('menuitem', { name: 'Documents' }));
  await openFile('Budget.DOCX');
  const frame = await screen.findByTitle('Office editor: Budget.DOCX') as HTMLIFrameElement;
  expect(frame).toBeVisible();
  expect(screen.queryByText('notes.txt')).not.toBeInTheDocument();
  expect(submitted).toEqual([{
    action: src.href, method: 'post', target: frame.name,
    fields: { access_token: fixtureToken, access_token_ttl: '1790000000000' },
  }]);
  expect(calls.find(({ path }) => path === '/v1/files/wopi/tokens')).toMatchObject({
    method: 'POST', body: JSON.stringify({ root: 'home:owner', path: '/Budget.DOCX', editor: true }),
  });
  expect(document.body.innerHTML).not.toContain(fixtureToken);
  expect(new URL(submitted[0]!.action).searchParams.has('access_token')).toBe(false);
  await u.click(screen.getByRole('button', { name: 'Close editor' }));
  expect(await screen.findByTitle('Office editor')).not.toBeVisible();
});

it('hides Documents when the office engine is off', async () => {
  const calls = mount((c) => c.path === '/v1/files/wopi/editor' ? json({ origin: null, extensions: [] }) : undefined);
  await screen.findByRole('button', { name: 'Open notes.txt' });
  await waitFor(() => expect(calls.some(({ path }) => path === '/v1/files/wopi/editor')).toBe(true));
  expect((await filesMenu(userEvent.setup())).queryByRole('menuitem', { name: 'Documents' })).not.toBeInTheDocument();
});

it('refuses to submit a WOPI token to an unconfigured launch origin', () => {
  const submit = vi.spyOn(HTMLFormElement.prototype, 'submit');
  const frame = document.createElement('iframe');
  frame.name = 'test-office';
  document.body.append(frame);
  const wopiSrc = '/v1/files/wopi/files/wf_abc';
  const url = new URL('https://other.example.test/browser/testbuild/cool.html');
  url.searchParams.set('WOPISrc', 'https://hub.example.test' + wopiSrc);
  try {
    expect(() => postDocument('https://office.example.test', frame, {
      access_token: 'temporary-fixture', access_token_ttl: 1790000000000, expires_at: '', file_id: 'wf_abc',
      wopi_src: wopiSrc, can_write: false, launch_url: url.href,
    })).toThrow('invalid office launch address');
    expect(submit).not.toHaveBeenCalled();
  } finally { frame.remove(); }
});

const earlier = { version: '7-20261119T100000Z', cadence: 'timeline', taken_at: '2026-11-19T10:00:00Z', size: 9, mtime: '2026-11-19T09:00:00Z' };
const history = (versions: unknown[], over: Record<string, unknown> = {}) => ({ root: 'home:owner', path: '/notes.txt', enabled: true, exists: true, versions, ...over });

it.each(['button', 'menu'])('lists the earlier copies of a file via %s and restores one beside the original', async via => {
  const calls = mount((c) => {
    if (c.path === '/v1/files/versions') return json(history([earlier]));
    if (c.path === '/v1/files/ops' && c.method === 'POST') return json({ name: 'notes (restored).txt', path: '/notes (restored).txt', type: 'file', size: 9, mtime: '2026-11-19T09:00:00Z', root: 'home:owner', restored_from: earlier.version });
  });
  const u = userEvent.setup();
  await fileAction(u, 'notes.txt', via, 'History', 'History of notes.txt');
  const dlg = within(await screen.findByRole('dialog', { name: 'History of notes.txt' }));
  expect(calls.find((c) => c.path === '/v1/files/versions')!.search.get('path')).toBe('/notes.txt');
  await u.click(await dlg.findByRole('button', { name: /^Restore the copy from/ }));
  expect(await dlg.findByText('Brought back as notes (restored).txt.')).toBeInTheDocument();
  const post = calls.find((c) => c.path === '/v1/files/ops' && c.method === 'POST')!;
  expect(JSON.parse(post.body)).toEqual({ op: 'restore_version', root: 'home:owner', path: '/notes.txt', version: earlier.version });
});

it('says plainly when a file has no earlier copies or the box keeps none', async () => {
  let reply: unknown = history([]);
  mount((c) => c.path === '/v1/files/versions' ? json(reply) : undefined);
  const u = userEvent.setup();
  await selectFile('notes.txt');
  await pickSelection(u, 'History');
  expect(await screen.findByText('No earlier copies of this file yet.')).toBeInTheDocument();
  await u.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Done' }));
  reply = history([], { enabled: false });
  await pickSelection(u, 'History');
  expect(await screen.findByText('This box does not keep earlier copies of files yet.')).toBeInTheDocument();
});

it('shows the hub error when the history cannot be read', async () => {
  mount((c) => c.path === '/v1/files/versions' ? json({ error: 'unavailable', message: 'history is busy' }, 503) : undefined);
  const u = userEvent.setup();
  await selectFile('notes.txt');
  await pickSelection(u, 'History');
  expect(await screen.findByRole('alert')).toHaveTextContent(/history is busy/);
});

it('opens a folder from its verified Files address', async () => {
  const calls = mount(c => c.path === '/v1/files/stat' ? json({ ...entries[0], root: roots[0]!.root }) : undefined,
    'owner-demo', undefined, '/files?root=home%3Aowner&path=%2FDocs');
  expect(await screen.findByText('This folder is empty.')).toBeVisible();
  expect(within(screen.getByRole('navigation', { name: 'Folder path' })).getByRole('button', { name: 'Docs' })).toBeVisible();
  expect(calls.filter(c => c.path === '/v1/files/list').every(c => c.search.get('path') === '/Docs')).toBe(true);
});

it('does not look up a linked path outside the roots or prefixes the hub granted', async () => {
  const calls = mount(c => c.path === '/v1/files/roots' ? json([{ ...roots[0], root: 'shared', path: '/Team' }]) : undefined,
    'owner-demo', undefined, '/files?root=shared&path=%2FTeam-private%2Fnotes.txt');
  expect(await screen.findByText('That file location is unavailable to this account.')).toBeVisible();
  expect(calls.some(c => ['/v1/files/stat', '/v1/files/list', '/v1/files/preview'].includes(c.path))).toBe(false);
});

it('lists held downloads, asks release through Approvals and discards after confirming', async () => {
  const held = [
    { id: 'dl_aaaaaaaaaaaaaaaaaaaaaaaa', name: 'setup.exe', display_name: 'setup.exe', message: 'setup.exe is a program from the web. OneMind does not run it. It is held.', size: 2048, sha256: 'x', verdict: 'executable', reason: 'Programs are held until an owner looks at them', received_at: '2026-11-20T10:00:00Z', state: 'held', person_id: 'kid' },
    { id: 'dl_bbbbbbbbbbbbbbbbbbbbbbbb', name: 'photo.png', display_name: 'photo.png', message: 'Files is full. photo.png waits until there is room.', size: 10, sha256: 'y', verdict: 'clean', reason: 'No room in Files', received_at: '2026-11-20T11:00:00Z', state: 'waiting_for_space', person_id: 'owner' },
    { id: 'dl_dddddddddddddddddddddddd', name: 'report.pdf', display_name: 'report.pdf', message: 'Files is full. report.pdf waits until there is room.', size: 10, sha256: 'w', verdict: 'unscanned', reason: 'No room in Files', received_at: '2026-11-20T12:00:00Z', state: 'waiting_for_space', person_id: 'owner' },
  ];
  let rows = held;
  const calls = mount((c) => {
    if (c.path === '/v1/files/downloads' && c.method === 'GET') return json({ items: rows });
    if (c.path.endsWith('/release') && c.method === 'POST') return json({ id: 'act_1', type: 'files.download.release', state: 'pending' }, 202);
    if (c.method === 'DELETE' && c.path.startsWith('/v1/files/downloads/')) { rows = rows.slice(1); return json({ id: held[0]!.id, state: 'discarded' }); }
    return undefined;
  });
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Downloads' }));
  const list = within(await screen.findByRole('list', { name: 'Held downloads' }));
  expect(list.getByText('setup.exe')).toBeInTheDocument();
  expect(list.getByText(/Checked and clean; waiting for room in Files/)).toHaveTextContent('photo.png');
  expect(list.getByText(/Not checked for viruses; waiting for room in Files/)).toHaveTextContent('report.pdf'); // never called clean
  await u.click(list.getByRole('button', { name: 'Ask to release setup.exe' }));
  const link = await screen.findByRole('link', { name: 'Decide it in Approvals' });
  expect(link).toHaveAttribute('href', '/approvals?highlight=act_1');
  const post = calls.find((c) => c.method === 'POST' && c.path.endsWith('/release'))!;
  expect(post.path).toBe('/v1/files/downloads/dl_aaaaaaaaaaaaaaaaaaaaaaaa/release');
  expect(post.headers.get('Idempotency-Key')).toBeTruthy();
  await u.click(list.getByRole('button', { name: 'Delete it: setup.exe' }));
  expect(calls.some((c) => c.method === 'DELETE')).toBe(false);
  await u.click(await screen.findByRole('button', { name: 'Delete for good' }));
  await waitFor(() => expect(calls.filter((c) => c.method === 'DELETE').map((c) => c.path)).toEqual(['/v1/files/downloads/dl_aaaaaaaaaaaaaaaaaaaaaaaa']));
  await waitFor(() => expect(screen.queryByText('setup.exe')).not.toBeInTheDocument());
});

it('says nothing is held when the list is empty', async () => {
  mount((c) => (c.path === '/v1/files/downloads' ? json({ items: [] }) : undefined));
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Downloads' }));
  expect(await screen.findByText('No downloads are being held.')).toBeInTheDocument();
});

it('offers a non-owner no release button, only discard', async () => {
  mount((c) => (c.path === '/v1/files/downloads' ? json({ items: [{ id: 'dl_cccccccccccccccccccccccc', name: 'a.zip', display_name: 'a.zip', message: 'a.zip is a packed file. OneMind cannot see whether a program is in it. It is held.', size: 1, sha256: 'z', verdict: 'archive', reason: 'Archives are held', received_at: '2026-11-20T10:00:00Z', state: 'held' }] }) : undefined), 'adult-demo');
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Held downloads' }));
  expect(await screen.findByText('An owner can move it to your Files.')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /Ask to release/ })).not.toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Delete it: a.zip' })).toBeInTheDocument();
});

it("shows the box's reading of a photo in the Files preview, and reads details only for photos and videos", async () => {
  const calls = mount((c) => {
    if (c.path === '/v1/files/list') return json([{ name: 'a.jpg', path: '/a.jpg', type: 'file', size: 9, mtime: '2026-11-20T10:00:00Z', mime: 'image/jpeg' }]);
    if (c.path === '/v1/files/preview') return json({ mime: 'image/jpeg', kind: 'image', size: 9, inline_safe: false });
    if (c.path === '/v1/files/details') return json({ root: 'home:owner', path: '/a.jpg', name: 'a.jpg', kind: 'image', media: null, exif: { taken_at: null, camera: { make: 'Acme', model: 'One' }, width: 640, height: 480, gps: null } });
    return undefined;
  });
  await openFile('a.jpg');
  expect(await screen.findByText('Acme One')).toBeInTheDocument();
  expect(screen.getByText('640 × 480')).toBeInTheDocument();
  expect(calls.find((c) => c.path === '/v1/files/details')?.search.get('path')).toBe('/a.jpg');
});

it('does not ask for photo details when previewing a text file', async () => {
  const calls = mount();
  await openFile('notes.txt');
  expect(await screen.findByText('hello notes')).toBeInTheDocument();
  expect(calls.some((c) => c.path === '/v1/files/details')).toBe(false);
});

it('shows upload progress and cancels part way: stops sending and deletes what arrived', async () => {
  let release!: () => void;
  const firstChunk = new Promise<void>((resolve) => { release = resolve; });
  const calls = mount((c) => {
    if (c.path === '/v1/files/uploads' && c.method === 'POST') return new Response('{}', { status: 201, headers: { Location: '/v1/files/uploads/upl_7', 'Upload-Offset': '0' } });
    if (c.path === '/v1/files/uploads/upl_7' && c.method === 'PATCH') return firstChunk.then(() => new Response(null, { status: 204, headers: { 'Upload-Offset': String(256 * 1024) } }));
    if (c.path === '/v1/files/uploads/upl_7' && c.method === 'DELETE') return new Response(null, { status: 204 });
  });
  const u = userEvent.setup();
  await u.upload(await screen.findByLabelText('Choose files to upload'), new File([new Uint8Array(256 * 1024 + 10)], 'big.bin'));
  expect(await screen.findByRole('meter', { name: 'Upload of big.bin' })).toBeInTheDocument();
  await u.click(screen.getByRole('button', { name: 'Cancel upload' }));
  release();
  expect(await screen.findByText('Upload of big.bin cancelled. Nothing was saved.')).toBeInTheDocument();
  expect(calls.filter((c) => c.method === 'PATCH')).toHaveLength(1);
  const del = calls.find((c) => c.method === 'DELETE' && c.path === '/v1/files/uploads/upl_7')!;
  expect(del.headers.get('Tus-Resumable')).toBe('1.0.0');
  expect(screen.queryByRole('meter', { name: 'Upload of big.bin' })).not.toBeInTheDocument();
  expect(screen.queryByRole('alert')).not.toBeInTheDocument();
});

it('reviews a request as the box holds it now and approves the current plan', async () => {
  const now = { ...request, plan: { summary: 'app photos gets read and write access to shared:/' }, plan_sha256: 'sha256:new' };
  const calls = mount((c) => {
    if (c.path === '/v1/files/requests/frq_1' && c.method === 'GET') return json(now);
    if (c.path.endsWith('/approve')) return json({ ...now, state: 'executed' });
  });
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Sharing' }));
  await u.click(await screen.findByRole('button', { name: 'Review request frq_1' }));
  const dialog = within(screen.getByRole('alertdialog'));
  expect(await dialog.findByText('This request changed since the list loaded. You are seeing the current plan.')).toBeInTheDocument();
  expect(dialog.getByText(/read and write access/)).toBeInTheDocument();
  expect(dialog.getByText('Waiting for a decision')).toBeInTheDocument();
  await u.click(dialog.getByRole('button', { name: 'Approve this plan' }));
  await waitFor(() => expect(calls.find((c) => c.path === '/v1/files/requests/frq_1/approve')).toBeDefined());
  expect(JSON.parse(calls.find((c) => c.path.endsWith('/approve'))!.body)).toEqual({ plan_sha256: 'sha256:new' });
});

it('says so when the request cannot be re-read, and still binds the listed plan', async () => {
  const calls = mount((c) => {
    if (c.path === '/v1/files/requests/frq_1' && c.method === 'GET') return json({ error: 'internal', message: 'boom' }, 500);
    if (c.path.endsWith('/approve')) return json({ ...request, state: 'executed' });
  });
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Sharing' }));
  await u.click(await screen.findByRole('button', { name: 'Review request frq_1' }));
  expect(await screen.findByText('Could not re-read this request from the box. Showing it as listed.')).toBeInTheDocument();
  await u.click(screen.getByRole('button', { name: 'Approve this plan' }));
  await waitFor(() => expect(calls.find((c) => c.path === '/v1/files/requests/frq_1/approve')).toBeDefined());
  expect(JSON.parse(calls.find((c) => c.path.endsWith('/approve'))!.body)).toEqual({ plan_sha256: 'sha256:abc' });
});

it('shows a person the details of their own request, in plain words, and lets them withdraw it', async () => {
  const mine = { ...request, requested_by: { id: 'alex', kind: 'person' }, reason: 'for the holiday photos' };
  const calls = mount((c) => {
    if (c.path === '/v1/files/roots') return json([{ ...roots[0]!, root: 'home:alex' }]);
    if (c.path === '/v1/files/requests') return json([mine, { ...request, id: 'frq_old', state: 'denied', deny_reason: 'not this folder' }]);
    if (c.path === '/v1/files/requests/frq_1/cancel') return json({ ...mine, state: 'cancelled' });
  }, 'adult-demo');
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Sharing' }));
  expect(await screen.findByText('Turned down')).toBeInTheDocument();
  await u.click(screen.getByRole('button', { name: 'Details of request frq_old' }));
  let dialog = within(screen.getByRole('alertdialog', { name: 'Request details' }));
  expect(await dialog.findByText('not this folder')).toBeInTheDocument();
  expect(dialog.queryByRole('button', { name: 'Approve this plan' })).not.toBeInTheDocument();
  expect(dialog.queryByRole('button', { name: 'Withdraw request' })).not.toBeInTheDocument();
  await u.click(dialog.getByRole('button', { name: 'Close' }));
  await u.click(screen.getByRole('button', { name: 'Details of request frq_1' }));
  dialog = within(screen.getByRole('alertdialog', { name: 'Request details' }));
  expect(await dialog.findByText('for the holiday photos')).toBeInTheDocument();
  expect(dialog.queryByText(/frq_1/)).not.toBeInTheDocument();
  await u.click(dialog.getByRole('button', { name: 'Withdraw request' }));
  await waitFor(() => expect(calls.find((c) => c.path === '/v1/files/requests/frq_1/cancel')).toBeDefined());
  expect(calls.some((c) => c.path.endsWith('/approve'))).toBe(false);
});

it('keeps a newer Files search when the older hub reply arrives last', async () => {
  let finish!: (response: Response) => void;
  const older = new Promise<Response>(resolve => { finish = resolve; });
  const hit = (title: string) => ({
    id: title, provider: 'files', app_id: 'files', type: 'file', title, subtitle: 'My files /',
    link: 'onemind://app/files/open?root=home%3Aowner&path=%2Fnotes.txt',
  });
  const calls = mount(c => c.path === '/v1/search'
    ? c.search.get('q') === 'old' ? older : json([hit('New match')]) : undefined);
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Search files' }));
  const input = screen.getByRole('textbox', { name: 'Search every place' });
  await u.type(input, 'old{Enter}');
  await waitFor(() => expect(calls.some(c => c.path === '/v1/search' && c.search.get('q') === 'old')).toBe(true));
  await u.clear(input);
  await u.type(input, 'new');
  expect(await screen.findByRole('link', { name: 'New match' })).toHaveAttribute('href', '/files?root=home%3Aowner&path=%2Fnotes.txt&select=1');
  await act(async () => { finish(json([hit('Old match')])); await older; });
  expect(screen.queryByRole('link', { name: 'Old match' })).toBeNull();
  expect(screen.getByRole('link', { name: 'New match' })).toBeVisible();
  expect(calls.filter(c => c.path === '/v1/search').every(c => c.headers.get('Authorization') === 'Bearer owner-demo')).toBe(true);
});

it('selects by a date, names the selected file in Trash, and clears only on a plain empty-space click', async () => {
  const other = { ...entries[1], name: 'garden.txt', path: '/garden.txt' };
  const calls = mount(c => c.path === '/v1/files/list' ? json([...entries, other]) : undefined);
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Show list' }));
  await u.click(await screen.findByRole('button', { name: 'Open notes.txt' }));
  const garden = screen.getByRole('button', { name: 'Open garden.txt' });
  const date = garden.closest('tr')!.querySelector('time')!;
  await u.click(date);
  expect(garden).toHaveAttribute('aria-pressed', 'true');
  expect(screen.getByRole('button', { name: 'Open notes.txt' })).toHaveAttribute('aria-pressed', 'false');
  await u.click(screen.getByRole('button', { name: 'Move garden.txt to trash' }));
  expect(await screen.findByRole('alertdialog', { name: 'Move garden.txt to the trash?' })).toBeVisible();
  await u.keyboard('{Escape}');

  const empty = screen.getByRole('region', { name: 'Files contents' });
  await u.keyboard('{Shift>}');
  await u.click(empty);
  await u.keyboard('{/Shift}');
  expect(garden).toHaveAttribute('aria-pressed', 'true');
  fireEvent.contextMenu(empty, { button: 2 });
  expect(garden).toHaveAttribute('aria-pressed', 'true');
  await u.click(empty);
  expect(garden).toHaveAttribute('aria-pressed', 'false');
  expect(screen.queryByRole('button', { name: 'Move garden.txt to trash' })).toBeNull();
  expect(calls.some(call => call.path === '/v1/files/ops')).toBe(false);
});

it('clears the selection on opening live Files search and keeps the file sign consistent', async () => {
  const calls = mount(c => c.path === '/v1/search' ? json([{
    id: 'live-match', provider: 'files', app_id: 'files', type: 'file', title: 'notes.txt',
    link: 'onemind://app/files/open?root=home%3Aowner&path=%2Fnotes.txt',
  }]) : undefined);
  const u = userEvent.setup();
  const file = await screen.findByRole('button', { name: 'Open notes.txt' });
  await u.click(file);
  const sign = file.querySelector('[data-kind]')?.getAttribute('data-kind');
  expect(sign).toBe('text');
  expect(file).toHaveAttribute('aria-pressed', 'true');
  await u.click(screen.getByRole('button', { name: 'Search files' }));
  expect(screen.queryByRole('group', { name: 'Selection actions' })).toBeNull();
  expect(file).toHaveAttribute('aria-pressed', 'false');
  expect(screen.queryByRole('button', { name: 'Search' })).toBeNull();
  const input = screen.getByRole('textbox', { name: 'Search every place' });
  await u.type(input, 'note');
  const hit = await screen.findByRole('link', { name: 'notes.txt' });
  expect(hit.querySelector('[data-kind]')).toHaveAttribute('data-kind', sign!);
  expect(calls.filter(call => call.path === '/v1/search').map(call => call.search.get('q'))).toEqual(['note']);
  await u.clear(input);
  expect(screen.queryByRole('link', { name: 'notes.txt' })).toBeNull();
  expect(file).toBeVisible();
  await u.click(screen.getByRole('button', { name: 'Close search' }));
  expect(screen.getByRole('group', { name: 'Selection actions' })).toHaveTextContent('No selection');
});

it('selects with the keyboard and uses Space to preview and return focus', async () => {
  mount();
  const folder = await screen.findByRole('button', { name: 'Open Docs' });
  folder.focus();
  const u = userEvent.setup();
  await u.keyboard('{ArrowRight}');
  const file = screen.getByRole('button', { name: 'Open notes.txt' });
  expect(file).toHaveFocus();
  expect(file).toHaveAttribute('aria-pressed', 'true');
  await u.keyboard(' ');
  const dialog = await screen.findByRole('dialog', { name: 'Preview: notes.txt' });
  expect(within(dialog).getByRole('button', { name: 'Close preview' })).toHaveFocus();
  expect(await within(dialog).findByText('hello notes')).toBeVisible();
  await u.keyboard(' ');
  await waitFor(() => expect(dialog).not.toBeInTheDocument());
  await waitFor(() => expect(file).toHaveFocus());
});

it.each(['file', 'another control'])('keeps focus on %s when preview Close precedes the browser Back commit', async destination => {
  const { href } = window.location;
  const { state } = window.history;
  onTestFinished(() => window.history.replaceState(state, '', href));
  const u = userEvent.setup();
  const calls = mount(undefined, 'owner-demo', undefined, '/files', true);
  const back = window.history.go.bind(window.history);
  const go = vi.spyOn(window.history, 'go').mockImplementation(() => {});
  const file = await screen.findByRole('button', { name: 'Open notes.txt' });
  await u.click(file);
  const focus = file.focus.bind(file);
  // jsdom does not enforce the browser's inert focus rule.
  vi.spyOn(file, 'focus').mockImplementation(options => {
    if (!Array.from(document.querySelectorAll<HTMLElement>('.files-frame > *')).some(node => node.inert && node.contains(file))) focus(options);
  });
  await u.keyboard('{Shift>}{F10}{/Shift}');
  await u.click(await screen.findByRole('menuitem', { name: /^Open$/ }));
  const preview = await screen.findByRole('dialog', { name: 'Preview: notes.txt' });
  expect(await within(preview).findByText('hello notes')).toBeVisible();
  const close = within(preview).getByRole('button', { name: 'Close preview' });
  expect(close).toHaveFocus();
  await u.click(close);
  expect(go).toHaveBeenCalledExactlyOnceWith(-1);
  // Run the frame that used to restore focus before history finishes changing.
  await act(async () => { await new Promise(requestAnimationFrame); });
  expect(preview).toBeVisible();
  expect(close).toHaveFocus();
  render(<button>Outside Files</button>);
  const elsewhere = screen.getByRole('button', { name: 'Outside Files' });
  if (destination === 'another control') elsewhere.focus();
  back(-1);
  await waitFor(() => expect(preview).not.toBeInTheDocument());
  expect(file).toBeVisible();
  expect(file).toHaveAttribute('aria-pressed', 'true');
  expect(destination === 'file' ? file : elsewhere).toHaveFocus();
  expect(calls.some(call => call.method !== 'GET')).toBe(false);
});

it('scrolls to and marks a top-bar deep link without opening the viewer', async () => {
  const calls = mount(c => c.path === '/v1/files/stat' && c.search.get('path') === '/notes.txt'
    ? json({ ...entries[1], root: roots[0]!.root }) : undefined,
  'owner-demo', undefined, '/files?root=home%3Aowner&path=%2Fnotes.txt&select=1');
  const file = await screen.findByRole('button', { name: 'Open notes.txt' });
  expect(file).toHaveAttribute('aria-pressed', 'true');
  await waitFor(() => expect(file).toHaveFocus());
  expect(screen.queryByRole('dialog', { name: 'Preview: notes.txt' })).toBeNull();
  expect(calls.some(c => c.path === '/v1/files/preview')).toBe(false);
});

it('moves a selected file through the folder picker and undoes the confirmed move', async () => {
  const original = { ...entries[1]!, root: roots[0]!.root };
  const moved = { ...original, path: '/Docs/notes.txt' };
  let current = original;
  const calls = mount(c => {
    if (c.path === '/v1/files/list') {
      return json(c.search.get('path') === '/Docs' ? (current.path === moved.path ? [current] : [])
        : [entries[0], ...(current.path === original.path ? [current] : [])]);
    }
    if (c.path === '/v1/files/stat' && c.search.get('path') === current.path) return json(current);
    if (c.path === '/v1/files/ops' && c.method === 'POST') {
      current = JSON.parse(c.body).to_path === moved.path ? moved : original;
      return json(current);
    }
  });
  const u = userEvent.setup();
  await selectFile('notes.txt');
  await pickSelection(u, 'Move to…');
  const picker = within(await screen.findByRole('dialog', { name: 'Move notes.txt to…' }));
  await u.click(await picker.findByRole('button', { name: 'Docs' }));
  await u.click(picker.getByRole('button', { name: 'Move here' }));
  expect(await screen.findByText('Moved 1 item.')).toBeVisible();
  await u.click(screen.getByRole('button', { name: 'Undo' }));
  expect(await screen.findByText('Undid changes to 1 item.')).toBeVisible();
  expect(await screen.findByRole('button', { name: 'Open notes.txt' })).toBeVisible();
  expect(calls.filter(c => c.path === '/v1/files/ops').map(c => JSON.parse(c.body))).toEqual([
    { op: 'move', root: original.root, path: original.path, to_root: original.root, to_path: moved.path },
    { op: 'move', root: original.root, path: moved.path, to_root: original.root, to_path: original.path },
  ]);
});

it('presents Recent in the hub order after the last Link page and refreshes from the head', async () => {
  const intervals = vi.spyOn(window, 'setInterval');
  let finish!: (response: Response) => void;
  const end = new Promise<Response>(resolve => { finish = resolve; });
  const root = roots[0]!.root;
  const file = (id: string, name: string, changed_at: string) =>
    ({ id, root, name, path: '/' + name, type: 'file', size: 1, mtime: '2026-11-01T10:00:00Z', changed_at, parent_id: null });
  let round = 0;
  const calls = mount(c => {
    if (c.path !== '/v1/files/recent') return undefined;
    if (c.search.has('cursor')) return end;
    if (++round > 1) return json([file('new', 'Replacement.txt', '2026-12-27T10:00:00Z')]);
    return new Response(JSON.stringify([file('new', 'New.txt', '2026-12-26T10:00:00Z')]), {
      headers: { 'Content-Type': 'application/json', Link: '</v1/files/recent?limit=100&cursor=next>; rel="next"' },
    });
  });
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Recent' }));
  await waitFor(() => expect(calls.some(c => c.path === '/v1/files/recent' && c.search.get('cursor') === 'next')).toBe(true));
  expect(screen.queryByRole('link', { name: 'New.txt' })).toBeNull();
  finish(json([file('old', 'Old.txt', '2026-12-24T10:00:00Z'), file('new', 'New.txt', '2026-12-26T10:00:00Z')]));
  expect(await screen.findByRole('link', { name: 'New.txt' })).toBeVisible();
  const paths = screen.getAllByRole('link', { name: /^(?:Old|New)\.txt$/ }).map(link => link.getAttribute('aria-label'));
  expect(paths).toEqual(['New.txt', 'Old.txt']);
  const row = screen.getByRole('row', { name: /New.txt/ });
  expect(within(row).getByText('My files')).toBeVisible();
  expect(within(row).getByText('1 B')).toBeVisible();
  expect(row.querySelector('time')).toHaveAttribute('datetime', '2026-12-26T10:00:00Z');
  expect(screen.queryByRole('button', { name: 'Refresh recent files' })).toBeNull();
  const refresh = intervals.mock.calls.filter(([, delay]) => delay === 15_000).at(-1)?.[0];
  expect(refresh).toBeTypeOf('function');
  await act(async () => { if (typeof refresh === 'function') refresh(); });
  expect(await screen.findByRole('link', { name: 'Replacement.txt' })).toBeVisible();
  expect(screen.queryByRole('link', { name: 'Old.txt' })).toBeNull();
  expect(calls.filter(c => c.path === '/v1/files/recent').map(c => c.search.get('cursor'))).toEqual([null, 'next', null]);
});

it('opens Recent on an earlier hub without a recent route or a fallback request', async () => {
  const calls = mount(c => c.path === '/v1/files/recent' ? json({ error: 'not_found', message: 'Not Found' }, 404) : undefined);
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Recent' }));
  await waitFor(() => expect(calls.filter(c => c.path === '/v1/files/recent')).toHaveLength(1));
  await waitFor(() => expect(screen.queryByText('Reading recent files…')).toBeNull());
  expect(screen.getByRole('button', { name: 'Recent' })).toHaveAttribute('aria-pressed', 'true');
  expect(screen.queryByRole('group', { name: 'Recent files' })).toBeNull();
  expect(screen.queryByRole('alert')).toBeNull();
  expect(calls.some(c => c.path === '/v1/sync/changes')).toBe(false);
});

it('shows a real Recent denial and removes rows from an earlier read', async () => {
  const intervals = vi.spyOn(window, 'setInterval');
  let denied = false;
  mount(c => {
    if (c.path !== '/v1/files/recent') return undefined;
    if (denied) return json({ error: 'permission_denied', message: 'The hub declined this request' }, 403);
    return json([{ ...entries[1], root: roots[0]!.root, id: 'previously-visible', parent_id: null, changed_at: entries[1]!.mtime }]);
  });
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Recent' }));
  expect(await screen.findByRole('link', { name: 'notes.txt' })).toBeVisible();
  denied = true;
  const refresh = intervals.mock.calls.filter(([, delay]) => delay === 15_000).at(-1)?.[0];
  expect(refresh).toBeTypeOf('function');
  await act(async () => { if (typeof refresh === 'function') refresh(); });
  expect(await screen.findByText('Could not read recent files. The hub declined this request')).toBeVisible();
  expect(screen.queryByRole('group', { name: 'Recent files' })).toBeNull();
});

it('reveals a search result even when its selection address already matches the current URL', async () => {
  mount(c => {
    if (c.path === '/v1/files/stat' && c.search.get('path') === '/notes.txt') return json({ ...entries[1], root: 'home:owner' });
    if (c.path === '/v1/search') return json([{ id: 'fixture', provider: 'files', app_id: 'files', type: 'file', title: 'notes.txt',
      link: 'onemind://app/files/open?root=home%3Aowner&path=%2Fnotes.txt' }]);
  }, 'owner-demo', undefined, '/files?root=home%3Aowner&path=%2Fnotes.txt&select=1');
  const u = userEvent.setup();
  expect(await screen.findByRole('button', { name: 'Open notes.txt' })).toHaveAttribute('aria-pressed', 'true');
  await pickSelection(u, 'Clear selection');
  await u.click(screen.getByRole('button', { name: 'Search files' }));
  await u.type(screen.getByRole('textbox', { name: 'Search every place' }), 'notes{Enter}');
  await u.click(await screen.findByRole('link', { name: 'notes.txt' }));
  const result = await screen.findByRole('button', { name: 'Open notes.txt' });
  expect(result).toHaveAttribute('aria-pressed', 'true');
  await waitFor(() => expect(result).toHaveFocus());
  expect(screen.queryByRole('textbox', { name: 'Search every place' })).toBeNull();
});

it('uses Enter to activate the file context menu without also opening the first folder', async () => {
  const calls = mount();
  const entry = await screen.findByRole('button', { name: 'Open notes.txt' });
  entry.focus();
  const u = userEvent.setup();
  await u.keyboard('{Shift>}{F10}{/Shift}');
  const menu = within(await screen.findByRole('menu', { name: 'notes.txt' }));
  menu.getByRole('menuitem', { name: 'Move to…' }).focus();
  await u.keyboard('{Enter}');
  expect(await screen.findByRole('dialog', { name: 'Move notes.txt to…' })).toBeVisible();
  expect(calls.some(c => c.path === '/v1/files/preview')).toBe(false);
  expect(calls.some(c => c.path === '/v1/files/list' && c.search.get('path') === '/Docs')).toBe(false);
});

it('formats list times relative to local calendar days without seconds', () => {
  const now = new Date(2026, 11, 27, 12).getTime();
  const stamp = (day: number) => new Date(2026, 11, day, 23, 53, 28).toISOString();
  const time = new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' });
  expect(fileWhen(new Date(2026, 11, 27, 11, 53, 28).toISOString(), now)).toBe(
    `Today, ${time.format(new Date(2026, 11, 27, 11, 53))}`,
  );
  expect(fileWhen(stamp(26), now)).toBe(`Yesterday, ${time.format(new Date(2026, 11, 26, 23, 53))}`);
  expect(fileDay(stamp(22), now)).toBe('Earlier');
  expect(fileWhen(stamp(22), now)).toBe(new Intl.DateTimeFormat(undefined,
    { month: 'short', day: 'numeric', year: 'numeric' }).format(new Date(2026, 11, 22, 23, 53)));
});

it('shows an absent Downloads folder without probing its missing path on return', async () => {
  const calls = mount(c => c.path === '/v1/files/downloads' ? json({ items: [] }) : undefined);
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Downloads' }));
  expect(await screen.findByText('Nothing downloaded yet.')).toBeVisible();
  await u.click(screen.getByRole('button', { name: 'Sharing' }));
  await u.click(screen.getByRole('button', { name: 'Downloads' }));
  expect(await screen.findByText('Nothing downloaded yet.')).toBeVisible();
  expect(calls.filter(c => c.search.get('path') === '/Downloads')).toHaveLength(0);
});

it.each([false, true])('uses the Files visibility rules with gateway marks %s', async marked => {
  const names = [
    { name: 'visible-note.txt', path: '/visible-note.txt', hidden: false },
    { name: '.personal-note.txt', path: '/.personal-note.txt', hidden: true },
    { name: 'hidden-descendant.txt', path: '/.hidden/hidden-descendant.txt', hidden: false },
    { name: 'thumbs.DB', path: '/thumbs.DB', hidden: true },
    { name: '~$Draft.docx', path: '/~$Draft.docx', hidden: true },
    { name: 'artifact-descendant.txt', path: '/.Trash-1000/artifact-descendant.txt', hidden: true },
  ];
  const listedNames = marked ? [...names, { name: 'marked-by-hub.txt', path: '/marked-by-hub.txt', hidden: true }] : names;
  const root = roots[0]!.root;
  const stamp = '2026-12-27T10:00:00Z';
  const listed = listedNames.map(({ hidden, ...file }) => ({
    ...file, size: 1, mtime: stamp, type: 'file', ...(marked && { hidden }),
  }));
  const changes = names.map((file, index) => ({
    id: String(index), name: file.name, path: file.path, type: 'file', size: 1, mtime: stamp, deleted: false, revision: 1, hash: null, parent_id: null,
  }));
  const hits = names.map((file, index) => ({
    id: String(index), provider: 'files', app_id: 'files', type: 'file', title: file.name,
    link: 'onemind://app/files/open?' + new URLSearchParams({ root, path: file.path }),
  }));
  mount(c => {
    if (c.path === '/v1/files/list') return json(listed);
    if (c.path === '/v1/files/recent') return json(changes.map(file => ({ ...file, root, changed_at: stamp })));
    if (c.path === '/v1/search') return json(hits);
    return undefined;
  });

  const u = userEvent.setup();
  const expectNames = (role: 'button' | 'link', visible: string[], hidden: string[]) => {
    const label = (name: string) => role === 'button' ? 'Open ' + name : name;
    for (const name of visible) expect(screen.getByRole(role, { name: label(name) })).toBeVisible();
    for (const name of hidden) expect(screen.queryByRole(role, { name: label(name) })).toBeNull();
  };
  await screen.findByRole('button', { name: 'Open visible-note.txt' });
  await u.click(screen.getByRole('button', { name: 'Show list' }));
  expectNames('button', [listedNames[0]!.name], listedNames.slice(1).map(file => file.name));
  await u.click((await filesMenu(u)).getByRole('menuitem', { name: 'Show hidden files' }));
  expectNames('button', listedNames.map(file => file.name), []);
  await u.click(screen.getByRole('button', { name: 'Show icons' }));
  expectNames('button', listedNames.map(file => file.name), []);
  await u.click((await filesMenu(u)).getByRole('menuitem', { name: 'Hide hidden files' }));
  expectNames('button', [listedNames[0]!.name], listedNames.slice(1).map(file => file.name));

  await u.click(screen.getByRole('button', { name: 'Recent' }));
  await screen.findByRole('link', { name: 'visible-note.txt' });
  expectNames('link', [names[0]!.name], names.slice(1).map(file => file.name));
  await u.click((await filesMenu(u)).getByRole('menuitem', { name: 'Show hidden files' }));
  expectNames('link', names.slice(0, 3).map(file => file.name), names.slice(3).map(file => file.name));

  await u.click(screen.getByRole('button', { name: 'Search files' }));
  await u.type(screen.getByRole('textbox', { name: 'Search every place' }), 'note{Enter}');
  await screen.findByRole('group', { name: 'File search results' });
  expectNames('link', names.slice(0, 3).map(file => file.name), names.slice(3).map(file => file.name));
  await u.click((await filesMenu(u)).getByRole('menuitem', { name: 'Hide hidden files' }));
  expectNames('link', [names[0]!.name], names.slice(1).map(file => file.name));
});

it('uses the old preview size when an older gateway rejects 2048', async () => {
  const path = '/Fixture preview.heic';
  const calls = mount(c => {
    if (c.path === '/v1/files/list') return json([{ ...entries[1], name: path.slice(1), path, mime: 'image/heic' }]);
    if (c.path === '/v1/files/preview') return json({ mime: 'image/heic', kind: 'image', size: 128, inline_safe: false });
    if (c.path !== '/v1/files/thumbnail') return undefined;
    if (c.search.get('size') === '2048') return json({ error: 'invalid', message: 'size exceeds 1024' }, 422);
    const bytes = new Uint8Array([255, 216, 255, 217]);
    const type = 'image/jpeg';
    const response = new Response(bytes, { headers: { 'Content-Type': type } });
    const clone = response.clone.bind(response);
    vi.spyOn(response, 'clone').mockImplementation(() => {
      const copy = clone();
      // The shared transport clones reads and JSDOM's FileReader needs a browser Blob.
      vi.spyOn(copy, 'blob').mockResolvedValue(new Blob([bytes], { type }));
      return copy;
    });
    return response;
  });
  await openFile(path.slice(1));
  const dialog = await screen.findByRole('dialog', { name: 'Preview: ' + path.slice(1) });
  await waitFor(() => expect(calls.filter(c => c.path === '/v1/files/thumbnail' && c.search.get('size') !== '128').map(c => c.search.get('size')))
    .toEqual(['2048', '1024']));
  expect(await within(dialog).findByRole('img', { name: path.slice(1) })).toHaveAttribute('src', 'data:image/jpeg;base64,/9j/2Q==');
});
