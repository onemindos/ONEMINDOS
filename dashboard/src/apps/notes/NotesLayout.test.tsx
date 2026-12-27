// SPDX-License-Identifier: Apache-2.0
// The Notes window against a small hub that keeps records and versions the way core/onemind_core/builtin_apps does.
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes, useNavigate, type NavigateFunction } from 'react-router';
import { ToastProvider } from '@onemind/ui';
import { MockApi } from '../../api/mock';
import { writeLastUse } from '../../lib/browserSession';
import { gatewayFetch } from '../../lib/gateway';
import { AppRoute } from '../../pages/AppRoute';
import { SessionProvider, useSession } from '../../session';
import { asksBeforeClose, WindowId } from '../../shell/wm/beforeClose';
import { seriousViolations } from '../../test/helpers';
import type { BuiltinRecord } from '../registry';
import { forgetOthers, keep, keptNotes, keptText } from './kept';

const RECORDS = '/v1/builtin-apps/notes/records';
const id = (n: number) => `00000000-0000-4000-8000-00000000000${n}`;
const note = (n: number, title: string, body = '', more: Partial<BuiltinRecord> = {}): BuiltinRecord => ({
  id: id(n), kind: 'note', title, body, place_id: null, node_id: null, tags: [], shared_roles: [], shared_agents: [], author: 'owner',
  version: 1, deleted: false, created_at: '2026-12-01T16:00:00Z', updated_at: '2026-12-01T16:00:00Z', ...more,
});
const json = (body: unknown, status = 200) => new Response(status === 204 ? null : JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
const refuse = (status: number, message: string) => json({ error: { code: 'conflict', message } }, status);

interface Call { method: string; path: string; search: URLSearchParams; body: Record<string, unknown> }

function hub(notes: BuiltinRecord[], also?: (call: Call) => Response | undefined) {
  const calls: Call[] = [];
  vi.stubGlobal('fetch', vi.fn(async (input: string, init?: RequestInit) => {
    const url = new URL(input, window.location.origin);
    const call: Call = { method: init?.method ?? 'GET', path: url.pathname, search: url.searchParams, body: init?.body ? JSON.parse(String(init.body)) : {} };
    calls.push(call);
    const own = also?.(call);
    if (own) return own;
    const { method, path, body } = call;
    if (path === '/v1/builtin-apps') return json([{ id: 'notes', name: 'Notes', state: 'records', route: '/apps/notes', kinds: ['note'], roles: ['owner', 'adult'] }]);
    if (path === '/v1/sites') return json([{ id: 'garden', name: 'Back garden' }]);
    if (path.endsWith('/attachments')) return json([]);
    const live = notes.filter((one) => !one.deleted);
    if (path.endsWith('/record-counts')) return json({
      all: live.length, shared_with_me: 0, deleted: notes.length - live.length, places: [],
      tags: [...new Set(live.flatMap((one) => one.tags ?? []))].map((tag) => ({ id: tag, count: live.filter((one) => one.tags?.includes(tag)).length })),
    });
    if (path.endsWith('/deleted-records')) return json(notes.filter((one) => one.deleted));
    if (path === RECORDS && method === 'POST') { notes.push(note(notes.length + 1, '', '', body)); return json(notes.at(-1), 201); }
    if (path === RECORDS) return json(live.filter((one) => `${one.title} ${one.body}`.includes(url.searchParams.get('q') ?? '')));
    const at = notes.findIndex((one) => path.startsWith(`${RECORDS}/${one.id}`));
    const now = notes[at];
    if (!now) return refuse(404, 'no such record');
    if (method === 'GET') return json(now);
    if (Number(body.version ?? url.searchParams.get('version')) !== now.version) return refuse(409, 'the record changed; read it again');
    notes[at] = { ...now, ...(method === 'PUT' ? body : {}), deleted: method === 'DELETE', version: now.version + 1 };
    return method === 'DELETE' ? json(null, 204) : json(notes[at]);
  }));
  return { notes, calls, sent: (method: string) => calls.filter((call) => call.method === method) };
}

let goTo: NavigateFunction;
function Elsewhere() { goTo = useNavigate(); return null; }
function open(route = '/apps/notes', window_?: string) {
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  return render(<MemoryRouter initialEntries={[route]}>
    <SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'), knownPrincipal: () => ({ id: 'owner', kind: 'person', role: 'owner' }) }}>
      <ToastProvider>
        <Elsewhere />
        <WindowId.Provider value={window_}>
          <Routes><Route path="/apps/:appId/*" element={<AppRoute />} /><Route path="*" element={<p>Another place</p>} /></Routes>
        </WindowId.Provider>
      </ToastProvider>
    </SessionProvider>
  </MemoryRouter>);
}
const at = (n: number) => `/apps/notes/records/${id(n)}`;
const page = () => screen.getByRole('region', { name: 'Open note' });
const question = () => screen.findByRole('dialog', { name: 'Save your changes?' });
const answer = async (user: ReturnType<typeof userEvent.setup>, name: string) => user.click(within(await question()).getByRole('button', { name }));

/** Open the first note and add a word to its title. */
async function change(user: ReturnType<typeof userEvent.setup>) {
  await user.type(await screen.findByRole('textbox', { name: 'Title' }), ' beds');
  expect(within(page()).getByText('Not saved yet')).toBeInTheDocument();
}

// A page that goes away with unsaved text leaves it in memory, also at the end of a test.
beforeEach(() => forgetOthers());
afterEach(() => vi.unstubAllGlobals());

it('writes a new note with a checklist and saves a tick at once', async () => {
  const { sent, notes } = hub([]);
  const user = userEvent.setup();
  open();
  await user.click(await screen.findByRole('button', { name: 'Write your first note' }));
  await user.type(screen.getByRole('textbox', { name: 'Title' }), 'Shopping');
  await user.click(screen.getByRole('textbox', { name: 'Text' }));
  await user.click(screen.getByRole('button', { name: 'Checklist' }));
  await user.keyboard('milk{Enter}eggs{Enter}{Enter}');
  await user.type(screen.getByRole('combobox', { name: 'Add a tag' }), 'home{Enter}');
  await user.keyboard('{Control>}{Enter}{/Control}');
  await waitFor(() => expect(notes[0]).toMatchObject({ title: 'Shopping', body: '- [ ] milk\n- [ ] eggs\n', tags: ['home'] }));
  await user.click(await screen.findByRole('checkbox', { name: 'eggs' }));
  await waitFor(() => expect(notes[0]).toMatchObject({ body: '- [ ] milk\n- [x] eggs\n', version: 2 }));
  expect(await screen.findByRole('checkbox', { name: 'eggs' })).toBeChecked();
  expect(sent('POST')).toHaveLength(1);
  expect(sent('PUT')).toHaveLength(1);
  // The line in the list has no signs in it.
  expect(await within(screen.getByRole('region', { name: 'Notes list' })).findByText('milk', { exact: false })).not.toHaveTextContent('[');
});

it('keeps what was typed when somebody saved a newer version, and writes nothing over it', async () => {
  const { notes } = hub([note(1, 'Garden')]);
  const user = userEvent.setup();
  open(at(1));
  await change(user);
  notes[0] = { ...notes[0]!, title: 'Orchard', version: 2 };
  await user.click(screen.getByRole('button', { name: 'Save note' }));
  expect(await screen.findByText('Could not save note')).toBeInTheDocument();
  expect(notes[0]!.title).toBe('Orchard');
  expect(screen.getByRole('textbox', { name: 'Title' })).toHaveValue('Garden beds');
  expect(within(page()).getByText('Not saved yet')).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Undo changes' }));
  await waitFor(() => expect(screen.getByRole('textbox', { name: 'Title' })).toHaveValue('Orchard'));
});

describe('the question before unsaved text is lost', () => {
  // Every way the address can change: a note in the list, Back in the title bar, a link in another app.
  it.each([
    ['another note in the list', (user: ReturnType<typeof userEvent.setup>) => user.click(screen.getByRole('link', { name: 'Kitchen' }))],
    ['a link from elsewhere', async () => act(() => goTo(at(2)))],
  ])('asks before %s, and "Keep writing" leaves all as it was', async (_way, go) => {
    const { sent } = hub([note(1, 'Garden'), note(2, 'Kitchen', 'Shelves')]);
    const user = userEvent.setup();
    open(at(1));
    await change(user);
    await screen.findByRole('link', { name: 'Kitchen' });
    await go(user);
    await answer(user, 'Keep writing');
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(screen.getByRole('textbox', { name: 'Title' })).toHaveValue('Garden beds');
    // The address is the open note's again, so the same way out asks again.
    await go(user);
    await answer(user, 'Do not save');
    expect(await within(page()).findByText('Shelves')).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(sent('PUT')).toHaveLength(0);
    await user.click(screen.getByRole('link', { name: 'Garden' }));
    await waitFor(() => expect(screen.getByRole('textbox', { name: 'Title' })).toHaveValue('Garden'));
  });

  it('asks on Back, saves when told to, and goes on', async () => {
    const { notes } = hub([note(1, 'Garden')]);
    const user = userEvent.setup();
    open(at(1));
    await change(user);
    act(() => goTo('/apps/notes'));
    await answer(user, 'Save note');
    expect(await screen.findByText('Choose a note to open it here.')).toBeInTheDocument();
    expect(notes[0]!.title).toBe('Garden beds');
  });

  it('stays on the note when the hub refuses to save', async () => {
    const { notes } = hub([note(1, 'Garden')]);
    const user = userEvent.setup();
    open(at(1));
    await change(user);
    notes[0] = { ...notes[0]!, version: 5 };
    act(() => goTo('/apps/notes'));
    await answer(user, 'Save note');
    expect(await screen.findByText('Could not save note')).toBeInTheDocument();
    expect(screen.getByRole('textbox', { name: 'Title' })).toHaveValue('Garden beds');
  });

  it('asks when the window is closed or the browser leaves, and lets go when nothing is unsaved', async () => {
    hub([note(1, 'Garden')]);
    const user = userEvent.setup();
    open(at(1), 'win-notes');
    const leave = () => !window.dispatchEvent(new Event('beforeunload', { cancelable: true }));
    await screen.findByRole('textbox', { name: 'Title' });
    const shut = vi.fn();
    expect(asksBeforeClose('win-notes', shut)).toBe(false);
    expect(leave()).toBe(false);
    await change(user);
    expect(leave()).toBe(true);
    act(() => { expect(asksBeforeClose('win-notes', shut)).toBe(true); });
    await answer(user, 'Keep writing');
    expect(shut).not.toHaveBeenCalled();
    act(() => { asksBeforeClose('win-notes', shut); });
    await answer(user, 'Do not save');
    expect(shut).toHaveBeenCalledOnce();
    expect(asksBeforeClose('win-notes', shut)).toBe(false); // The window's second try is not asked again.
  });

  it('keeps the text when the window goes away without asking, for this note and for a new one', async () => {
    const { notes } = hub([note(1, 'Garden')]);
    const user = userEvent.setup();
    const first = open(at(1));
    await change(user);
    first.unmount(); // Another Space, the screen lock, too many windows.
    notes[0] = { ...notes[0]!, title: 'Orchard', version: 2 };
    const second = open();
    await user.click(within((await screen.findByText(/has changes that are not saved/))).getByRole('link', { name: 'Open it' }));
    expect(await screen.findByText('Kept for you, not saved yet')).toBeInTheDocument();
    expect(screen.getByRole('textbox', { name: 'Title' })).toHaveValue('Garden beds');
    // It was written over version 1, so it does not go over version 2.
    await user.click(screen.getByRole('button', { name: 'Save note' }));
    expect(await screen.findByText('Could not save note')).toBeInTheDocument();
    expect(notes[0]!.title).toBe('Orchard');
    await user.click(screen.getByRole('button', { name: 'Undo changes' }));
    await waitFor(() => expect(screen.getByRole('textbox', { name: 'Title' })).toHaveValue('Orchard'));

    await user.click(screen.getByRole('button', { name: 'New note' }));
    await user.type(screen.getByRole('textbox', { name: 'Title' }), 'Half a thought');
    second.unmount();
    open();
    expect(await screen.findByRole('textbox', { name: 'Title' })).toHaveValue('Half a thought');
    await user.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(await screen.findByText('Choose a note to open it here.')).toBeInTheDocument();
  });
});

describe('text that waits, and who is signed in', () => {
  let session: ReturnType<typeof useSession>;
  function Gate() {
    session = useSession();
    return session.session ? <Routes><Route path="/apps/:appId/*" element={<AppRoute />} /></Routes> : <p>{session.locked ? 'Locked' : 'Signed out'}</p>;
  }
  /** As on a real hub: who is signed in is known only from the answer to /v1/me, here after the note is on the page. */
  const makeApi = (token: string) => {
    const api = new MockApi(token);
    const me = api.me.bind(api);
    return Object.assign(api, { me: async () => { await new Promise((done) => setTimeout(done, 100)); return me(); } });
  };
  const start = (token = 'owner-demo') => {
    window.sessionStorage.setItem('onemind.token', token);
    render(<MemoryRouter initialEntries={[at(1)]}>
      <SessionProvider deps={{ mock: false, makeApi, knownPrincipal: () => undefined }}><ToastProvider><Gate /></ToastProvider></SessionProvider>
    </MemoryRouter>);
  };
  afterEach(() => { vi.useRealTimers(); });
  const reloadAsks = () => !window.dispatchEvent(new Event('beforeunload', { cancelable: true }));
  const lock = () => act(() => session.lock({ boxName: 'box', waiting: 0 }));

  it('is there again after the screen lock', async () => {
    hub([note(1, 'Garden')]);
    start();
    await change(userEvent.setup());
    lock();
    expect(screen.getByText('Locked')).toBeInTheDocument();
    expect(keptText('owner', id(1))?.fields.title).toBe('Garden beds');
    await act(() => session.signIn('owner-demo'));
    expect(await screen.findByText('Kept for you, not saved yet')).toBeInTheDocument();
    expect(screen.getByRole('textbox', { name: 'Title' })).toHaveValue('Garden beds');
  });

  it('leaves the tab when the person presses Sign out, the open note and an earlier one', async () => {
    hub([note(1, 'Garden')]);
    start();
    await change(userEvent.setup());
    const fields = { kind: 'note', title: 'Kitchen', body: '', node_id: null, place_id: null, tags: [], shared_roles: [], shared_agents: [] };
    keep('owner', { fields, record: note(2, 'Kitchen') });
    keep('owner', { fields });
    expect(reloadAsks()).toBe(true);
    act(() => session.leave());
    expect(screen.getByText('Signed out')).toBeInTheDocument();
    expect([keptNotes('owner'), keptText('owner')]).toEqual([[], undefined]);
    expect(reloadAsks()).toBe(false);
  });

  /** The hub answers a poll with 401 while the title is changed. */
  const runOut = async () => {
    let over = false;
    hub([note(1, 'Garden')], () => (over ? json({ error: { code: 'unauthenticated', message: 'sign in again' } }, 401) : undefined));
    vi.useFakeTimers({ shouldAdvanceTime: true });
    start();
    await change(userEvent.setup({ advanceTimers: vi.advanceTimersByTime }));
    over = true;
    await act(() => vi.advanceTimersByTimeAsync(60_000)); // Past the next poll.
    expect(screen.getByText('Signed out')).toBeInTheDocument();
    over = false;
    expect(reloadAsks()).toBe(true);
  };

  it('is there again when the sign-in ran out and the same person signs in', async () => {
    await runOut();
    await act(() => session.signIn('owner-demo'));
    expect(await screen.findByText('Kept for you, not saved yet')).toBeInTheDocument();
    expect(screen.getByRole('textbox', { name: 'Title' })).toHaveValue('Garden beds');
  });

  it('leaves the tab when the sign-in ran out and somebody else signs in', async () => {
    await runOut();
    await act(() => session.signIn('adult-demo'));
    await waitFor(() => expect(keptNotes('owner')).toEqual([]));
    expect(reloadAsks()).toBe(false);
  });

  it('leaves the tab when somebody else signs in at the lock', async () => {
    hub([note(1, 'Garden')]);
    start();
    await change(userEvent.setup());
    lock();
    expect(keptNotes('owner')).toHaveLength(1);
    await act(() => session.signIn('adult-demo'));
    await waitFor(() => expect(keptNotes('owner')).toEqual([]));
  });
});

describe('text that waits, and a second tab of the same browser', () => {
  const RECORD = 'onemind.sign-in';
  let session: ReturnType<typeof useSession>;
  let who = 'owner-demo'; // whom the hub names for this browser's cookie
  function Gate() {
    session = useSession();
    return session.session ? (
      <div style={{ display: session.waiting ? 'none' : 'contents' }}>
        <Routes key={session.session.key /* as App.tsx: another sign-in starts afresh */}>
          <Route path="/apps/:appId/*" element={<AppRoute />} />
        </Routes>
      </div>
    ) : <p>{session.locked ? 'Locked' : session.waiting ? 'Asking' : 'Signed out'}</p>;
  }
  const tab = async () => {
    const view = render(<MemoryRouter initialEntries={[at(1)]}>
      <SessionProvider deps={{ mock: false, makeApi: () => new MockApi(who) }}><ToastProvider><Gate /></ToastProvider></SessionProvider>
    </MemoryRouter>);
    await screen.findByRole('textbox', { name: 'Title' });
    return view;
  };
  const clean = () => {
    forgetOthers();
    localStorage.clear();
    sessionStorage.clear();
    document.cookie = 'onemind_csrf=; path=/; max-age=0';
  };
  const signedInBrowser = () => {
    clean();
    who = 'owner-demo';
    document.cookie = 'onemind_csrf=one; path=/';
    writeLastUse(Date.now());
  };
  beforeEach(() => hub([note(1, 'Garden')]));
  afterEach(clean);

  /** Everything tab A really writes for the other tabs while the person does this there. Tab A is gone before tab B
   *  starts: both would share this test's memory, and what A forgets would then look forgotten in B. */
  async function writtenByTabA(act_: () => void | Promise<void>): Promise<string[]> {
    signedInBrowser();
    const a = await tab();
    const write = vi.spyOn(Storage.prototype, 'setItem');
    await act(async () => { await act_(); });
    await waitFor(() => expect(JSON.parse(localStorage.getItem(RECORD)!)).toMatchObject({ told: true }));
    const written = write.mock.calls.filter(([key]) => key === RECORD).map(([, value]) => value);
    write.mockRestore();
    a.unmount();
    return written;
  }
  const lock = () => session.lock({ boxName: 'box', waiting: 0 });
  const heardInTabB = (values: string[]) => act(async () => {
    for (const value of values) {
      localStorage.setItem(RECORD, value);
      window.dispatchEvent(new StorageEvent('storage', { key: RECORD, newValue: value }));
    }
  });
  const signsInAgainInTabA = async (token: string) => {
    who = token;
    writeLastUse(Date.now());
    await heardInTabB([JSON.stringify({ state: 'in', at: Date.now() })]);
    await waitFor(() => expect(session.session).not.toBeNull());
  };
  /** Tab B: the note is open with a change that was not saved, and another text waits from before. */
  const tabB = async () => {
    signedInBrowser();
    await tab();
    await change(userEvent.setup());
    keep('owner', { fields: { kind: 'note', title: 'Kitchen', body: '', node_id: null, place_id: null, tags: [], shared_roles: [], shared_agents: [] } });
  };
  const waiting = () => [keptText('owner', id(1))?.fields.title, keptText('owner')?.fields.title];

  it.each([
    ['on the page', () => session.leave()],
    ['on the lock screen', async () => { await act(async () => lock()); session.leave(); }],
  ] as const)('Sign out %s of tab A clears tab B, also for the same person who comes back', async (_, press) => {
    const written = await writtenByTabA(press);
    expect(written.map((value) => Object.keys(JSON.parse(value) as object).filter((key) => !['state', 'at', 'told', 'summary'].includes(key))).at(-1)).toEqual(['left']);
    await tabB();
    await heardInTabB(written);
    expect(screen.getByText('Signed out')).toBeInTheDocument();
    expect(waiting()).toEqual([undefined, undefined]);
    expect(window.dispatchEvent(new Event('beforeunload', { cancelable: true }))).toBe(true);
    await signsInAgainInTabA('owner-demo');
    expect(await screen.findByRole('textbox', { name: 'Title' })).toHaveValue('Garden');
    expect(screen.queryByText('Kept for you, not saved yet')).toBeNull();
  });

  it('clears tab B also when it hears the sign-out and the next sign-in in one go', async () => {
    const written = await writtenByTabA(() => session.leave());
    await tabB();
    await heardInTabB([...written, JSON.stringify({ state: 'in', at: Date.now() })]);
    expect(await screen.findByRole('textbox', { name: 'Title' })).toHaveValue('Garden');
    expect(waiting()).toEqual([undefined, undefined]);
  });

  it('keeps the actual unsaved Notes editor mounted when this person returns from the box lock', async () => {
    const backend = hub([note(1, 'Garden')], ({ path }) => path === '/v1/lock-probe'
      ? json({ code: 'unauthenticated', reason: 'screen_locked', message: 'Screen locked' }, 401)
      : undefined);
    signedInBrowser();
    await tab();
    const user = userEvent.setup();
    const draft = 'A new sentence remains unsaved.';
    const editor = screen.getByRole('textbox', { name: 'Text' });
    await user.type(editor, draft);
    expect(backend.notes[0]?.body).toBe('');
    const key = session.session?.key;

    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      await act(async () => { await gatewayFetch('/v1/lock-probe'); });
      expect(session.waiting).toBe('screen_locked');
      expect(editor).not.toBeVisible();
      expect(editor).toHaveValue(draft);
      await act(() => vi.advanceTimersByTimeAsync(3_000));
      expect(session.waiting).toBeNull();
      expect(session.session?.key).toBe(key);
      expect(screen.getByRole('textbox', { name: 'Text' })).toBe(editor);
      expect(editor).toHaveValue(draft);
      expect(backend.notes[0]?.body).toBe('');
    } finally {
      vi.useRealTimers();
    }
    await user.click(screen.getByRole('button', { name: 'Save note' }));
    await waitFor(() => expect(backend.notes[0]?.body).toBe(draft));
  });

  const ends = [
    ['the page\'s lock', lock, 'Locked'],
    ['a sign-in that ran out', () => session.signOut(), 'Signed out'],
    ['Sign in again behind a lock', () => session.leaveLock(), 'Signed out'],
  ] as const;
  it.each(ends)('%s in tab A keeps the text in tab B for the same person', async (_, end, shows) => {
    const written = await writtenByTabA(end);
    expect(written.join()).not.toContain('left');
    await tabB();
    await heardInTabB(written);
    expect(screen.getByText(shows)).toBeInTheDocument();
    expect(waiting()).toEqual(['Garden beds', 'Kitchen']);
    await signsInAgainInTabA('owner-demo');
    expect(await screen.findByText('Kept for you, not saved yet')).toBeInTheDocument();
    expect(screen.getByRole('textbox', { name: 'Title' })).toHaveValue('Garden beds');
  });

  it.each(ends)('after %s in tab A somebody else never sees the text in tab B', async (_, end) => {
    const written = await writtenByTabA(end);
    await tabB();
    await heardInTabB(written);
    let seen = false;
    const watch = new MutationObserver(() => { seen ||= /beds|Kitchen|Kept for you/.test(document.body.innerHTML) || [...document.querySelectorAll('input')].some((one) => one.value.includes('beds')); });
    watch.observe(document.body, { childList: true, subtree: true, attributes: true, characterData: true });
    await signsInAgainInTabA('adult-demo');
    expect(await screen.findByText('Garden', { selector: 'h1, h2, h3, h4' })).toBeInTheDocument();
    watch.disconnect();
    expect(seen).toBe(false);
    await waitFor(() => expect(waiting()).toEqual([undefined, undefined]));
  });
});

