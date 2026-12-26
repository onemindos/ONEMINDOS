// SPDX-License-Identifier: Apache-2.0
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../../test/helpers';
import { newSpacesDocument } from '../../test/spacesHub';

const OPENED = '2026-12-10T10:20:00Z';

function mount({ token = 'adult-demo', savedSite }: { token?: string; savedSite?: string } = {}) {
  let doc = newSpacesDocument({ active_space_id: 'home' });
  if (savedSite) {
    doc.active_space_id = 'security-workspace';
    doc.spaces.push({
      id: 'security-workspace', name: 'Security', place_id: savedSite, kind: 'panels', layout: 'main-two',
      split: 0.58, wallpaper: 'signal', slots: ['security-workspace', 'cameras', 'security-review'].map(id => ({ tabs: [id], active_tab: 0 })),
    });
  }
  const writes: { path: string; method: string }[] = [];
  vi.stubGlobal('fetch', vi.fn(async (raw: string, init?: RequestInit) => {
    const url = new URL(raw, window.location.origin);
    const path = url.pathname;
    const method = init?.method ?? 'GET';
    if (method !== 'GET') writes.push({ path, method });
    if (path === '/v1/me/spaces') {
      if (method === 'PUT') doc = JSON.parse(String(init?.body)) as typeof doc;
      return Response.json(doc, { headers: { ETag: '"1"' } });
    }
    if (path === '/v1/sites') return Response.json([{ id: 'home', name: 'Home' }, { id: 'barn', name: 'Barn' }]);
    if (path === '/v1/alerts' && url.searchParams.get('state') === 'open') return Response.json([
      { id: 'front', title: 'Front door alert', severity: 'warning', opened_at: OPENED, subject: { site_id: 'home' } },
      { id: 'gate', title: 'Barn gate alert', severity: 'critical', opened_at: OPENED, subject: { site_id: 'barn' } },
      { id: 'unplaced', title: 'Unassigned alert', severity: 'info', opened_at: OPENED, subject: {} },
    ]);
    if (path === '/v1/builtin-apps') return Response.json([]);
    return Response.json({ error: 'not_found' }, { status: 404 });
  }));
  renderApp({ route: savedSite ? '/' : '/security-workspace', mock: false, token });
  return { writes, get doc() { return doc; } };
}

afterEach(() => vi.unstubAllGlobals());

it('opens the chosen site with timestamps and review links even when cameras and approvals are denied', async () => {
  const fixture = mount();
  const user = userEvent.setup();
  await screen.findByRole('option', { name: 'Barn' });
  await user.selectOptions(screen.getByRole('combobox', { name: 'Site' }), 'barn');
  await user.click(await screen.findByRole('button', { name: 'Open Security workspace' }));

  const alerts = within(await screen.findByRole('region', { name: 'Panel 1' }));
  const rows = within(await alerts.findByRole('list', { name: 'Open site alerts' }));
  const barn = rows.getByText('Barn gate alert').closest('li');
  expect(barn?.querySelector('time')).toHaveAttribute('datetime', OPENED);
  expect(rows.queryByText('Front door alert')).toBeNull();
  expect(rows.queryByText('Unassigned alert')).toBeNull();
  expect(alerts.getByRole('combobox', { name: 'Site' })).toHaveValue('barn');

  const cameras = within(await screen.findByRole('region', { name: 'Panel 2' }));
  expect(await cameras.findByText('Cameras is unavailable for this account.')).toBeVisible();
  const review = within(await screen.findByRole('region', { name: 'Panel 3' }));
  expect(await review.findByRole('link', { name: 'Review alerts' })).toHaveAttribute('href', '/alerts');
  expect(review.getByRole('link', { name: 'Review activity' })).toHaveAttribute('href', '/activity');
  expect(review.queryByRole('link', { name: 'Open Approvals' })).toBeNull();
  await waitFor(() => expect(fixture.doc.spaces.find(space => space.id === 'security-workspace')?.place_id).toBe('barn'));
  expect(fixture.writes).toContainEqual({ path: '/v1/me/spaces', method: 'PUT' });
  expect(fixture.writes.some(write => write.path === '/v1/actions' && write.method === 'POST')).toBe(false);
});

it('keeps an unavailable site selected until the owner chooses a current site', async () => {
  const fixture = mount({ token: 'owner-demo', savedSite: 'retired' });
  const user = userEvent.setup();
  const alerts = within(await screen.findByRole('region', { name: 'Panel 1' }));
  expect(await alerts.findByText('The selected site is unavailable.')).toBeVisible();
  expect(alerts.queryByRole('list', { name: 'Open site alerts' })).toBeNull();
  await user.selectOptions(alerts.getByRole('combobox', { name: 'Site' }), 'home');
  expect(await alerts.findByText('Front door alert')).toBeVisible();
  expect(alerts.queryByText('Barn gate alert')).toBeNull();
  await waitFor(() => expect(fixture.doc.spaces.find(space => space.id === 'security-workspace')?.place_id).toBe('home'));
  const review = within(await screen.findByRole('region', { name: 'Panel 3' }));
  expect(await review.findByRole('link', { name: 'Open Approvals' })).toHaveAttribute('href', '/approvals');
});
