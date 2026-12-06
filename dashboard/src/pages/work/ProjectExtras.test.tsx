// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../../App';
import { DEMO_TOKENS } from '../../api/fixtures';
import { MockApi } from '../../api/mock';
import { SessionProvider } from '../../session';

const task = { id: 'tsk_1', project_id: 'prj_1', revision: 3, title: 'Pay rent', body: 'Transfer on the 1st', status: 'todo', priority: 2, labels: ['bills'],
  assignee: { id: 'usr_ana', kind: 'person' }, due_at: null, section_id: 'sec_1', repeat: null, dependencies: [], updated_at: '2026-11-25T15:00:00Z' };
const project = { id: 'prj_1', name: 'Home', ai_access: 'read' };
const users = [
  { id: 'usr_ana', display_name: 'Ana', role: 'adult', disabled: false, enrolled: true, passkeys: 1, totp: false },
  { id: 'usr_ben', display_name: 'Ben', role: 'teen', disabled: false, enrolled: true, passkeys: 0, totp: false },
];
const json = (value: unknown, code = 200) => new Response(JSON.stringify(value), { status: code, headers: { 'content-type': 'application/json' } });
type Call = { method: string; path: string; body: Record<string, unknown> | undefined; headers: Headers };

function mount(extra?: (c: Call) => Response | undefined) {
  const calls: Call[] = [];
  const state = { sections: [{ id: 'sec_1', project_id: 'prj_1', name: 'To pay', position: 0 }], members: ['usr_ana'], comments: [
    { id: 'cm_1', author_id: 'usr_ana', body: 'Is it paid?', created_at: '2026-11-25T16:00:00Z' },
    { id: 'cm_2', author_id: DEMO_TOKENS['owner-demo']!.id, body: 'Yes, done', created_at: '2026-11-25T17:00:00Z' },
  ] };
  vi.stubGlobal('fetch', vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    const u = new URL(String(url));
    const c: Call = { method: init?.method ?? 'GET', path: u.pathname, body: init?.body ? JSON.parse(String(init.body)) : undefined, headers: new Headers(init?.headers) };
    if (c.method !== 'GET') calls.push(c);
    const custom = extra?.(c);
    if (custom) return custom;
    if (c.method === 'GET' && c.path === '/v1/work/tasks') return json([task]);
    if (c.method === 'GET' && c.path === '/v1/work/projects') return json([project]);
    if (c.method === 'GET' && c.path === '/v1/work/projects/prj_1') return json({ ...project, name: 'Home sweet home' });
    if (c.method === 'GET' && c.path === '/v1/work/projects/prj_1/members') return json(state.members);
    if (c.method === 'GET' && c.path === '/v1/work/projects/prj_1/sections') return json(state.sections);
    if (c.method === 'GET' && c.path === '/v1/work/projects/prj_1/tasks/tsk_1') return json(task);
    if (c.method === 'GET' && c.path.endsWith('/comments')) return json(state.comments);
    if (c.method === 'GET' && c.path.endsWith('/activity')) return json([{ id: 7, actor_id: 'usr_ana', kind: 'updated', fields: ['status', 'due_at'], at: '2026-11-25T18:00:00Z' }]);
    if (c.method === 'GET' && c.path === '/v1/users') return json(users);
    if (c.method === 'GET' && c.path === '/v1/sites') return json([]);
    if (c.method === 'POST' && c.path.endsWith('/comments')) return json({ id: 'cm_3', author_id: 'x', body: c.body!.body, created_at: '2026-11-25T19:00:00Z' }, 201);
    if (c.method === 'POST' && c.path.endsWith('/sections')) return json({ id: 'sec_2', project_id: 'prj_1', name: c.body!.name, position: 1 }, 201);
    if (c.method === 'PATCH' && c.path.includes('/sections/')) return json({ id: 'sec_1', project_id: 'prj_1', name: c.body!.name, position: 0 });
    if (c.method === 'POST' && c.path === '/v1/work/parse') return json({ title: 'Fix tap', project: 'Garden', project_id: null, project_found: false, labels: ['house'], repeat: null, priority: 1, assignee: null, due_at: '2026-11-26T14:00:00Z', due_all_day: false });
    if (c.method === 'DELETE' || c.method === 'PUT') return new Response(null, { status: 204 });
    return json({ error: 'not_found', message: c.path }, 404);
  }));
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  render(<MemoryRouter initialEntries={['/work']}><SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'), knownPrincipal: () => DEMO_TOKENS['owner-demo'] }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return calls;
}
afterEach(() => vi.unstubAllGlobals());

