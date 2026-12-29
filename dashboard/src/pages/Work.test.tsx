// SPDX-License-Identifier: Apache-2.0
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../App';
import { DEMO_TOKENS } from '../api/fixtures';
import { MockApi } from '../api/mock';
import { SessionProvider } from '../session';
import { withClassicDesktop } from '../test/spacesHub';

const task = (id: string, title: string, extra: Record<string, unknown> = {}) => ({
  id, project_id: 'prj_1', revision: 3, title, body: '', status: 'todo', priority: 4, labels: [], assignee: null,
  due_at: null, section_id: null, repeat: null, dependencies: [], updated_at: '2026-11-25T15:00:00Z', ...extra,
});
const json = (value: unknown, code = 200) => new Response(JSON.stringify(value), { status: code, headers: { 'content-type': 'application/json' } });

function mount(route: (method: string, path: string, query: string, body: unknown, headers: Headers) => Response) {
  const fetch = vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    const u = new URL(String(url));
    return route(init?.method ?? 'GET', u.pathname, u.search, init?.body ? JSON.parse(String(init.body)) : undefined, new Headers(init?.headers));
  });
  vi.stubGlobal('fetch', withClassicDesktop(fetch));
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  render(<MemoryRouter initialEntries={['/work']}><SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'), knownPrincipal: () => DEMO_TOKENS['owner-demo'] }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return fetch;
}
afterEach(() => vi.unstubAllGlobals());

it('shows Today first, switches to Upcoming and Inbox, and says so when a view is empty', async () => {
  const asked: string[] = [];
  mount((_method, path, query) => {
    if (path === '/v1/work/tasks') {
      const view = new URLSearchParams(query).get('view') ?? '';
      asked.push(`?view=${view}`);
      expect(new URLSearchParams(query).get('tz')).toBe(Intl.DateTimeFormat().resolvedOptions().timeZone);
      return json(view === 'today' ? [task('tsk_1', 'Pay rent', { priority: 1, labels: ['bills'], due_at: '2026-11-25T22:00:00Z' })] : []);
    }
    return json({});
  });
  const user = userEvent.setup();
  expect(await screen.findByText('Pay rent')).toBeInTheDocument();
  expect(screen.getByText(/p1/)).toBeInTheDocument();
  expect(screen.getByText(/@bills/)).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Upcoming' }));
  expect(await screen.findByText('Nothing coming up.')).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Inbox' }));
  expect(await screen.findByText('Your Inbox is empty.')).toBeInTheDocument();
  expect(asked).toEqual(expect.arrayContaining(['?view=today', '?view=upcoming', '?view=inbox']));
});

it('quick-adds one line with an idempotency key and the browser time zone', async () => {
  const sent: { body: unknown; key: string | null }[] = [];
  mount((method, path, _q, body, headers) => {
    if (method === 'POST' && path === '/v1/work/quick-add') { sent.push({ body, key: headers.get('Idempotency-Key') }); return json(task('tsk_2', 'Fix tap'), 201); }
    return json([]);
  });
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText('Quick add'), 'Fix tap tomorrow #Home');
  await user.click(screen.getByRole('button', { name: 'Add' }));
  await waitFor(() => expect(sent).toHaveLength(1));
  expect(sent[0]!.body).toEqual({ text: 'Fix tap tomorrow #Home', tz: Intl.DateTimeFormat().resolvedOptions().timeZone });
  expect(sent[0]!.key).toMatch(/\S{8,}/);
});

it('completes a task with the revision it was read at, and reports a conflict', async () => {
  const calls: { ifMatch: string | null; body: unknown }[] = [];
  mount((method, path, _q, body, headers) => {
    if (method === 'PATCH') { calls.push({ ifMatch: headers.get('If-Match'), body }); return json({ error: 'stale_precondition', message: 'changed' }, 409); }
    return json(path === '/v1/work/tasks' ? [task('tsk_1', 'Pay rent')] : {});
  });
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Done' }));
  await waitFor(() => expect(calls).toEqual([{ ifMatch: '3', body: { status: 'done' } }]));
  expect(await screen.findByText(/changed meanwhile/)).toBeInTheDocument();
});

