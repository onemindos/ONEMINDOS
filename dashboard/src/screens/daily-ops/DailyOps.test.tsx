// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { MockApi } from '../../api/mock';
import { SessionProvider } from '../../session';
import { ScreenRoutes } from '../../shell/wm/ScreenRoutes';

const calendar = { id: 'calendar', name: 'Calendar', state: 'records', route: '/apps/calendar',
  kinds: ['event'], roles: ['owner', 'adult'] };
const calendarPath = '/v1/builtin-apps/calendar/records';
const workPath = '/v1/work/tasks';
const ownTaskPath = '/v1/work/projects/inbox/tasks/own';
const tomorrow = new Date(2026, 11, 10, 0).toISOString();
const task = { id: 'own', project_id: 'inbox', revision: 3, title: 'Bring documents', status: 'todo', due_at: null };

function event(id: string, title: string, starts: Date, ends: Date) {
  return {
    id, title, kind: 'event',
    body: JSON.stringify({ schema_version: 'onemind.calendar-event/v1', starts_at: starts.toISOString(),
      ends_at: ends.toISOString(), notes: '', reminder_minutes: null }),
  };
}

function json(value: unknown, status = 200, link?: string) {
  return new Response(JSON.stringify(value), {
    status, headers: { 'content-type': 'application/json', ...(link && { Link: link }) },
  });
}

function mount(handle: (url: URL, req?: RequestInit) => Response) {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date(2026, 11, 9, 12));
  const fetch = vi.fn(async (url: string, req?: RequestInit) => handle(new URL(url), req));
  vi.stubGlobal('fetch', fetch);
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  render(<MemoryRouter initialEntries={['/daily-ops']}>
    <SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'),
      knownPrincipal: () => ({ id: 'owner', kind: 'person', role: 'owner' }) }}>
      <ScreenRoutes />
    </SessionProvider>
  </MemoryRouter>);
  return fetch;
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

it('keeps the day usable when neither source has anything scheduled', async () => {
  mount(({ pathname }) => json(pathname === '/v1/builtin-apps' ? [calendar] : []));
  expect(await screen.findByRole('heading', { name: 'Daily Ops' })).toBeVisible();
  expect(screen.getByText(new RegExp(Intl.DateTimeFormat().resolvedOptions().timeZone))).toBeVisible();
  expect(await screen.findByText('No events scheduled today.')).toBeVisible();
  expect(await screen.findByText('No open Inbox tasks for today.')).toBeVisible();
});

it('shows overlapping agenda entries across local midnight and saves an Inbox task completion', async () => {
  const late = event('late', 'Late appointment', new Date(2026, 11, 9, 23, 20), new Date(2026, 11, 10, 1));
  const overlap = event('meeting', 'Planning call', new Date(2026, 11, 9, 23, 40), new Date(2026, 11, 10, 0, 30));
  const nextDay = event('tomorrow', 'Tomorrow only', new Date(2026, 11, 10), new Date(2026, 11, 10, 1));
  let completed = false;
  const fetch = mount((url, req) => {
    if (url.pathname === '/v1/builtin-apps') return json([calendar]);
    if (url.pathname === calendarPath) {
      return url.searchParams.get('cursor') ? json([overlap, nextDay])
        : json([late], 200, `<${calendarPath}?cursor=more>; rel="next"`);
    }
    if (url.pathname === workPath) {
      expect(url.searchParams.get('view')).toBe('inbox');
      return url.searchParams.get('cursor') ? json([{ id: 'future', project_id: 'inbox', title: 'Future task',
        status: 'todo', due_at: tomorrow }])
        : json([{ ...task, status: completed ? 'done' : 'todo' }], 200, `<${workPath}?cursor=inbox%2Fown>; rel="next"`);
    }
    if (url.pathname === ownTaskPath && req?.method === 'PATCH') {
      completed = true;
      return json({ ...task, status: 'done', revision: 4 });
    }
    return json([]);
  });

  const lateLink = await screen.findByRole('link', { name: 'Late appointment' });
  const planning = screen.getByRole('link', { name: 'Planning call' });
  expect(lateLink).toHaveAttribute('href', '/apps/calendar/records/late');
  expect(within(lateLink.closest('li')!).getByText(/Overlaps another event/)).toBeVisible();
  expect(within(planning.closest('li')!).getByText(/Overlaps another event/)).toBeVisible();
  expect(screen.queryByText('Tomorrow only')).not.toBeInTheDocument();
  expect(screen.queryByText('Future task')).not.toBeInTheDocument();

  await userEvent.setup().click(await screen.findByRole('button', { name: 'Complete Bring documents' }));
  expect(await screen.findByText('Completed Bring documents.')).toBeVisible();
  await waitFor(() => expect(screen.queryByText('Bring documents', { exact: true })).not.toBeInTheDocument());
  const [, request] = fetch.mock.calls.find(([url]) => new URL(url).pathname === ownTaskPath)!;
  expect(new Headers(request?.headers).get('If-Match')).toBe('3');
  expect(JSON.parse(String(request?.body))).toEqual({ status: 'done' });
});

it('keeps the checklist available without Calendar access and reloads a changed task', async () => {
  let revision = 3;
  const fetch = mount((url, req) => {
    if (url.pathname === '/v1/builtin-apps') return json([]);
    if (url.pathname === workPath) return json([{ ...task, revision }]);
    if (url.pathname === ownTaskPath && req?.method === 'PATCH') {
      revision += 1;
      return json({ error: 'stale_precondition', message: 'changed' }, 409);
    }
    return json([]);
  });
  expect(await screen.findByText('Calendar is unavailable for this account.')).toBeVisible();
  expect(screen.queryByRole('link', { name: 'Open Calendar' })).not.toBeInTheDocument();
  const done = await screen.findByRole('button', { name: 'Complete Bring documents' });
  await userEvent.setup().click(done);
  expect(await screen.findByText(/That task changed meanwhile/)).toBeVisible();
  expect(done).toBeEnabled();
  expect(fetch.mock.calls.some(([url]) => new URL(url).pathname === calendarPath)).toBe(false);
});
