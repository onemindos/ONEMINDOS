// SPDX-License-Identifier: Apache-2.0
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { BRIEF_OFF } from '../../data/brief';
import { renderApp } from '../../test/helpers';
import { newSpacesDocument } from '../../test/spacesHub';

const lateToday = new Date(2026, 11, 10, 17);
const earlyTomorrow = new Date(2026, 11, 11, 9);
function event(id: string, title: string, start: Date, deleted = false) {
  return { id, title, kind: 'event', deleted, body: JSON.stringify({
    schema_version: 'onemind.calendar-event/v1',
    starts_at: start.toISOString(), ends_at: new Date(+start + 3_600_000).toISOString(),
  }) };
}

function mount({ off = false, wellness = true, calendar = true } = {}) {
  vi.setSystemTime(new Date(2026, 11, 10, 8));
  let doc = newSpacesDocument({ active_space_id: 'home' });
  let home = { seen: { welcome_tips_closed: off ? [BRIEF_OFF] : [] }, default_apps: { browser: 'firefox' } };
  let briefReads = 0;
  const fetch = vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url, window.location.origin).pathname;
    switch (path) {
      case '/v1/me/spaces': {
        if (init?.method === 'PUT') doc = JSON.parse(String(init.body)) as typeof doc;
        return Response.json(doc, { headers: { ETag: '"1"' } });
      }
      case '/v1/me/home':
        if (init?.method === 'PUT') {
          expect(new Headers(init.headers).get('if-match')).toBe('"2"');
          home = JSON.parse(String(init.body)) as typeof home;
        }
        return Response.json(home, { headers: { ETag: '"2"' } });
      case '/v1/legacy/briefing':
        briefReads++;
        return Response.json({
          text: 'Good morning. 1 alert.', generated_at: new Date().toISOString(), sections: [{
            id: 'waiting', title: 'What waits for you', lines: [{ text: 'One serious alert is open.', href: '/alerts' }],
          }],
        });
      case '/v1/builtin-apps':
        return Response.json([
          ...(calendar ? [{ id: 'calendar', state: 'records' }] : []),
          ...(wellness ? [{ id: 'wellness', state: 'records' }] : []),
        ]);
      case '/v1/builtin-apps/calendar/records':
        return Response.json([
          event('tomorrow', 'Tomorrow delivery', earlyTomorrow),
          event('removed', 'Deleted meeting', lateToday, true),
          event('late-today', 'Evening planning', lateToday),
        ]);
      case '/v1/sites':
        return Response.json([]);
      default:
        return Response.json({ error: 'not_found' }, { status: 404 });
    }
  });
  vi.stubGlobal('fetch', fetch);
  renderApp({ route: '/morning-briefing', token: 'owner-demo', mock: false });
  return { fetch, get home() { return home; }, get doc() { return doc; }, get briefReads() { return briefReads; } };
}

afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

it('saves Morning briefing with today’s calendar, hub facts and Activity and persists turning the brief off', async () => {
  const fixture = mount();
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Open morning workspace' }));
  const agenda = within(await screen.findByRole('region', { name: 'Panel 1' }));
  const brief = within(await screen.findByRole('region', { name: 'Panel 2' }));
  const activity = within(await screen.findByRole('region', { name: 'Panel 3' }));
  expect(await agenda.findByRole('link', { name: 'Evening planning' })).toHaveAttribute('href', '/apps/calendar/records/late-today');
  expect(agenda.queryByText('Tomorrow delivery')).toBeNull();
  expect(agenda.queryByText('Deleted meeting')).toBeNull();
  expect(agenda.getByRole('link', { name: 'Open Wellness' })).toHaveAttribute('href', '/apps/wellness');
  expect(await brief.findByText('Good morning. 1 alert.')).toBeVisible();
  expect(brief.getByRole('link', { name: 'One serious alert is open.' })).toHaveAttribute('href', '/alerts');
  expect(await activity.findByRole('heading', { name: 'Activity' })).toBeVisible();
  await user.click(brief.getByRole('button', { name: 'Turn off briefing' }));
  expect(await brief.findByText('The briefing is off.')).toBeVisible();
  expect(agenda.getByRole('link', { name: 'Evening planning' })).toBeVisible();
  expect(fixture.home.seen.welcome_tips_closed).toEqual([BRIEF_OFF]);
  expect(fixture.home.default_apps).toEqual({ browser: 'firefox' });
  await waitFor(() => expect(fixture.doc.active_space_id).toBe('morning-workspace'));
});

it('respects a saved off preference and omits unavailable optional content', async () => {
  const fixture = mount({ off: true, wellness: false, calendar: false });
  await userEvent.setup().click(await screen.findByRole('button', { name: 'Open morning workspace' }));
  const agenda = within(await screen.findByRole('region', { name: 'Panel 1' }));
  const brief = within(await screen.findByRole('region', { name: 'Panel 2' }));
  expect(await agenda.findByText('Calendar is unavailable for this account.')).toBeVisible();
  expect(agenda.queryByRole('link', { name: 'Open Wellness' })).toBeNull();
  expect(await brief.findByText('The briefing is off.')).toBeVisible();
  expect(fixture.briefReads).toBe(0);
  expect(fixture.fetch.mock.calls.some(([url]) =>
    new URL(url, window.location.origin).pathname === '/v1/builtin-apps/calendar/records')).toBe(false);
});
