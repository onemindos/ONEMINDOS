// SPDX-License-Identifier: Apache-2.0
// The built-in apps that used to share one generic editor each have their own list, empty state and fields.
import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes, useLocation, useNavigationType, type Location } from 'react-router';
import { ToastProvider } from '@onemind/ui';
import { encodeContactBody, encodeWellnessBody, parseWellnessDay } from '@onemind/sdk';
import { MockApi } from '../api/mock';
import { AppRoute } from '../pages/AppRoute';
import { SessionProvider } from '../session';
import type { BuiltinApp, BuiltinRecord } from './registry';
import { EMPTY_BOARD } from './boards/scene';
import { LegacySaved } from '../pages/legacy/LegacySaved';
import { Legacy } from '../pages/Legacy';

const APPS: Record<string, { name: string; kinds: string[]; empty: string; first?: string }> = {
  notes: { name: 'Notes', kinds: ['note'], empty: 'No notes yet', first: 'Write your first note' },
  contacts: { name: 'Contacts', kinds: ['contact'], empty: 'No contacts yet', first: 'Add your first contact' },
  boards: { name: 'Boards', kinds: ['board'], empty: 'No boards yet', first: 'Start your first board' },
  calendar: { name: 'Calendar', kinds: ['event'], empty: 'No events yet', first: 'Add your first event' },
  wellness: { name: 'Wellness', kinds: ['daily'], empty: 'No daily records yet', first: 'Log your first day' },
  mail: { name: 'Mail', kinds: ['message'], empty: 'Your inbox is empty' },
};
const registry = [...Object.entries(APPS), ['legacy', { name: 'Legacy', kinds: ['conversation'] }] as const].map(([id, a]) => ({
  id, name: a.name, state: 'records', route: `/apps/${id}`, kinds: a.kinds, roles: ['owner', 'adult'],
})) as BuiltinApp[];

function record(over: Partial<BuiltinRecord>): BuiltinRecord {
  return {
    id: '00000000-0000-4000-8000-000000000001', kind: 'note', title: 'Item', body: '', place_id: null, node_id: null,
    tags: [], shared_roles: [], shared_agents: [], author: 'owner', version: 1, deleted: false,
    created_at: '2026-12-01T16:00:00Z', updated_at: '2026-12-01T16:00:00Z', ...over,
  } as BuiltinRecord;
}
const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } });

function mount(app: string, rows: BuiltinRecord[]) {
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  vi.stubGlobal('fetch', vi.fn(async (input: string) => {
    const url = new URL(input, window.location.origin);
    if (url.pathname === '/v1/builtin-apps') return json(registry);
    if (url.pathname.endsWith('/records')) return json(rows);
    if (url.pathname.endsWith('/record-counts')) return json({ all: rows.length, shared_with_me: 0, deleted: 0, tags: [], places: [] });
    if (url.pathname === '/v1/mail/accounts') return json([]);
    if (url.pathname === '/v1/agents') return json([]);
    return json([]);
  }));
  render(<MemoryRouter initialEntries={[`/apps/${app}`]}>
    <SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'), knownPrincipal: () => ({ id: 'owner', kind: 'person', role: 'owner' }) }}>
      <ToastProvider><Routes><Route path="/apps/:appId/*" element={<AppRoute />} /></Routes></ToastProvider>
    </SessionProvider>
  </MemoryRouter>);
}

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it.each(Object.entries(APPS))('%s says why it is empty and offers a first action', async (id, app) => {
  mount(id, []);
  expect(await screen.findByText(app.empty)).toBeInTheDocument();
  if (app.first) {
    await userEvent.setup().click(screen.getByRole('button', { name: app.first }));
    // The editor opens without internal IDs on show.
    expect(screen.queryByLabelText(/Place ID|Node ID|Kind/)).toBeNull();
  } else {
    expect(screen.queryByRole('button', { name: /^New / })).toBeNull();
  }
});

it('keeps place, tags and sharing under Advanced in the editor', async () => {
  mount('contacts', []);
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Add your first contact' }));
  const advanced = screen.getByText('Advanced: place, tags and sharing').closest('details')!;
  expect(advanced.open).toBe(false);
  expect(within(advanced).getByLabelText('Share with AI agents (agent IDs, comma separated)')).toBeInTheDocument();
  expect(screen.getByLabelText('Phone')).toBeInTheDocument();
});

