// SPDX-License-Identifier: Apache-2.0
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { HttpApi } from '../../api/client';
import { renderApp } from '../../test/helpers';
import { newSpacesDocument } from '../../test/spacesHub';

const OBSERVED = '2026-01-02T10:00:00Z';
const UPDATED = '2026-12-10T07:00:00Z';

afterEach(() => vi.unstubAllGlobals());

it('opens storm sources and distinguishes an old observation from a recent UPS check', async () => {
  let doc = newSpacesDocument({ active_space_id: 'home' });
  const writes: string[] = [];
  const fetch = vi.fn(async (raw: string, init?: RequestInit) => {
    const url = new URL(raw, window.location.origin);
    const method = init?.method ?? 'GET';
    if (method !== 'GET') writes.push(`${method} ${url.pathname}`);
    if (url.pathname === '/v1/me/spaces') {
      if (method === 'PUT') doc = JSON.parse(String(init?.body)) as typeof doc;
      return Response.json(doc, { headers: { ETag: '"1"' } });
    }
    if (url.pathname === '/v1/weather') return Response.json({
      sensor_configured: true, forecast_configured: false,
      observation: { observed_at: OBSERVED, temp_c: 8 }, forecast: null,
    });
    if (url.pathname === '/v1/system/ups') return Response.json({ present: false, state: 'none', flags: [] });
    if (url.pathname === '/v1/alerts' && url.searchParams.get('state') === 'open') return Response.json([
      { id: 'a-1', title: 'Water level warning', severity: 'warning', source_id: 'water-sensor', updated_at: UPDATED },
    ]);
    return Response.json({ error: 'not_found' }, { status: 404 });
  });
  vi.stubGlobal('fetch', fetch);
  const http = new HttpApi({ token: 'owner-demo' });
  const app = renderApp({ route: '/storm-night', mock: false, token: 'owner-demo' });
  Object.assign(app.getApi(), { ups: http.ups.bind(http) });
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Open Storm night workspace' }));

  const weather = within(await screen.findByRole('region', { name: 'Panel 1' }));
  expect(await weather.findByText('8 °C')).toBeVisible();
  expect(weather.getByText('Older observation from the outdoor sensor.')).toBeVisible();
  expect(weather.getByText(/Outdoor sensor · Measured/).querySelector('time')).toHaveAttribute('datetime', OBSERVED);
  expect(weather.queryByText(/\blive\b/i)).toBeNull();

  const power = within(await screen.findByRole('region', { name: 'Panel 2' }));
  expect(await power.findByText('No UPS')).toBeVisible();
  expect(power.getByText(/Hub UPS checked/).querySelector('time')).toHaveAttribute('datetime');
  expect(power.queryByText('Battery')).toBeNull();

  const alerts = within(await screen.findByRole('region', { name: 'Panel 3' }));
  expect(await alerts.findByText('Water level warning')).toBeVisible();
  expect(alerts.getByText(/water-sensor · Updated/).querySelector('time')).toHaveAttribute('datetime', UPDATED);
  expect(alerts.getByRole('link', { name: 'Review alerts' })).toHaveAttribute('href', '/alerts');
  await waitFor(() => expect(doc.active_space_id).toBe('storm-night'));
  expect(writes).toEqual(['PUT /v1/me/spaces']);
});
