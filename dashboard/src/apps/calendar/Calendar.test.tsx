// SPDX-License-Identifier: Apache-2.0
import { fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { ToastProvider } from '@onemind/ui';
import { MockApi } from '../../api/mock';
import { AppRoute } from '../../pages/AppRoute';
import { SessionProvider } from '../../session';

const PATH = '/v1/builtin-apps/calendar/records';
const ID = '00000000-0000-4000-8000-000000000011';
const APP = { id: 'calendar', name: 'Calendar', state: 'records', route: '/apps/calendar',
  kinds: ['event'], roles: ['owner', 'adult'] };

afterEach(() => vi.unstubAllGlobals());

it('loads the Calendar presentation, switches date views and saves a timed reminder', async () => {
  const today = new Date();
  const start = new Date(today.getFullYear(), today.getMonth(), today.getDate(), 12);
  const end = new Date(+start + 3_600_000);
  const scheduled = { id: ID, kind: 'event', title: 'Scheduled appointment', author: 'owner', version: 1,
    body: JSON.stringify({ schema_version: 'onemind.calendar-event/v1', starts_at: start.toISOString(),
      ends_at: end.toISOString(), reminder_minutes: 10, notes: 'Bring notes.' }) };
  let saved = scheduled;
  const fetch = vi.fn(async (input: string, init?: RequestInit) => {
    const url = new URL(input);
    let value: unknown = {};
    let status = 200;
    if (url.pathname === '/v1/builtin-apps') value = [APP];
    if (url.pathname === PATH) {
      if (init?.method === 'POST') {
        saved = { ...scheduled, ...JSON.parse(String(init.body)) };
        value = saved;
        status = 201;
      } else value = [scheduled];
    }
    if (url.pathname === PATH + '/' + ID) value = saved;
    return new Response(JSON.stringify(value), { status, headers: { 'Content-Type': 'application/json' } });
  });
  vi.stubGlobal('fetch', fetch);
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  render(<MemoryRouter initialEntries={['/apps/calendar']}>
    <SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'),
      knownPrincipal: () => ({ id: 'owner', kind: 'person', role: 'owner' }) }}>
      <ToastProvider><Routes><Route path="/apps/:appId/*" element={<AppRoute />} /></Routes></ToastProvider>
    </SessionProvider>
  </MemoryRouter>);

  const user = userEvent.setup();
  expect(await screen.findByRole('link', { name: scheduled.title })).toBeVisible();
  expect(screen.getByRole('button', { name: 'Week' })).toHaveAttribute('aria-pressed', 'true');
  await user.click(screen.getByRole('button', { name: 'Day' }));
  expect(screen.getByRole('link', { name: scheduled.title })).toBeVisible();
  await user.click(screen.getByRole('button', { name: 'Next day' }));
  expect(screen.queryByRole('link', { name: scheduled.title })).toBeNull();
  await user.click(screen.getByRole('button', { name: 'Month' }));
  await user.click(screen.getByRole('button', { name: 'Today' }));
  expect(screen.getByRole('link', { name: scheduled.title })).toBeVisible();

  await user.click(screen.getByRole('button', { name: 'New event' }));
  await user.type(screen.getByLabelText('Title'), 'A new appointment');
  fireEvent.change(screen.getByLabelText('Starts'), { target: { value: '2026-12-10T12:00' } });
  fireEvent.change(screen.getByLabelText('Ends'), { target: { value: '2026-12-10T13:00' } });
  await user.type(screen.getByLabelText('Remind me minutes before the start'), '20');
  await user.click(screen.getByRole('button', { name: 'Save event' }));
  expect(await screen.findByRole('heading', { name: 'A new appointment' })).toBeVisible();
  expect(screen.getByText('Inbox reminder 20 minutes before start')).toBeVisible();
  const post = fetch.mock.calls.find(([, req]) => req?.method === 'POST');
  expect(JSON.parse(JSON.parse(String(post?.[1]?.body)).body)).toMatchObject({
    schema_version: 'onemind.calendar-event/v1', reminder_minutes: 20,
    starts_at: new Date('2026-12-10T12:00').toISOString(),
  });
});