describe('a note with Windows line ends', () => {
  const place = async (user: ReturnType<typeof userEvent.setup>, word: string, offset: number) => {
    await user.click(await screen.findByRole('button', { name: 'Write' }));
    expect(within(page()).queryByText('Not saved yet')).toBeNull();
    const area = screen.getByRole<HTMLTextAreaElement>('textbox', { name: 'Text' });
    const cursor = area.value.indexOf(word) + offset;
    act(() => { area.focus(); area.setSelectionRange(cursor, cursor); });
  };

  it('gets a heading on the line with the cursor', async () => {
    const { notes } = hub([note(1, 'Win', 'one\r\ntwo\r\nthree\r\nfour')]);
    const user = userEvent.setup();
    open(at(1));
    await place(user, 'three', 1);
    await user.click(screen.getByRole('button', { name: 'Heading' }));
    await user.click(screen.getByRole('button', { name: 'Save note' }));
    await waitFor(() => expect(notes[0]!.body).toBe('one\ntwo\n## three\nfour'));
  });

  it('goes on with a list on Enter', async () => {
    const { notes } = hub([note(1, 'Win', '- one\r\n- two\r\n- three\r\n- four')]);
    const user = userEvent.setup();
    open(at(1));
    await place(user, 'three', 5);
    await user.keyboard('{Enter}new');
    await user.click(screen.getByRole('button', { name: 'Save note' }));
    await waitFor(() => expect(notes[0]!.body).toBe('- one\n- two\n- three\n- new\n- four'));
  });
});

