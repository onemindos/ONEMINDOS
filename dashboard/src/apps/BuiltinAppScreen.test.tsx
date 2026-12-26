// SPDX-License-Identifier: Apache-2.0
import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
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
const RECORDER = {
  id: 'recorder', name: 'Recorder', state: 'existing', route: '/apps/recorder',
} as BuiltinApp;
/** An app without a layout of its own, on the shared page. */
const PLAIN = { ...NOTES, id: 'plain', name: 'Plain', route: '/apps/plain' } as BuiltinApp;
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
    const url = new URL(input, window.location.origin);
    if (url.pathname === '/v1/builtin-apps') return json([NOTES, NO_ENGINE, MAIL, MESSAGES, RECORDER, PLAIN]);
    if (url.pathname === '/v1/sites') return json([{ id: 'garden', name: 'Back garden' }]);
    if (url.pathname.endsWith('/record-counts')) return json({ all: 1, shared_with_me: 0, deleted: 0, tags: [{ id: 'planting', count: 1 }], places: [{ id: 'garden', count: 1 }] });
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
  await user.type(screen.getByLabelText('Text'), NOTE.body);
  const editorPlace = screen.getByLabelText('Place');
  await user.selectOptions(editorPlace, await within(editorPlace).findByRole('option', { name: 'Back garden' }));
  await user.type(screen.getByRole('combobox', { name: 'Add a tag' }), 'spring, planting{Enter}');
  await user.click(screen.getByRole('button', { name: 'Read' }));
  expect(screen.getByRole('heading', { name: 'Plan' })).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Save note' }));
  expect(await screen.findByRole('form', { name: 'Note' })).toBeInTheDocument();
  expect(screen.getByLabelText('Title')).toHaveValue('Garden');
  const post = fetch.mock.calls.find(([, init]) => init?.method === 'POST')?.[1];
  expect(new Headers(post?.headers).get('Idempotency-Key')).toMatch(/^[0-9a-f-]{36}$/);
  expect(JSON.parse(String(post?.body))).toMatchObject({ title: NOTE.title, body: NOTE.body, place_id: 'garden', tags: ['spring', 'planting'] });
  expect(within(screen.getByLabelText('Place')).getByRole('option', { name: 'Back garden', selected: true })).toBeInTheDocument();
  await user.type(screen.getByLabelText('Title'), ' beds');
  await user.click(screen.getByRole('button', { name: 'Save note' }));
  await waitFor(() => expect(screen.getByText('Saved')).toBeInTheDocument());
  expect(screen.getByLabelText('Title')).toHaveValue('Garden beds');
  const put = fetch.mock.calls.find(([, init]) => init?.method === 'PUT')?.[1];
  expect(JSON.parse(String(put?.body))).toMatchObject({ title: 'Garden beds', version: 1 });
  const where = within(screen.getByRole('navigation', { name: 'Where to look' }));
  await user.click(where.getByRole('button', { name: /^Back garden/ }));
  await user.click(where.getByRole('button', { name: /^planting/ }));
  await user.type(screen.getByRole('searchbox', { name: 'Search notes' }), 'spring');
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
  await user.click(await screen.findByRole('button', { name: 'Earlier versions' }));
  const versions = within(await screen.findByRole('complementary', { name: 'Earlier versions' }));
  expect(await versions.findByText('Garden')).toBeInTheDocument();
  await waitFor(() => expect(fetch.mock.calls.some(([raw]) => new URL(raw).pathname === history && new URL(raw).searchParams.get('cursor') === '1')).toBe(true));
  await user.click(screen.getByRole('button', { name: 'Delete note' }));
  await user.click(screen.getByRole('button', { name: 'Send to Approvals' }));
  await waitFor(() => expect(screen.getByRole('heading', { name: 'Approvals' })).toBeInTheDocument());
  const post = fetch.mock.calls.find(([, init]) => init?.method === 'POST')?.[1];
  expect(JSON.parse(String(post?.body))).toEqual({ change: 'delete', record_id: NOTE_ID, version: 2 });
  expect(fetch.mock.calls.some(([, init]) => init?.method === 'DELETE')).toBe(false);
});