it('shows a plain subtitle and a date on each row', async () => {
  const wellness = encodeWellnessBody(parseWellnessDay({ date: '2026-12-01', sleep_minutes: 450, steps: 8000, notes: '' }));
  const cases: [string, BuiltinRecord, string, string?][] = [
    ['notes', record({ title: 'Garden', body: '# Plan\nPlant **beans**' }), 'Plan', '12/1/26'], // Notes has a narrow column.
    ['contacts', record({ kind: 'contact', title: 'Ana', body: encodeContactBody({ phone: '555 0100', email: 'ana@example.org', address: '', notes: '' }) }), '555 0100 · ana@example.org'],
    ['boards', record({ kind: 'board', title: 'Roof', body: EMPTY_BOARD }), 'Empty board'],
    ['wellness', record({ kind: 'daily', title: '2026-12-01', body: wellness }), 'Sleep 7 h 30 min · 8,000 steps'],
    ['mail', record({ kind: 'message', title: 'Hello', body: 'Dinner at seven?' }), 'Dinner at seven?'],
  ];
  for (const [id, row, subtitle, date = 'Dec 1, 2026'] of cases) {
    mount(id, [row]);
    expect(await screen.findByRole('link', { name: row.title })).toBeInTheDocument();
    expect(screen.getByText(subtitle)).toBeInTheDocument();
    expect(screen.getByText(date)).toBeInTheDocument();
    cleanup();
  }
});

it('contact page offers Call and Email links for a real number and address', async () => {
  const row = record({ kind: 'contact', title: 'Ana', body: encodeContactBody({ phone: '+1 555 0100', email: 'ana@example.org', address: '', notes: '' }) });
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  vi.stubGlobal('fetch', vi.fn(async (input: string) => {
    const url = new URL(input, window.location.origin);
    if (url.pathname === '/v1/builtin-apps') return json(registry);
    if (url.pathname.endsWith(`/records/${row.id}`)) return json(row);
    return json([]);
  }));
  render(<MemoryRouter initialEntries={[`/apps/contacts/records/${row.id}`]}>
    <SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'), knownPrincipal: () => ({ id: 'owner', kind: 'person', role: 'owner' }) }}>
      <ToastProvider><Routes><Route path="/apps/:appId/*" element={<AppRoute />} /></Routes></ToastProvider>
    </SessionProvider>
  </MemoryRouter>);
  expect(await screen.findByRole('link', { name: 'Call' })).toHaveAttribute('href', 'tel:+15550100');
  expect(screen.getByRole('link', { name: 'Email' })).toHaveAttribute('href', 'mailto:ana%40example.org');
});

it('Legacy keeps its saved conversations in the Saved tab, with a plain first action and a preview', async () => {
  for (const rows of [[], [record({ kind: 'conversation', title: 'Planning', body: 'We agreed on the shed.' })]]) {
    window.sessionStorage.setItem('onemind.token', 'owner-demo');
    vi.stubGlobal('fetch', vi.fn(async (input: string) => {
      const url = new URL(input, window.location.origin);
      if (url.pathname === '/v1/builtin-apps') return json(registry);
      return json(rows);
    }));
    render(<MemoryRouter>
      <SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'), knownPrincipal: () => ({ id: 'owner', kind: 'person', role: 'owner' }) }}>
        <ToastProvider><LegacySaved /></ToastProvider>
      </SessionProvider>
    </MemoryRouter>);
    if (rows.length) {
      expect(await screen.findByRole('link', { name: 'Planning' })).toBeInTheDocument();
      expect(screen.getByText('We agreed on the shed.')).toBeInTheDocument();
    } else {
      expect(await screen.findByText('No saved conversations yet')).toBeInTheDocument();
      expect(screen.getByRole('button', { name: 'Save your first conversation' })).toBeInTheDocument();
    }
    cleanup();
  }
});

it('opens a saved Legacy transcript and sends a follow-up in the same conversation and place', async () => {
  const row = record({ kind: 'conversation', title: 'Planning', place_id: 'yard', tags: ['legacy-chat'],
    body: JSON.stringify({ turns: [{ key: 'original', input: { prompt: 'Plan the shed' }, answer: '**Start here**',
      sources: ['notes'], approvals: [{ action_id: 'action-fixture' }] }] }) });
  const requests: unknown[] = [];
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  vi.stubGlobal('fetch', vi.fn(async (input: string, init?: RequestInit) => {
    const { pathname } = new URL(input, window.location.origin);
    if (pathname === '/v1/builtin-apps') return json(registry);
    if (pathname === '/v1/builtin-apps/legacy/records') return json([row]);
    if (pathname === `/v1/builtin-apps/legacy/records/${row.id}`) return json(row);
    if (pathname === '/v1/agents/discovered') return json({ connection: 'live', agents: [] });
    if (pathname === '/v1/legacy/turns') {
      requests.push(JSON.parse(String(init?.body)));
      return new Response(`{"type":"text","text":"Next step"}\n{"type":"done","conversation_id":"${row.id}"}\n`, {
        headers: { 'Content-Type': 'application/x-ndjson' },
      });
    }
    return json([]);
  }));
  const user = userEvent.setup();
  render(<MemoryRouter initialEntries={['/legacy']}>
    <SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'), knownPrincipal: () => ({ id: 'owner', kind: 'person', role: 'owner' }) }}>
      <ToastProvider><Routes>
        <Route path="/legacy" element={<Legacy />} />
        <Route path="/apps/legacy" element={<Legacy />} />
        <Route path="/apps/:appId/*" element={<AppRoute />} />
      </Routes></ToastProvider>
    </SessionProvider>
  </MemoryRouter>);
  await user.click(await screen.findByRole('tab', { name: 'Saved' }));
  await user.click(await screen.findByRole('link', { name: 'Planning' }));
  await user.click(await screen.findByRole('link', { name: 'Open in chat' }));
  expect(await screen.findByText('Start here')).toBeVisible();
  expect(screen.getByRole('complementary', { name: 'Chat context' })).toBeVisible();
  expect(screen.getByText('Plan the shed')).toBeVisible();
  expect(screen.getByRole('link', { name: 'Review approval action-fixture' })).toBeVisible();
  await user.type(screen.getByRole('textbox', { name: 'Message Legacy' }), 'And then?');
  await user.click(screen.getByRole('button', { name: 'Send' }));
  expect(await screen.findByText('Next step')).toBeVisible();
  expect(requests).toEqual([expect.objectContaining({ conversation_id: row.id, place_id: 'yard', prompt: 'And then?' })]);
});