it('goes from the title to the text on Enter, in a new note and in one that is being read', async () => {
  const { notes, sent } = hub([note(1, 'Garden', 'moss')]);
  const user = userEvent.setup();
  open();
  await user.click(await screen.findByRole('button', { name: 'New note' }));
  await user.keyboard('Plan{Enter}fern');
  expect(screen.getByRole('textbox', { name: 'Text' })).toHaveValue('fern');
  expect(sent('POST')).toHaveLength(0);
  await user.keyboard('{Control>}{Enter}{/Control}');
  await waitFor(() => expect(notes[1]).toMatchObject({ title: 'Plan', body: 'fern' }));
  act(() => goTo(at(1)));
  await waitFor(() => expect(screen.getByRole('textbox', { name: 'Title' })).toHaveValue('Garden'));
  await user.type(screen.getByRole('textbox', { name: 'Title' }), '{Enter} and fern');
  expect(screen.getByRole('textbox', { name: 'Text' })).toHaveValue('moss and fern');
});

it('keeps place, device, tags and sharing when the title is saved', async () => {
  const more: Partial<BuiltinRecord> = { place_id: 'garden', node_id: 'n1', tags: ['spring'], shared_roles: ['adult'], shared_agents: ['helper'] };
  const { notes } = hub([note(1, 'Garden', 'x', more)]);
  const user = userEvent.setup();
  open(at(1));
  await change(user);
  await user.click(screen.getByRole('button', { name: 'Save note' }));
  await waitFor(() => expect(notes[0]).toMatchObject({ ...more, kind: 'note', title: 'Garden beds', body: 'x' }));
});