it.each([['Notes', '/apps/notes'], ['the shared page', '/apps/plain']])('sends one request to Approvals in %s, also after a lost answer and Cancel', async (_where, app) => {
  let lost = true;
  const fetch = mount(`${app}/records/${NOTE_ID}`, (url) => {
    if (url.pathname.endsWith('/attachments')) return json([]);
    if (!url.pathname.endsWith('/record-requests')) return json(NOTE);
    if (lost) { lost = false; return json({ error: { code: 'internal', message: 'x' } }, 502); }
    return json({ id: 'action-example', state: 'awaiting_approval' }, 201);
  });
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: /^Delete/ }));
  await user.click(screen.getByRole('button', { name: 'Send to Approvals' }));
  expect(await screen.findByText('Could not request deletion')).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Cancel' }));
  await user.click(screen.getByRole('button', { name: /^Delete/ }));
  await user.click(screen.getByRole('button', { name: 'Send to Approvals' }));
  expect(await screen.findByRole('heading', { name: 'Approvals' })).toBeInTheDocument();
  const keys = fetch.mock.calls.filter(([, init]) => init?.method === 'POST').map(([, init]) => new Headers(init?.headers).get('Idempotency-Key'));
  expect(keys).toHaveLength(2);
  expect(keys[0]).toBeTruthy();
  expect(keys[1]).toBe(keys[0]);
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

const capturePath = '/apps/recorder/capture';
const playbackPath = '/apps/recorder/playback';
const savedFile = 'recording-00000000-0000-0000-0000-000000000001.wav';

function openedDocument(path: string) {
  const current = Object.getOwnPropertyDescriptor(window.performance, 'getEntriesByType');
  Object.defineProperty(window.performance, 'getEntriesByType', {
    value: () => [{ name: new URL(path, window.location.href).href }], configurable: true,
  });
  return () => {
    if (current) Object.defineProperty(window.performance, 'getEntriesByType', current);
    else Reflect.deleteProperty(window.performance, 'getEntriesByType');
  };
}

it('opens Recorder from the registry and makes capture a document navigation', async () => {
  mount('/built-in', () => json({ transcription_configured: false }));
  const user = userEvent.setup();
  await user.click(await screen.findByRole('link', { name: 'Recorder' }));
  const link = await screen.findByRole('link', { name: 'Open microphone capture' });
  expect(link).toHaveAttribute('href', capturePath);
  expect(link).toHaveAttribute('target', '_self'); // Shell leaves targeted links to the browser.
  expect(screen.queryByRole('button', { name: 'Start recording' })).not.toBeInTheDocument();
  const documentNavigation = vi.fn((event: MouseEvent) => {
    expect(event.defaultPrevented).toBe(false);
    event.preventDefault(); // Avoid an actual navigation in JSDOM.
  });
  document.addEventListener('click', documentNavigation, { once: true });
  await user.click(link);
  expect(documentNavigation).toHaveBeenCalledOnce();
});

it('keeps a client-side change to the capture URL behind the document link', async () => {
  const restore = openedDocument('/apps/recorder');
  try {
    mount(capturePath, () => json({ transcription_configured: false }));
    expect(await screen.findByRole('link', { name: 'Open microphone capture' })).toHaveAttribute('href', capturePath);
    expect(screen.queryByRole('button', { name: 'Start recording' })).not.toBeInTheDocument();
  } finally { restore(); }
});

it('opens the saved recording link from a Notes record as a full document', async () => {
  mount(`/apps/notes/records/${NOTE_ID}`, () => json({ ...NOTE, tags: ['recording'],
    body: `Saved without transcription.\n\n[Play recording](/apps/recorder?file=${savedFile})`,
  }));
  const link = await screen.findByRole('link', { name: 'Play recording' });
  expect(link).toHaveAttribute('href', `${playbackPath}?file=${savedFile}`);
  expect(link).toHaveAttribute('target', '_self');
});