it('opens the linked Legacy chat after a reload and sends the next turn there', async () => {
  const firstTurns = Array.from({ length: 5 }, (_, index) => ({
    key: `turn-${index + 1}`, input: { prompt: `Question ${index + 1}` }, answer: `Answer ${index + 1}`,
  }));
  const earlier = record({ kind: 'conversation', tags: ['legacy-chat'], body: JSON.stringify({ turns: firstTurns }) });
  const linked = record({ id: '00000000-0000-4000-8000-000000000002', kind: 'conversation', tags: ['legacy-chat'],
    body: JSON.stringify({ carried: { from: earlier.id }, turns: [
      { key: 'turn-6', input: { prompt: 'Question 6' }, answer: 'Answer 6' },
    ] }) });
  const requests: unknown[] = [];
  vi.stubGlobal('fetch', vi.fn(async (input: string, init?: RequestInit) => {
    const { pathname } = new URL(input, window.location.origin);
    if (pathname === `/v1/builtin-apps/legacy/records/${earlier.id}`) return json(earlier);
    if (pathname === `/v1/builtin-apps/legacy/records/${linked.id}`) return json(linked);
    if (pathname === '/v1/agents/discovered') return json({ connection: 'live', agents: [] });
    if (pathname === '/v1/legacy/turns') {
      requests.push(JSON.parse(String(init?.body)));
      return new Response(`{"type":"text","text":"Answer ${5 + requests.length}"}\n{"type":"done","conversation_id":"${linked.id}"}\n`, {
        headers: { 'Content-Type': 'application/x-ndjson' },
      });
    }
    return json([]);
  }));
  const route: { location?: Location; action?: string } = {};
  function TrackedLegacy() {
    route.location = useLocation();
    route.action = useNavigationType();
    return <Legacy />;
  }

  function open(entry: string | Location) {
    window.sessionStorage.setItem('onemind.token', 'owner-demo');
    return render(<MemoryRouter initialEntries={[entry]}>
      <SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'),
        knownPrincipal: () => ({ id: 'owner', kind: 'person', role: 'owner' }) }}>
        <Routes><Route path="/legacy" element={<TrackedLegacy />} /></Routes>
      </SessionProvider>
    </MemoryRouter>);
  }

  const user = userEvent.setup();
  const { unmount } = open(`/legacy?conversation=${earlier.id}`);
  expect(await screen.findByText('Answer 5')).toBeVisible();
  await user.type(screen.getByRole('textbox', { name: 'Message Legacy' }), 'Question 6');
  await user.click(screen.getByRole('button', { name: 'Send' }));
  expect(await screen.findByText('Answer 6')).toBeVisible();
  await waitFor(() => expect(route.location?.search).toBe(`?conversation=${linked.id}`));
  expect(route.action).toBe('REPLACE');
  expect(screen.getByText('Answer 5')).toBeVisible();
  expect(requests[0]).toMatchObject({ continue_from: earlier.id, prompt: 'Question 6' });

  const reloaded = route.location!;
  unmount();
  open(reloaded);
  expect(await screen.findByText('Answer 6')).toBeVisible();
  await user.type(screen.getByRole('textbox', { name: 'Message Legacy' }), 'Question 7');
  await user.click(screen.getByRole('button', { name: 'Send' }));
  expect(await screen.findByText('Answer 7')).toBeVisible();
  expect(requests[1]).toMatchObject({ conversation_id: linked.id, prompt: 'Question 7' });
});