it('only shows a note that somebody else wrote', async () => {
  const { sent } = hub([note(1, 'From Sam', '- [ ] milk', { author: 'sam', shared_roles: ['owner'] })]);
  const user = userEvent.setup();
  open(at(1));
  const box = await screen.findByRole('checkbox', { name: 'milk' });
  expect(box).toBeDisabled();
  await user.click(box);
  await user.click(within(page()).getByText('milk'));
  for (const name of ['Write', 'Save note', 'Delete note', 'Sharing and device', 'Add a file']) expect(screen.queryByRole('button', { name })).toBeNull();
  for (const name of ['Title', 'Text']) expect(screen.queryByRole('textbox', { name })).toBeNull();
  expect(sent('PUT')).toHaveLength(0);
});

it('leaves a tick for "Save note" while other changes are open', async () => {
  const { notes, sent } = hub([note(1, 'Garden', '- [ ] milk')]);
  const user = userEvent.setup();
  open(at(1));
  await change(user);
  await user.click(screen.getByRole('checkbox', { name: 'milk' }));
  expect(await screen.findByRole('checkbox', { name: 'milk' })).toBeChecked();
  expect(within(page()).getByText('Not saved yet')).toBeInTheDocument();
  expect(sent('PUT')).toHaveLength(0);
  await user.click(screen.getByRole('button', { name: 'Save note' }));
  await waitFor(() => expect(notes[0]).toMatchObject({ title: 'Garden beds', body: '- [x] milk', version: 2 }));
});

