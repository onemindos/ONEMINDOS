// SPDX-License-Identifier: Apache-2.0
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../../test/helpers';
import { newSpacesDocument } from '../../test/spacesHub';
import type { Space } from '../../shell/spaces/model';

const NOTES = { id: 'notes', route: '/apps/notes', name: 'Notes', state: 'records', kinds: ['note'], roles: ['owner', 'adult'] };
const RECORDS = '/v1/builtin-apps/notes/records';
const DATE = '2026-12-10T07:00:00Z';

afterEach(() => vi.unstubAllGlobals());

function gateway() {
  const ownerDoc = newSpacesDocument({ active_space_id: 'home' });
  let saved = ownerDoc;
  const adultDoc = newSpacesDocument({ active_space_id: 'home' });
  const denyWork = new Set<string>();
  const calls: { token: string; path: string; method: string }[] = [];
  const fetch = vi.fn(async (raw: string, init?: RequestInit) => {
    const url = new URL(raw, window.location.origin);
    const token = (new Headers(init?.headers).get('Authorization') ?? '').replace(/^Bearer /i, '');
    const method = init?.method ?? 'GET';
    const path = url.pathname;
    const owner = token === 'owner-demo';
    calls.push({ token, path, method });
    if (path === '/v1/me/spaces') {
      if (owner && method === 'PUT') saved = JSON.parse(String(init?.body)) as typeof ownerDoc;
      return Response.json(owner ? saved : adultDoc, { headers: { ETag: '"1"' } });
    }
    if (path === '/v1/builtin-apps') return Response.json([NOTES]);
    if (path === RECORDS) return Response.json([{
      id: owner ? 'owner-note' : 'adult-note', title: owner ? 'Owner’s private note' : 'Adult’s private note',
      updated_at: DATE, body: '', tags: [], kind: 'note',
    }]);
    if (path === '/v1/work/projects') return denyWork.has(token)
      ? Response.json({ error: 'permission_denied', message: 'Work unavailable' }, { status: 403 })
      : Response.json(owner ? [{ id: 'p1', name: 'Release prep', ai_access: 'none' }] : []);
    if (path === '/v1/work/projects/p1') return Response.json({ id: 'p1', name: 'Release prep', ai_access: 'none' });
    if (path.startsWith('/v1/work/') || path === '/v1/sites') return Response.json([]);
    return Response.json({ error: 'not_found' }, { status: 404 });
  });
  vi.stubGlobal('fetch', fetch);
  return { calls, denyWork, get saved() { return saved; }, adultDoc };
}

it('opens only Work and Notes, and loads each account’s own records when the layout is restored', async () => {
  const fixture = gateway();
  const user = userEvent.setup();
  const owner = renderApp({ route: '/apps/notes', mock: false, token: 'owner-demo' });
  await user.click(await screen.findByRole('button', { name: 'Open Founder desk' }));
  const work = within(await screen.findByRole('region', { name: 'Panel 1' }));
  expect(await work.findByRole('option', { name: 'Release prep' })).toBeVisible();
  const notes = within(await screen.findByRole('region', { name: 'Panel 2' }));
  expect(await notes.findByRole('link', { name: 'Owner’s private note' })).toHaveAttribute('href', '/apps/notes/records/owner-note');
  expect(screen.queryByText(/portfolio|finance|pipeline/i)).toBeNull();
  await waitFor(() => expect(fixture.saved.active_space_id).toBe('founder-desk'));
  const space = fixture.saved.spaces.find(row => row.id === 'founder-desk') as Space;
  expect(space.slots.map(slot => slot.tabs)).toEqual([['work'], ['founder-notes']]);

  owner.unmount();
  fixture.adultDoc.active_space_id = space.id;
  fixture.adultDoc.spaces.push(space);
  renderApp({ route: '/', mock: false, token: 'adult-demo' });
  const adultNotes = within(await screen.findByRole('region', { name: 'Panel 2' }));
  expect(await adultNotes.findByRole('link', { name: 'Adult’s private note' })).toBeVisible();
  expect(adultNotes.queryByRole('link', { name: 'Owner’s private note' })).toBeNull();
  expect(screen.queryByRole('option', { name: 'Release prep' })).toBeNull();
  expect(fixture.calls.filter(call => call.method !== 'GET')).toEqual([
    { token: 'owner-demo', method: 'PUT', path: '/v1/me/spaces' },
  ]);
});

it('keeps Notes usable when the same account cannot open Work projects', async () => {
  const fixture = gateway();
  fixture.denyWork.add('adult-demo');
  renderApp({ route: '/apps/notes', mock: false, token: 'adult-demo' });
  expect(await screen.findByRole('link', { name: 'Adult’s private note' })).toBeVisible();
  await waitFor(() => expect(fixture.calls).toContainEqual({ token: 'adult-demo', path: '/v1/work/projects', method: 'GET' }));
  expect(screen.queryByRole('button', { name: 'Open Founder desk' })).toBeNull();
  expect(fixture.calls.some(call => call.method === 'PUT')).toBe(false);
});