it('creates a project at a surveyed place and edits task status, assignee and due date through Work', async () => {
  const created: { body: unknown; key: string | null }[] = [];
  const edits: { body: unknown; revision: string | null }[] = [];
  const project = { id: 'prj_1', name: 'Workshop', place_id: 'yard' };
  let saved: ReturnType<typeof task> | undefined;
  mount((method, path, query, body, headers) => {
    if (path === '/v1/sites') return json([{ id: 'yard', name: 'Service yard' }]);
    if (path === '/v1/work/projects' && method === 'POST') {
      created.push({ body, key: headers.get('Idempotency-Key') });
      return json(project, 201);
    }
    if (path === '/v1/work/projects') return json(created.length ? [project] : []);
    if (path === '/v1/work/projects/prj_1/members') return json(['member-1']);
    if (path === '/v1/work/capture') {
      const captured = body as Record<string, unknown>;
      saved = task('tsk_1', String(captured.title), { ...captured, revision: 1 });
      return json(saved, 201);
    }
    if (path === '/v1/work/projects/prj_1/tasks/tsk_1' && method === 'PATCH') {
      edits.push({ body, revision: headers.get('If-Match') });
      saved = { ...saved!, ...(body as object), revision: 2 };
      return json(saved);
    }
    if (path === '/v1/work/tasks') return json(query.includes('project_id=prj_1') && saved ? [saved] : []);
    return json({});
  });
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'New project' }));
  await user.type(screen.getByLabelText('Project name'), 'Workshop');
  await user.selectOptions(await screen.findByLabelText('Place'), 'yard');
  await user.click(screen.getByRole('button', { name: 'Create project' }));
  expect(await screen.findByText('Place Service yard')).toBeInTheDocument();
  expect(created).toEqual([{ body: { name: 'Workshop', ai_access: 'none', place_id: 'yard' }, key: expect.stringMatching(/\S{8,}/) }]);
  await user.click(screen.getByRole('button', { name: 'New task' }));
  await user.type(screen.getByLabelText('Task title'), 'Check door');
  await user.selectOptions(screen.getByLabelText('Status'), 'in_progress');
  await user.selectOptions(screen.getByLabelText('Assignee'), 'member-1');
  const date = '2027-01-08T10:30';
  fireEvent.change(screen.getByLabelText('Due date and time'), { target: { value: date } });
  await user.click(screen.getByRole('button', { name: 'Create task' }));
  await user.click(await screen.findByRole('button', { name: 'Edit Check door' }));
  expect(screen.getByLabelText('Due date and time')).toHaveValue(date);
  await user.selectOptions(screen.getByLabelText('Status'), 'done');
  await user.click(screen.getByRole('button', { name: 'Save task' }));
  await waitFor(() => expect(edits).toEqual([{ revision: '1', body: {
    title: 'Check door', status: 'done', due_at: new Date(date).toISOString(), assignee: { id: 'member-1', kind: 'person' },
  } }]));
});

it('shows the zone a repeating task counts in and changes it with the rule and revision it was read at', async () => {
  const repeating = task('tsk_3', 'Standup', { revision: 5, repeat: { every: 'weekday', interval: 1, tz: 'America/New_York' } });
  const calls: { ifMatch: string | null; body: unknown }[] = [];
  mount((method, path, _q, body, headers) => {
    if (method === 'PATCH') { calls.push({ ifMatch: headers.get('If-Match'), body }); return json({ ...repeating, revision: 6 }); }
    return json(path === '/v1/work/tasks' ? [repeating] : {});
  });
  const user = userEvent.setup();
  expect(await screen.findByText(/repeats every weekday/)).toBeInTheDocument();
  expect(screen.getByText(/\(America\/New_York\)/)).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Change repeat time zone of Standup' }));
  const box = screen.getByLabelText('Repeat time zone');
  await user.clear(box);
  await user.type(box, 'Europe/Paris');
  await user.click(screen.getByRole('button', { name: 'Save zone' }));
  await waitFor(() => expect(calls).toEqual([{ ifMatch: '5', body: { repeat: { every: 'weekday', interval: 1, tz: 'Europe/Paris' } } }]));
});

it('says so when the gateway does not know the time zone', async () => {
  const repeating = task('tsk_3', 'Standup', { repeat: { every: 'day', interval: 2, tz: null } });
  mount((method, path) => {
    if (method === 'PATCH') return json({ error: 'conflict', message: 'bad' }, 422);
    return json(path === '/v1/work/tasks' ? [repeating] : {});
  });
  const user = userEvent.setup();
  expect(await screen.findByText(/\(UTC\)/)).toBeInTheDocument();
  await user.click(await screen.findByRole('button', { name: 'Change repeat time zone of Standup' }));
  const box = screen.getByLabelText('Repeat time zone');
  await user.clear(box);
  await user.type(box, 'Mars/Base');
  await user.click(screen.getByRole('button', { name: 'Save zone' }));
  expect(await screen.findByText(/time zone is not known/)).toBeInTheDocument();
});