it('takes no tag, place or sharing while a new note is being made', async () => {
  const { notes } = hub([]);
  const user = userEvent.setup();
  open();
  await user.click(await screen.findByRole('button', { name: 'New note' }));
  await user.keyboard('Plan');
  await user.click(screen.getByRole('button', { name: 'Sharing and device' }));
  const answer = globalThis.fetch;
  let go = () => {};
  const held = new Promise<void>((done) => { go = done; });
  vi.stubGlobal('fetch', async (input: string, init?: RequestInit) => {
    if (init?.method === 'POST') await held;
    return answer(input, init);
  });
  const fields = () => [screen.getByRole('combobox', { name: 'Add a tag' }), screen.getByRole('combobox', { name: 'Place' }), screen.getByRole('checkbox', { name: 'adult' }), screen.getByRole('textbox', { name: 'Device' })];
  for (const field of fields()) expect(field).toBeEnabled();
  await user.click(screen.getByRole('button', { name: 'Save note' }));
  for (const field of fields()) expect(field).toBeDisabled();
  go();
  await waitFor(() => expect(notes).toHaveLength(1));
  expect(await screen.findByRole('form', { name: 'Note' })).toBeInTheDocument();
  expect(screen.getByRole('combobox', { name: 'Add a tag' })).toBeEnabled();
});

