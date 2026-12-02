// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { ToastProvider } from '@onemind/ui';
import { MockApi } from '../api/mock';
import { AppRoute } from '../pages/AppRoute';
import { SessionProvider } from '../session';
import { toRoute } from '../shell/routes';
import { BuiltinAppDirectory } from './BuiltinAppDirectory';
import type { BuiltinApp } from './registry';

const RECORDS = '/v1/builtin-apps/notes/records';
const NOTE_ID = '00000000-0000-4000-8000-000000000001';
const NOTES = {
  id: 'notes', name: 'Notes', state: 'records', route: '/apps/notes', kinds: ['note'], roles: ['owner', 'adult'],
} as BuiltinApp;
const MAIL = {
  id: 'mail', name: 'Mail', state: 'records', route: '/apps/mail', kinds: ['message'], roles: ['owner'],
} as BuiltinApp;
const NO_ENGINE = {
  id: 'test-engine', name: 'Test Engine', state: 'unavailable', route: '/apps/test-engine', description: 'Install the engine from Market.',
} as BuiltinApp;
const MESSAGES = {
  id: 'messages', name: 'Messages', state: 'existing', route: '/apps/messages',
} as BuiltinApp;
const NOTE = {
  id: NOTE_ID, kind: 'note', title: 'Garden', body: '## Plan', place_id: 'garden', node_id: null, tags: ['spring'],
  shared_roles: [], shared_agents: [], author: 'owner', version: 1, deleted: false,
  created_at: '2026-12-01T16:00:00Z', updated_at: '2026-12-01T16:00:00Z',
};

function json(body: unknown, status = 200, headers?: HeadersInit) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json', ...headers } });
}

function mount(route: string, handle: (url: URL, init?: RequestInit) => Response) {
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  const fetch = vi.fn(async (input: string, init?: RequestInit) => {
    const url = new URL(input);
    if (url.pathname === '/v1/builtin-apps') return json([NOTES, NO_ENGINE, MAIL, MESSAGES]);
    if (url.pathname === '/v1/sites') return json([{ id: 'garden', name: 'Back garden' }]);
    return handle(url, init);
  });
  vi.stubGlobal('fetch', fetch);
  render(<MemoryRouter initialEntries={[route]}>
    <SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'), knownPrincipal: () => ({ id: 'owner', kind: 'person', role: 'owner' }) }}>
      <ToastProvider>
        <Routes>
          <Route path="/built-in" element={<BuiltinAppDirectory />} />
          <Route path="/apps/:appId/*" element={<AppRoute />} />
          <Route path="/approvals" element={<h1>Approvals</h1>} />
        </Routes>
      </ToastProvider>
    </SessionProvider>
  </MemoryRouter>);
  return fetch;
}

afterEach(() => vi.unstubAllGlobals());

it('opens an unavailable app from the live registry without requesting synthetic records', async () => {
  const fetch = mount('/built-in', () => json({}, 404));
  await userEvent.setup().click(await screen.findByRole('link', { name: 'Test Engine' }));
  expect(await screen.findByText('Install the engine from Market.')).toBeInTheDocument();
  expect(fetch.mock.calls.some(([url]) => new URL(url).pathname.endsWith('/records'))).toBe(false);
});