it('opens a task in full: facts by name, comments (delete only your own) and the history in words', async () => {
  const calls = mount();
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Details of Pay rent' }));
  const view = await screen.findByRole('region', { name: 'Task details' });
  expect(await within(view).findByText('Notes: Transfer on the 1st')).toBeVisible();
  expect(within(view).getByText('For Ana')).toBeVisible();
  expect(within(view).getByText('Section: To pay')).toBeVisible();
  expect(await within(view).findByText(/Is it paid\?/)).toBeVisible();
  expect(within(view).getByText(/Ana changed the status, the due date/)).toBeVisible();
  expect(within(view).queryByText(/usr_ana/)).toBeNull();
  expect(within(view).getAllByRole('button', { name: /Delete your comment/ })).toHaveLength(1);
  await u.click(within(view).getByRole('button', { name: 'Delete your comment: Yes, done' }));
  await waitFor(() => expect(calls.some((c) => c.method === 'DELETE' && c.path === '/v1/work/projects/prj_1/tasks/tsk_1/comments/cm_2')).toBe(true));
  await u.type(within(view).getByLabelText('Add a comment'), 'Thanks');
  await u.click(within(view).getByRole('button', { name: 'Add comment' }));
  await waitFor(() => expect(calls.find((c) => c.method === 'POST' && c.path.endsWith('/comments'))?.body).toEqual({ body: 'Thanks' }));
  expect(calls.find((c) => c.method === 'POST' && c.path.endsWith('/comments'))!.headers.get('Idempotency-Key')).toBeTruthy();
});

it('adds, renames and deletes a section, asking before the delete', async () => {
  const calls = mount();
  const u = userEvent.setup();
  const view = await screen.findByRole('region', { name: 'Sections' });
  expect(await within(view).findByText('To pay')).toBeVisible();
  await u.type(within(view).getByLabelText('New section'), 'To buy');
  await u.click(within(view).getByRole('button', { name: 'Add section' }));
  await waitFor(() => expect(calls.find((c) => c.method === 'POST' && c.path.endsWith('/sections'))?.body).toEqual({ name: 'To buy' }));
  await u.click(within(view).getByRole('button', { name: 'Rename section To pay' }));
  const name = within(view).getByLabelText('Section name');
  await u.clear(name); await u.type(name, 'Bills');
  await u.click(within(view).getByRole('button', { name: 'Save section' }));
  await waitFor(() => expect(calls.find((c) => c.method === 'PATCH')).toMatchObject({ path: '/v1/work/projects/prj_1/sections/sec_1', body: { name: 'Bills' } }));
  await u.click(within(view).getByRole('button', { name: 'Delete section To pay' }));
  expect(calls.some((c) => c.method === 'DELETE')).toBe(false);
  await u.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Yes, delete the section' }));
  await waitFor(() => expect(calls.find((c) => c.method === 'DELETE')?.path).toBe('/v1/work/projects/prj_1/sections/sec_1'));
});

it('shows people by name, adds one from the household and removes one', async () => {
  const calls = mount();
  const u = userEvent.setup();
  const view = await screen.findByRole('region', { name: 'People in this project' });
  expect(await within(view).findByText('Ana')).toBeVisible();
  expect(view).not.toHaveTextContent('usr_');
  await u.selectOptions(within(view).getByLabelText('Add a person'), 'Ben');
  await u.click(within(view).getByRole('button', { name: 'Add person' }));
  await waitFor(() => expect(calls.find((c) => c.method === 'PUT')?.path).toBe('/v1/work/projects/prj_1/members/usr_ben'));
  await u.click(within(view).getByRole('button', { name: 'Remove Ana from Home sweet home' }));
  await waitFor(() => expect(calls.find((c) => c.method === 'DELETE')?.path).toBe('/v1/work/projects/prj_1/members/usr_ana'));
});

it('says plainly when the person who made the project cannot be removed, or a non-creator adds someone', async () => {
  mount((c) => (c.method === 'DELETE' ? json({ error: 'conflict', message: 'x', reason: 'creator_fixed' }, 409)
    : c.method === 'PUT' ? json({ error: 'permission_denied', message: 'x' }, 403) : undefined));
  const u = userEvent.setup();
  const view = await screen.findByRole('region', { name: 'People in this project' });
  await u.click(await within(view).findByRole('button', { name: /^Remove Ana/ }));
  expect(await within(view).findByRole('alert')).toHaveTextContent('cannot be removed');
  await u.selectOptions(within(view).getByLabelText('Add a person'), 'Ben');
  await u.click(within(view).getByRole('button', { name: 'Add person' }));
  await waitFor(() => expect(within(view).getByRole('alert')).toHaveTextContent('Only the person who made this can do that.'));
});

it('deletes a whole project only after asking', async () => {
  const calls = mount();
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: /^Delete project Home/ }));
  const dialog = screen.getByRole('alertdialog');
  expect(dialog).toHaveTextContent(/cannot be undone/);
  expect(calls.some((c) => c.method === 'DELETE')).toBe(false);
  await u.click(within(dialog).getByRole('button', { name: 'Yes, delete the project' }));
  await waitFor(() => expect(calls.find((c) => c.method === 'DELETE')?.path).toBe('/v1/work/projects/prj_1'));
});

it('shows how a quick-add line will be read before saving anything', async () => {
  const calls = mount();
  const u = userEvent.setup();
  await u.type(await screen.findByLabelText('Quick add'), 'Fix tap tomorrow #Garden @house p1');
  await u.click(screen.getByRole('button', { name: 'Check how it reads' }));
  const reading = await screen.findByLabelText('How the line reads');
  expect(reading).toHaveTextContent('Will be saved as "Fix tap"');
  expect(reading).toHaveTextContent(/no project has that name/);
  expect(reading).toHaveTextContent('@house');
  expect(calls.map((c) => c.path)).toEqual(['/v1/work/parse']);
});