it('changes several notes at once and says which one the hub refused', async () => {
  const { notes, sent } = hub([note(1, 'Garden'), note(2, 'Kitchen'), note(3, 'From Sam', '', { author: 'sam', shared_roles: ['owner'] })], ({ path }) => {
    if (!path.endsWith('/record-changes')) return undefined;
    notes[0] = { ...notes[0]!, tags: ['spring'], version: 2 };
    return json([{ record_id: id(1), ok: true, record: notes[0] }, { record_id: id(2), ok: false, error: 'conflict', message: 'the record changed; read it again' }]);
  });
  const user = userEvent.setup();
  open();
  await user.click(await screen.findByRole('button', { name: 'Choose several notes' }));
  await user.click(await screen.findByRole('checkbox', { name: 'Choose Garden' }));
  await user.click(screen.getByRole('checkbox', { name: 'Choose Kitchen' }));
  expect(screen.getByRole('checkbox', { name: 'Choose From Sam' })).toBeDisabled();
  await user.type(screen.getByRole('textbox', { name: 'Tag for the chosen notes' }), 'spring');
  await user.click(screen.getByRole('button', { name: 'Add tag' }));
  expect(await screen.findByText('1 of 2 notes have the tag “spring”. 1 refused: the record changed; read it again.')).toBeInTheDocument();
  expect(sent('POST')[0]!.body).toEqual({ changes: [1, 2].map((n) => ({ change: 'add_tag', record_id: id(n), version: 1, tag: 'spring' })) });
  // The refused one stays chosen, the tag is there to look at.
  expect(screen.getByRole('checkbox', { name: 'Choose Kitchen' })).toBeChecked();
  expect(screen.getByRole('checkbox', { name: 'Choose Garden' })).not.toBeChecked();
  expect(await screen.findByRole('button', { name: 'spring 1' })).toBeInTheDocument();
});

