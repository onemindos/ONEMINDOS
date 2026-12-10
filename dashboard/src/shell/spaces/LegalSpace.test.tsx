// SPDX-License-Identifier: Apache-2.0
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { SpacesDocument } from '@onemind/sdk';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../../test/helpers';

const RECORDS = '/v1/builtin-apps/calendar/records';
const FILE = 'Owner documents';
const TITLE = 'Renew insurance';

function mount(token: 'owner-demo' | 'adult-demo') {
  let revision = 1;
  let doc: SpacesDocument = { version: 1, classic_desktop: false, active_space_id: 'work', spaces: [
    { id: 'work', name: 'Work', place_id: null, kind: 'panels', layout: 'one', split: 0.5, wallpaper: 'default', slots: [] },
  ] };
  const eventId = '00000000-0000-4000-8000-000000000011';
  let saved: { title: string; body: string } | undefined;
  const fetch = vi.fn(async (input: string, init?: RequestInit) => {
    const path = new URL(input).pathname;
    const owner = new Headers(init?.headers).get('authorization') === 'Bearer owner-demo';
    if (path === '/v1/me/spaces') {
      if (init?.method === 'PUT') {
        if (new Headers(init.headers).get('if-match') !== `"${revision}"`) return Response.json({}, { status: 412 });
        doc = JSON.parse(String(init.body));
        revision++;
      }
      return Response.json(doc, { headers: { etag: `"${revision}"` } });
    }
    if (path === '/v1/sites' || path === '/v1/files/list') return Response.json([]);
    if (path === '/v1/files/roots') return Response.json(owner
      ? [{ root: 'home:owner', kind: 'home', name: FILE, path: '/', access: 'read-write', writable: true,
        used_bytes: 0, quota_bytes: null, free_bytes: 10 }]
      : []);
    if (path === '/v1/builtin-apps') return Response.json([
      { id: 'calendar', name: 'Calendar', state: 'records', route: '/apps/calendar', kinds: ['event'], roles: ['owner', 'adult'] },
    ]);
    if (path === RECORDS && init?.method === 'POST' && owner) {
      saved = JSON.parse(String(init.body));
      return Response.json({ id: eventId, ...saved }, { status: 201 });
    }
    if (path === RECORDS) return Response.json(owner && saved ? [{ id: eventId, ...saved }] : []);
    if (path === `${RECORDS}/${eventId}` && owner && saved) return Response.json({
      id: eventId, kind: 'event', author: 'owner', version: 1, ...saved,
    });
    return Response.json({}, { status: 404 });
  });
  vi.stubGlobal('fetch', fetch);
  renderApp({ token, route: '/', mock: false });
  const user = userEvent.setup();
  async function openKit() {
    const desktop = within(await screen.findByRole('region', { name: 'Spaces desktop' }));
    await user.click(desktop.getByRole('button', { name: 'Spaces' }));
    await user.click(screen.getByRole('button', { name: 'New space from kit' }));
    await user.click(within(screen.getByRole('dialog', { name: 'New space from kit' }))
      .getByRole('button', { name: /^Sovereignty & Legal/ }));
    return {
      calendar: within(await desktop.findByRole('region', { name: 'Panel 1' })),
      files: within(desktop.getByRole('region', { name: 'Panel 2' })),
    };
  }
  return { user, fetch, openKit, saved: () => saved, spaces: () => doc };
}

afterEach(() => vi.unstubAllGlobals());

it('opens Files and lets the owner enter a dated renewal reminder through Calendar', async () => {
  const fixture = mount('owner-demo');
  const { calendar, files } = await fixture.openKit();
  expect(await files.findByRole('heading', { name: 'Files' })).toBeVisible();
  expect(await files.findByRole('button', { name: FILE, pressed: true })).toBeVisible();
  expect(await calendar.findByText('No events yet')).toBeVisible();
  expect(fixture.saved()).toBeUndefined();

  await fixture.user.click(calendar.getByRole('button', { name: 'New event' }));
  await fixture.user.type(calendar.getByLabelText('Title'), TITLE);
  fireEvent.change(calendar.getByLabelText('Starts'), { target: { value: '2027-03-05T12:00' } });
  fireEvent.change(calendar.getByLabelText('Ends'), { target: { value: '2027-03-05T13:00' } });
  await fixture.user.type(calendar.getByLabelText('Remind me minutes before the start'), '60');
  await fixture.user.click(calendar.getByRole('button', { name: 'Save event' }));
  expect(await screen.findByText('Inbox reminder 60 minutes before start')).toBeVisible();
  await waitFor(() => expect(fixture.saved()).toMatchObject({ title: TITLE }));
  expect(JSON.parse(fixture.saved()!.body)).toMatchObject({
    starts_at: new Date('2027-03-05T12:00').toISOString(), reminder_minutes: 60,
  });
  expect(JSON.stringify(fixture.spaces())).not.toContain(TITLE);
});

it('uses the current account for both panels and shows no inaccessible file roots', async () => {
  const { openKit, fetch } = mount('adult-demo');
  const { calendar, files } = await openKit();
  expect(await calendar.findByText('No events yet')).toBeVisible();
  expect(await files.findByText('No space is available to this account.')).toBeVisible();
  expect(files.queryByText(FILE)).toBeNull();
  const reads = fetch.mock.calls.filter(([url]) => [RECORDS, '/v1/files/roots'].includes(new URL(url).pathname));
  expect(new Set(reads.map(([url]) => new URL(url).pathname))).toEqual(new Set([RECORDS, '/v1/files/roots']));
  expect(reads.every(([, init]) => new Headers(init?.headers).get('authorization') === 'Bearer adult-demo')).toBe(true);
});
