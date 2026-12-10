// SPDX-License-Identifier: Apache-2.0
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { encodeWellnessBody, type SpacesDocument } from '@onemind/sdk';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../../test/helpers';

const WELLNESS_RECORDS = '/v1/builtin-apps/wellness/records';
const record = (id: string, title: string, body: string) => ({
  id, title, body, kind: 'daily', author: 'owner', shared_roles: [], shared_agents: [],
  updated_at: '2026-12-08T16:00:00Z', created_at: '2026-12-08T16:00:00Z',
});
const readings = [
  record('one', 'Evening record', encodeWellnessBody({ date: '2026-12-02', steps: 0, heart_rate_bpm: 65 })),
  record('two', 'Morning record', encodeWellnessBody({ date: '2026-12-04', sleep_minutes: 480 })),
];

function mount(token: 'owner-demo' | 'adult-demo', ownerRows = readings) {
  let etag = 1;
  let doc: SpacesDocument = { version: 1, classic_desktop: false, active_space_id: 'work', spaces: [
    { id: 'work', name: 'Work', place_id: null, kind: 'panels', layout: 'one', split: 0.5, wallpaper: 'default', slots: [] },
  ] };
  const fetch = vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url).pathname;
    if (path === '/v1/me/spaces') {
      if (init?.method === 'PUT') {
        if (new Headers(init.headers).get('if-match') !== `"${etag}"`) return Response.json({}, { status: 412 });
        doc = JSON.parse(String(init.body)) as SpacesDocument;
        etag++;
      }
      return Response.json(doc, { headers: { etag: `"${etag}"` } });
    }
    if (path === '/v1/sites' || path === '/v1/builtin-apps/notes/records') return Response.json([]);
    if (path === '/v1/builtin-apps') return Response.json([
      { id: 'wellness', name: 'Wellness', state: 'records', route: '/apps/wellness' },
      { id: 'notes', name: 'Notes', state: 'records', route: '/apps/notes' },
    ]);
    if (path === WELLNESS_RECORDS) {
      return Response.json(new Headers(init?.headers).get('authorization') === 'Bearer owner-demo' ? ownerRows : []);
    }
    return Response.json({}, { status: 404 });
  });
  vi.stubGlobal('fetch', fetch);
  const app = renderApp({ token, route: '/', mock: false });
  const user = userEvent.setup();
  async function openWellness() {
    const desktop = within(await screen.findByRole('region', { name: 'Spaces desktop' }));
    await user.click(desktop.getByRole('button', { name: 'Spaces' }));
    await user.click(within(screen.getByRole('dialog', { name: 'Spaces' })).getByRole('button', { name: 'New space' }));
    await user.click(within(screen.getByRole('dialog', { name: 'New space' })).getByRole('button', { name: /^Wellness/ }));
    return within(await desktop.findByRole('region', { name: 'Panel 1' }));
  }
  return { app, fetch, openWellness, saved: () => doc };
}

afterEach(() => vi.unstubAllGlobals());

it('shows dated readings, sources and units from the Wellness kit, with the real Notes panel', async () => {
  const fixture = mount('owner-demo');
  const wellness = await fixture.openWellness();
  const earlier = (await wellness.findByRole('link', { name: 'Evening record' })).closest('li')!;
  const later = wellness.getByRole('link', { name: 'Morning record' }).closest('li')!;
  expect(later.compareDocumentPosition(earlier) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(earlier.querySelector('time')).toHaveAttribute('datetime', '2026-12-02');
  expect(later.querySelector('time')).toHaveAttribute('datetime', '2026-12-04');
  expect(earlier).toHaveTextContent('0 steps · 65 bpm');
  expect(later).toHaveTextContent('Sleep 8 h 0 min');
  expect(within(earlier).getByText('Wellness record')).toBeVisible();
  const notes = within(screen.getByRole('region', { name: 'Panel 2' }));
  expect(await notes.findByRole('heading', { name: 'Notes' })).toBeVisible();
  await waitFor(() => expect(fixture.saved().spaces.at(-1)?.slots.map(slot => slot.tabs)).toEqual([['wellness'], ['notes']]));
  expect(JSON.stringify(fixture.saved())).not.toContain('Evening record');
});

it('shows the normal empty state and uses the second account for every Wellness read', async () => {
  const owner = mount('owner-demo');
  const ownPanel = await owner.openWellness();
  expect(await ownPanel.findByRole('link', { name: 'Evening record' })).toBeVisible();
  owner.app.unmount();

  const adult = mount('adult-demo');
  const theirPanel = await adult.openWellness();
  expect(await theirPanel.findByText('No daily records yet')).toBeVisible();
  expect(theirPanel.queryByText('Evening record')).toBeNull();
  const reads = adult.fetch.mock.calls.filter(([url]) => new URL(url).pathname === WELLNESS_RECORDS);
  expect(reads.length).toBeGreaterThan(0);
  expect(reads.every(([, init]) => new Headers(init?.headers).get('authorization') === 'Bearer adult-demo')).toBe(true);
});