it('works with the keyboard alone: search, the list, a new note, the question', async () => {
  hub([note(1, 'Garden'), note(2, 'Kitchen')]);
  const user = userEvent.setup();
  open();
  const first = await screen.findByRole('link', { name: 'Garden' });
  first.focus();
  await user.keyboard('{ArrowDown}');
  expect(screen.getByRole('link', { name: 'Kitchen' })).toHaveFocus();
  await user.keyboard('f');
  expect(screen.getByRole('searchbox', { name: 'Search notes' })).toHaveFocus();
  await user.keyboard('n'); // Typing: no new note.
  expect(screen.queryByRole('textbox', { name: 'Title' })).toBeNull();
  await user.clear(screen.getByRole('searchbox'));
  act(() => screen.getByRole('link', { name: 'Kitchen' }).focus());
  await user.keyboard('n');
  expect(screen.getByRole('textbox', { name: 'Title' })).toHaveFocus();
  await user.keyboard('Plan');
  act(() => goTo(at(1)));
  expect((await question()).contains(document.activeElement)).toBe(true);
  await user.keyboard('{Escape}'); // Escape keeps writing.
  expect(screen.getByRole('textbox', { name: 'Title' })).toHaveValue('Plan');
});

it('asks for the places again when one answer is lost, without a word about it', async () => {
  let lost = 0;
  hub([note(1, 'Garden', '', { place_id: 'garden' })], ({ path }) => (path === '/v1/sites' && lost++ === 0 ? json({ error: { code: 'internal', message: 'x' } }, 502) : undefined));
  open(at(1));
  expect(await screen.findByRole('option', { name: 'Back garden' })).toBeInTheDocument();
  expect(screen.queryByText(/Could not load places/)).toBeNull();
  expect(lost).toBe(2);
});

