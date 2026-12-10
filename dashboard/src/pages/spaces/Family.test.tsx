// SPDX-License-Identifier: Apache-2.0
import { screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { routeFor } from '../../shell/wm/ScreenRoutes';
import { SPACE_KITS, fromKit } from '../../shell/spaces/kits';
import { panelScreen } from '../../shell/spaces/model';
import { renderApp } from '../../test/helpers';

afterEach(() => vi.unstubAllGlobals());

function hub(handler: (url: URL, signal?: AbortSignal | null) => Response) {
  const fetch = vi.fn(async (input: string, init?: RequestInit) => handler(new URL(input, window.location.origin), init?.signal));
  vi.stubGlobal('fetch', fetch);
  return fetch;
}

it('puts all three registered Family panels in both layouts', () => {
  const kits = SPACE_KITS.filter(kit => kit.name.startsWith('Family'));
  expect(kits.map(kit => kit.name)).toEqual(['Family', 'Family evening']);
  for (const kit of kits) {
    const panels = fromKit(kit).slots.flatMap(slot => slot.tabs);
    expect(panels.sort()).toEqual(['family-calendar', 'family-photos', 'rooms']);
    for (const id of panels) expect(routeFor(panelScreen(id)!.path)?.screen.id).toBe(id);
  }
  expect(fromKit(kits[0]!).slots[0]?.tabs).toEqual(['family-calendar']);
  expect(fromKit(kits[1]!).slots[0]?.tabs).toEqual(['family-photos']);
});

it.each([
  ['adult-demo', 'Adult plan', 'Child plan'],
  ['child-demo', 'Child plan', 'Adult plan'],
])('shows %s only explicitly shared calendar events', async (token, allowed, other) => {
  const path = '/v1/builtin-apps/calendar/records';
  const body = JSON.stringify({
    schema_version: 'onemind.calendar-event/v1',
    starts_at: new Date(Date.now() + 60_000).toISOString(),
    ends_at: new Date(Date.now() + 120_000).toISOString(),
    notes: 'Private event notes',
  });
  hub(url => {
    if (url.pathname !== path) return Response.json({}, { status: 404 });
    if (url.searchParams.has('cursor')) return Response.json([
      { id: 'child', title: 'Child plan', shared_roles: ['child'], body },
      { id: 'adult', title: 'Adult plan', shared_roles: ['adult'], body },
    ]);
    return Response.json([{ id: 'private', title: 'Unshared appointment', shared_roles: [], body }],
      { headers: { link: '<' + path + '?cursor=next>; rel="next"' } });
  });
  renderApp({ token, route: '/family-calendar', mock: false });
  const events = await screen.findByRole('list', { name: 'Upcoming shared events' });
  expect(within(events).getByRole('link', { name: allowed })).toBeVisible();
  expect(within(events).getAllByRole('link')).toHaveLength(1);
  expect(screen.queryByText(other)).not.toBeInTheDocument();
  expect(screen.queryByText('Unshared appointment')).not.toBeInTheDocument();
  expect(screen.queryByText('Private event notes')).not.toBeInTheDocument();
});

it('requests thumbnails only from the Shared Files space', async () => {
  const fetch = hub(url => {
    if (url.pathname === '/v1/files/roots') return Response.json([
      { root: 'home:kai', name: 'Private album', path: '/' },
      { root: 'shared', name: 'Shared', path: '/' },
    ]);
    if (url.pathname === '/v1/files/list') return Response.json([{
      name: 'Picnic.jpg', path: '/Picnic.jpg', type: 'file', mime: 'image/jpeg', size: 64, mtime: '2026-12-10T12:00:00Z',
    }]);
    return Response.json({}, { status: 404 });
  });
  renderApp({ token: 'child-demo', route: '/family-photos', mock: false });
  expect(await screen.findByRole('button', { name: 'Picnic.jpg' })).toBeVisible();
  expect(screen.queryByText('Private album')).not.toBeInTheDocument();
  const reads = () => fetch.mock.calls.map(([input]) => new URL(input, window.location.origin))
    .filter(url => ['/v1/files/list', '/v1/files/thumbnail'].includes(url.pathname));
  await waitFor(() => expect(reads().map(url => url.pathname)).toContain('/v1/files/thumbnail'));
  expect(reads().every(url => url.searchParams.get('root') === 'shared')).toBe(true);
  expect(fetch.mock.calls.some(([url]) => /contacts|photos\/library/.test(url))).toBe(false);
});

it('reports only live sensors placed by the gateway in the selected site’s declared rooms', async () => {
  const sensor = (id: string, frame: string, quality: string) => [
    { type: 'asset.value', subject: { asset_class: 'sensor', asset_id: id, field: 'state' }, data: {
      snapshot: true, datapoint: { source: { kind: 'gateway', id: 'geo' }, pose: { frame }, value: { area_id: 'kitchen' } },
    } },
    { type: 'asset.value', subject: { asset_class: 'sensor', asset_id: id, field: 'temperature' }, data: {
      snapshot: true, datapoint: { quality, time: new Date().toISOString(), value: 20 },
    } },
  ];
  hub((url, signal) => {
    if (url.pathname === '/v1/sites') return Response.json([
      { id: 'home', areas: [{ id: 'kitchen', name: 'Kitchen' }, { id: 'den', name: 'Den' }] },
      { id: 'work', areas: [{ id: 'kitchen', name: 'Work kitchen' }] },
    ]);
    if (url.pathname === '/v1/events') {
      const events = [
        ...sensor('home-live', 'home', 'live'),
        ...sensor('home-simulated', 'home', 'simulated'),
        ...sensor('work-live', 'work', 'live'),
        { type: 'stream.snapshot', data: { state: 'ready' } },
      ];
      return new Response(new ReadableStream({
        start(controller) {
          controller.enqueue(new TextEncoder().encode(events.map(event => `data: ${JSON.stringify(event)}\n\n`).join('')));
          signal?.addEventListener('abort', () => controller.close(), { once: true });
        },
      }), { headers: { 'content-type': 'text/event-stream' } });
    }
    return Response.json({}, { status: 404 });
  });
  renderApp({ token: 'adult-demo', route: '/rooms?site=home', mock: false });
  expect(await screen.findByText('Kitchen · 1 sensor reporting')).toBeVisible();
  expect(screen.getByText('Den · No recent sensor readings')).toBeVisible();
  expect(screen.queryByText(/Work kitchen/)).not.toBeInTheDocument();
});
