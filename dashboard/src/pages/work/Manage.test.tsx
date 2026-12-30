// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../../App';
import { DEMO_TOKENS } from '../../api/fixtures';
import { MockApi } from '../../api/mock';
import { SessionProvider } from '../../session';
import { withClassicDesktop } from '../../test/spacesHub';

const task = { id: 'tsk_1', project_id: 'prj_1', revision: 3, title: 'Pay rent', body: '', status: 'todo', priority: 4, labels: [], assignee: null,
  due_at: null, section_id: null, repeat: null, dependencies: [], updated_at: '2026-11-25T15:00:00Z' };
const json = (value: unknown, code = 200) => new Response(JSON.stringify(value), { status: code, headers: { 'content-type': 'application/json' } });
type Call = { method: string; path: string; body: Record<string, unknown> | undefined; headers: Headers };

function mount(extra?: (c: Call) => Response | undefined, tasks: () => unknown[] = () => [task], reads?: Call[]) {
  const calls: Call[] = [];
  const projects = [{ id: 'prj_1', name: 'Home', ai_access: 'none' }];
  vi.stubGlobal('fetch', withClassicDesktop(vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    const u = new URL(String(url));
    const c: Call = { method: init?.method ?? 'GET', path: u.pathname, body: init?.body ? JSON.parse(String(init.body)) : undefined, headers: new Headers(init?.headers) };
    if (c.method !== 'GET') calls.push(c); else reads?.push(c);
    const custom = extra?.(c);
    if (custom) return custom;
    if (c.method === 'GET' && c.path === '/v1/work/tasks') return json(tasks());
    if (c.method === 'GET' && c.path === '/v1/work/projects') return json(projects);
    if (c.method === 'POST' && c.path === '/v1/work/projects') return json({ id: 'prj_2', name: c.body!.name, ai_access: c.body!.ai_access }, 201);
    if (c.method === 'PATCH' && c.path.endsWith('/tasks/tsk_1')) return json({ ...task, ...c.body, revision: 4 });
    if (c.method === 'PATCH' && c.path === '/v1/work/projects/prj_1') return json({ id: 'prj_1', ...c.body });
    if (c.method === 'DELETE') return new Response(null, { status: 204 });
    return json({ error: 'not_found', message: c.path }, 404);
  })));
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  render(<MemoryRouter initialEntries={['/work']}><SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'), knownPrincipal: () => DEMO_TOKENS['owner-demo'] }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return calls;
}
afterEach(() => vi.unstubAllGlobals());

it('asks before deleting a task, then deletes once with the revision', async () => {
  const calls = mount();
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Delete Pay rent' }));
  expect(calls).toHaveLength(0);
  const dialog = screen.getByRole('alertdialog');
  expect(dialog).toHaveTextContent(/cannot be undone/);
  await u.click(within(dialog).getByRole('button', { name: 'Yes, delete it' }));
  await waitFor(() => expect(calls).toHaveLength(1));
  expect(calls[0]).toMatchObject({ method: 'DELETE', path: '/v1/work/projects/prj_1/tasks/tsk_1' });
  expect(calls[0]!.headers.get('If-Match')).toBe('3');
});

it('says the task changed meanwhile on a 409 and reloads instead of deleting it', async () => {
  mount((c) => (c.method === 'DELETE' ? json({ error: 'stale_precondition', message: 'revision' }, 409) : undefined));
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Delete Pay rent' }));
  await u.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Yes, delete it' }));
  expect(await screen.findByRole('alert')).toHaveTextContent(/"Pay rent" was changed on another device meanwhile/);
});
