// SPDX-License-Identifier: Apache-2.0
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../../test/helpers';
import { newSpacesDocument } from '../../test/spacesHub';

const OBSERVED = '2026-11-28T10:00:00Z';
const RECEIVED = '2026-12-10T07:00:00Z';

afterEach(() => vi.unstubAllGlobals());

it('opens configured feeds, OneMap and recent events without presenting old readings as live', async () => {
  let doc = newSpacesDocument({ active_space_id: 'home' });
  const writes: string[] = [];
  vi.stubGlobal('fetch', vi.fn(async (raw: string, init?: RequestInit) => {
    const path = new URL(raw, window.location.origin).pathname;
    const method = init?.method ?? 'GET';
    if (method !== 'GET') writes.push(`${method} ${path}`);
    switch (path) {
      case '/v1/me/spaces':
        if (method === 'PUT') doc = JSON.parse(String(init?.body)) as typeof doc;
        return Response.json(doc, { headers: { ETag: '"1"' } });
      case '/v1/bridges':
        return Response.json([
          { id: 'reports', provider: 'County reports', state: 'active' },
          { id: 'bulletins', provider: 'Town bulletins', state: 'inactive' },
        ]);
      case '/v1/bridges/reports/latest':
        return Response.json([{
          kind: 'alert', name: 'advisory', id: 'road', field: 'state', received_at: RECEIVED,
          datapoint: { time: OBSERVED, quality: 'stale', value: { headline: 'Road advisory' }, licence: { attribution: 'County roads office' } },
        }]);
      case '/v1/bridges/bulletins/latest':
        return Response.json({ error: 'not_found', message: 'Bridge is unavailable' }, { status: 404 });
      case '/v1/sites': return Response.json([{ id: 'barn', name: 'Barn', anchors: [] }]);
      case '/v1/map/packs': return Response.json({ packs: [] });
      case '/v1/audit/verify': return Response.json({ head: { seq: 1 } });
      case '/v1/audit/events': return Response.json([{ seq: 1, event: 'node.joined', ts: RECEIVED }]);
      default: return Response.json({ error: 'not_found' }, { status: 404 });
    }
  }));
  renderApp({ route: '/intelligence-workspace', mock: false, token: 'owner-demo' });
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Open Intelligence workspace' }));

  const sources = within(await screen.findByRole('region', { name: 'Panel 1' }));
  await user.click(await sources.findByRole('button', { name: /County reports/ }));
  const advisory = (await sources.findByText('Road advisory')).closest('li')!;
  expect(advisory).toHaveTextContent('County roads office');
  expect(advisory).toHaveTextContent('Source marked stale');
  expect(advisory.querySelector('time')).toHaveAttribute('datetime', OBSERVED);
  expect(advisory).not.toHaveTextContent(/\blive\b/i);

  await user.click(sources.getByRole('button', { name: /Town bulletins/ }));
  expect(await sources.findByText('Could not load source items.')).toBeVisible();
  expect(sources.queryByText('Road advisory')).toBeNull();

  const map = within(await screen.findByRole('region', { name: 'Panel 2' }));
  expect(await map.findByText('No offline map is installed.')).toBeVisible();
  expect(map.getByRole('link', { name: 'Barn' })).toHaveAttribute('href', '/map?site=barn');
  const feed = within(await screen.findByRole('region', { name: 'Panel 3' }));
  const event = await feed.findByText(/node.joined/);
  expect(event.querySelector('time')).toHaveAttribute('datetime', RECEIVED);
  await waitFor(() => expect(doc.active_space_id).toBe('intelligence-workspace'));
  expect(writes).toEqual(['PUT /v1/me/spaces']);
});