it('hands over dropped and pasted files, but not the picture that comes along with copied text', async () => {
  const { sent } = hub([note(1, 'Garden')], ({ method, path, body }) => (method === 'POST' && path.endsWith('/attachments') ? json({ id: id(9), name: body.name, size: 3 }, 201) : undefined));
  open(at(1));
  const title = await screen.findByRole('textbox', { name: 'Title' });
  await screen.findByRole('button', { name: 'Add a file' });
  const files = [new File(['one'], 'Shot 1.02\u202fAM.png', { type: 'image/png' })];
  fireEvent.paste(title, { clipboardData: { files, types: ['text/plain', 'text/html', 'Files'] } });
  fireEvent.drop(title, { dataTransfer: { files, types: ['Files'] } });
  await waitFor(() => expect(sent('POST')).toHaveLength(1));
  fireEvent.paste(title, { clipboardData: { files, types: ['Files'] } });
  await waitFor(() => expect(sent('POST')).toHaveLength(2));
  expect(sent('POST')[0]!.body).toEqual({ name: 'Shot 1.02\u202fAM.png', content_b64: 'b25l' });
});

it('has no serious accessibility finding, open note and question included', async () => {
  hub([note(1, 'Garden', '- [ ] milk\n- [x] eggs', { tags: ['spring'], place_id: 'garden' }), note(2, 'Kitchen')]);
  const user = userEvent.setup();
  open(at(1));
  await screen.findByRole('checkbox', { name: 'milk' });
  await user.click(screen.getByRole('button', { name: 'Sharing and device' }));
  await user.click(screen.getByRole('button', { name: 'Choose several notes' }));
  expect(await seriousViolations()).toEqual([]);
  await change(user);
  act(() => goTo('/apps/notes'));
  await question();
  expect(await seriousViolations()).toEqual([]);
  await answer(user, 'Do not save');
});