it('creates and edits a Markdown note using versioned gateway requests', async () => {
  let saved = NOTE;
  const fetch = mount('/apps/notes', (url, init) => {
    if (url.pathname.endsWith('/attachments')) return json([]);
    if (url.pathname === RECORDS && init?.method === 'POST') return json(saved, 201);
    if (url.pathname === RECORDS) return json(url.searchParams.get('q') === 'spring' ? [saved] : []);
    if (url.pathname === `${RECORDS}/${NOTE_ID}` && init?.method === 'PUT') {
      saved = { ...saved, title: 'Garden beds', version: 2 };
      return json(saved);
    }
    return json(saved);
  });
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'New note' }));
  await user.type(screen.getByLabelText('Title'), NOTE.title);
  await user.type(screen.getByLabelText('Markdown'), NOTE.body);
  const editorPlace = screen.getByLabelText('Place');
  await user.selectOptions(editorPlace, await within(editorPlace).findByRole('option', { name: 'Back garden' }));
  await user.type(screen.getByLabelText('Tags (comma separated)'), 'spring, planting');
  await user.click(screen.getByRole('button', { name: 'Preview' }));
  expect(screen.getByRole('heading', { name: 'Plan' })).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Save note' }));
  expect(await screen.findByRole('heading', { name: 'Garden' })).toBeInTheDocument();
  const post = fetch.mock.calls.find(([, init]) => init?.method === 'POST')?.[1];
  expect(new Headers(post?.headers).get('Idempotency-Key')).toMatch(/^[0-9a-f-]{36}$/);
  expect(JSON.parse(String(post?.body))).toMatchObject({ title: NOTE.title, body: NOTE.body, place_id: 'garden', tags: ['spring', 'planting'] });
  expect(await screen.findByText('Place · Back garden')).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Edit note' }));
  await user.type(screen.getByLabelText('Title'), ' beds');
  await user.click(screen.getByRole('button', { name: 'Save note' }));
  expect(await screen.findByRole('heading', { name: 'Garden beds' })).toBeInTheDocument();
  const put = fetch.mock.calls.find(([, init]) => init?.method === 'PUT')?.[1];
  expect(JSON.parse(String(put?.body))).toMatchObject({ title: 'Garden beds', version: 1 });
  await user.click(screen.getByRole('link', { name: 'All notes' }));
  await user.type(screen.getByRole('searchbox', { name: 'Search notes' }), 'spring');
  const placeFilter = screen.getByLabelText('Filter by place');
  await user.selectOptions(placeFilter, await within(placeFilter).findByRole('option', { name: 'Back garden' }));
  await user.type(screen.getByRole('searchbox', { name: 'Filter by tag' }), 'planting');
  await user.click(screen.getByRole('button', { name: 'Search' }));
  expect(await screen.findByRole('link', { name: 'Garden beds' })).toBeInTheDocument();
  expect(fetch.mock.calls.some(([raw]) => {
    const { searchParams } = new URL(raw);
    return searchParams.get('q') === 'spring' && searchParams.get('place_id') === 'garden' && searchParams.get('tag') === 'planting';
  })).toBe(true);
});

it('opens an indexed record, follows its history cursor and files deletion for approval', async () => {
  const route = toRoute(`onemind://app/notes/records/${NOTE_ID}`)!;
  const history = `${RECORDS}/${NOTE_ID}/history`;
  const fetch = mount(route, (url) => {
    if (url.pathname.endsWith('/attachments')) return json([]);
    if (url.pathname.endsWith('/record-requests')) return json({ id: 'action-example', state: 'awaiting_approval' }, 201);
    if (url.pathname === history) return url.searchParams.get('cursor') === '1'
      ? json([{ ...NOTE, version: 2 }])
      : json([NOTE], 200, { Link: `<${history}?cursor=1>; rel="next"` });
    return json({ ...NOTE, version: 2 });
  });
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Show history' }));
  await user.click(await screen.findByRole('button', { name: 'Next page' }));
  expect(await screen.findByText(/Version 2/)).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Delete note' }));
  await user.click(screen.getByRole('button', { name: 'Send to Approvals' }));
  await waitFor(() => expect(screen.getByRole('heading', { name: 'Approvals' })).toBeInTheDocument());
  const post = fetch.mock.calls.find(([, init]) => init?.method === 'POST')?.[1];
  expect(JSON.parse(String(post?.body))).toEqual({ change: 'delete', record_id: NOTE_ID, version: 2 });
  expect(fetch.mock.calls.some(([, init]) => init?.method === 'DELETE')).toBe(false);
});

it('shows private mail setup and keeps Inbox records read-only', async () => {
  const fetch = mount('/apps/mail', (url) => {
    if (url.pathname === '/v1/mail/accounts') return json([]);
    if (url.pathname === '/v1/builtin-apps/mail/records') {
      return json([{ ...NOTE, kind: 'message', title: 'Garden correspondence' }]);
    }
    return json({}, 404);
  });
  expect(await screen.findByText(/Mail is not set up yet/)).toBeInTheDocument();
  expect(screen.getByLabelText('IMAP host (TLS on port 993)')).toBeRequired();
  expect(await screen.findByRole('link', { name: 'Garden correspondence' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'New message' })).toBeNull();
  expect(fetch.mock.calls.every(([, init]) => init?.method === 'GET')).toBe(true);
});

it('opens local Messages from the built-in directory and shows the setup state', async () => {
  const fetch = mount('/built-in', () => json({ state: 'not_set_up' }));
  await userEvent.setup().click(await screen.findByRole('link', { name: 'Messages' }));
  expect(await screen.findByText('Messages is not set up on this box yet.')).toBeInTheDocument();
  expect(fetch.mock.calls.some(([url]) => new URL(url).pathname === '/v1/messages/chat')).toBe(true);
});