it.each(['/apps/recorder', playbackPath])('preserves %s attachment links during a client-side transition', async (path) => {
  const restore = openedDocument('/built-in');
  try {
    const fetch = mount(`${path}?file=${savedFile}`, () => json({ transcription_configured: false }));
    const link = await screen.findByRole('link', { name: 'Open saved recording' });
    expect(link).toHaveAttribute('href', `${playbackPath}?file=${savedFile}`);
    expect(link).toHaveAttribute('target', '_self');
    expect(screen.queryByRole('button', { name: 'Load recording' })).not.toBeInTheDocument();
    expect(fetch.mock.calls.some(([url]) => new URL(url).pathname === '/v1/files/download')).toBe(false);
  } finally { restore(); }
});

it('refuses invalid filenames on the playback route', async () => {
  mount(`${playbackPath}?file=../private.txt`, () => json({ transcription_configured: false }));
  expect(await screen.findByText('This recording link is missing or invalid.')).toBeInTheDocument();
  expect(screen.queryByRole('link', { name: 'Open saved recording' })).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Start recording' })).not.toBeInTheDocument();
});

it('fetches and presents audio only after loading it in the playback document', async () => {
  const restore = openedDocument(playbackPath);
  const createObjectURL = vi.fn(() => 'blob:recording');
  class FixtureURL extends URL {
    static createObjectURL = createObjectURL;
    static revokeObjectURL = vi.fn();
  }
  vi.stubGlobal('URL', FixtureURL);
  try {
    const fetch = mount(`${playbackPath}?file=${savedFile}`, (url) => url.pathname === '/v1/files/download'
      ? new Response('audio test fixture', { headers: { 'Content-Type': 'audio/wav' } })
      : json({ transcription_configured: false }));
    const load = await screen.findByRole('button', { name: 'Load recording' });
    expect(createObjectURL).not.toHaveBeenCalled();
    await userEvent.setup().click(load);
    expect(await screen.findByLabelText('Recorded audio')).toHaveAttribute('src', 'blob:recording');
    const requested = fetch.mock.calls.map(([url]) => new URL(url, window.location.origin)).find(url => url.pathname === '/v1/files/download');
    expect(requested?.searchParams.get('root')).toBe('home:owner');
    expect(requested?.searchParams.get('path')).toBe(`/${savedFile}`);
    expect(screen.queryByRole('button', { name: 'Start recording' })).not.toBeInTheDocument();
  } finally {
    cleanup(); // Recorder releases the preview before restoring the test URL methods.
    restore();
  }
});

it('starts the microphone only after a click in the capture document', async () => {
  const restore = openedDocument(capturePath);
  const stop = vi.fn();
  const getUserMedia = vi.fn(async () => ({ getTracks: () => [{ stop }] }));
  const navigatorDescriptor = Object.getOwnPropertyDescriptor(window.navigator, 'mediaDevices');
  Object.defineProperty(window.navigator, 'mediaDevices', { value: { getUserMedia }, configurable: true });
  class Microphone {
    static isTypeSupported() { return true; }
    state = 'inactive';
    onstop?: () => void;
    constructor(public stream: MediaStream) {}
    start() { this.state = 'recording'; }
    stop() { this.state = 'inactive'; this.onstop?.(); }
  }
  vi.stubGlobal('MediaRecorder', Microphone);
  try {
    const fetch = mount(capturePath, () => json({ transcription_configured: false }));
    const user = userEvent.setup();
    const start = await screen.findByRole('button', { name: 'Start recording' });
    expect(getUserMedia).not.toHaveBeenCalled();
    await user.click(start);
    await user.click(await screen.findByRole('button', { name: 'Stop recording' }));
    expect(stop).toHaveBeenCalled();
    expect(fetch.mock.calls.some(([, options]) => options?.method === 'POST')).toBe(false);
  } finally {
    restore();
    if (navigatorDescriptor) Object.defineProperty(window.navigator, 'mediaDevices', navigatorDescriptor);
    else Reflect.deleteProperty(window.navigator, 'mediaDevices');
  }
});
