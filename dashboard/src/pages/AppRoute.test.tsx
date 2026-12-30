// SPDX-License-Identifier: Apache-2.0
// @vitest-environment-options {"url":"https://hub.test/"}
import { act, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, onTestFinished, vi } from 'vitest';
import { personStorage } from '../data/prefs';
import { renderApp } from '../test/helpers';
import { spacesResponse } from '../test/spacesHub';
import type { NotificationItem } from '../api/wiring';

function mount(path: string, nativeLibrary: 'existing' | 'unavailable' | false = 'existing', token = 'owner-demo') {
  const fetch = vi.fn(async (input: string) => {
    switch (new URL(input).pathname) {
      case '/v1/me/spaces':
        return spacesResponse();
      case '/v1/builtin-apps':
        return Response.json(nativeLibrary
          ? [{ id: 'library', name: 'Library', route: '/apps/library', state: nativeLibrary }]
          : []);
      case '/v1/native-library/library':
        return Response.json({ engine: 'calibre-web', state: 'not_set_up', items: [] });
      case '/v1/content':
        return Response.json({ app: { in_catalog: false }, library: [], packs: [], auto_update: { enabled: false } });
      default:
        return Response.json({ error: 'not_found' }, { status: 404 });
    }
  });
  vi.stubGlobal('fetch', fetch);
  renderApp({ route: path, token, mock: false });
  return fetch;
}

afterEach(() => vi.unstubAllGlobals());

it('retires App Page alert previews offline and reads them again on reconnect', async () => {
  vi.stubGlobal('fetch', vi.fn(async (input: string) => new URL(input).pathname === '/v1/me/spaces'
    ? spacesResponse()
    : Response.json({ error: 'not_found' }, { status: 404 })));
  let online = true;
  const connection = vi.spyOn(window.navigator, 'onLine', 'get').mockImplementation(() => online);
  onTestFinished(() => connection.mockRestore());
  const { getApi } = renderApp({ route: '/apps/vaultwarden', token: 'owner-demo', mock: false });
  const row = (title: string): NotificationItem => ({
    id: 'fixture-note', title, body: 'Synthetic app notification body', source: 'fixture',
    severity: 'info', topic: 'fixture', link: '/apps/vaultwarden', action_id: null, alert_id: null,
    read_at: null, created_at: '2026-12-29T13:00:00Z',
  });
  const request = vi.spyOn(getApi(), 'notifications').mockResolvedValue([row('App preview before disconnect')]);
  await userEvent.setup().click(await screen.findByRole('tab', { name: 'Alerts' }));
  expect(await screen.findByText('App preview before disconnect')).toBeVisible();
  online = false;
  act(() => window.dispatchEvent(new Event('offline')));
  expect(screen.queryByText('App preview before disconnect')).toBeNull();
  expect(screen.queryByText(/Synthetic app notification body/)).toBeNull();
  expect(within(screen.getByRole('tabpanel', { name: 'Alerts' })).getByRole('button', { name: 'Try again' })).toBeVisible();
  request.mockResolvedValue([row('App preview after reconnect')]);
  online = true;
  act(() => window.dispatchEvent(new Event('online')));
  expect(await screen.findByText('App preview after reconnect')).toBeVisible();
  expect(screen.queryByText('App preview before disconnect')).toBeNull();
});
it('opens the Legacy app address and the dock in the same window', async () => {
  vi.stubGlobal('fetch', vi.fn(async (raw: string) => {
    if (new URL(raw).pathname === '/v1/me/spaces') return spacesResponse();
    return Response.json({ error: 'not_found' }, { status: 404 });
  }));
  renderApp({ route: '/apps/legacy', token: 'owner-demo', mock: false });
  const before = await screen.findByRole('region', { name: 'Legacy' });
  expect(await within(before).findByRole('tab', { name: 'Chat' })).toHaveAttribute('aria-selected', 'true');
  const dock = screen.getByRole('navigation', { name: 'Main' });
  await userEvent.setup().click(within(dock).getByRole('link', { name: 'Legacy' }));
  expect(screen.getAllByRole('region', { name: 'Legacy' })).toEqual([before]);
});

it('opens registered Library at /apps/library with its own catalogue', async () => {
  const fetch = mount('/apps/library');
  expect(await screen.findByRole('heading', { name: 'Library' })).toBeInTheDocument();
  expect(await screen.findByText('The connection to calibre-web is not set up yet.')).toBeInTheDocument();
  expect(fetch.mock.calls.some(([url]) => new URL(url).pathname === '/v1/content')).toBe(false);
});

it('opens the Offline tab at /library and switches to My books in the same window', async () => {
  const fetch = mount('/library');
  expect(await screen.findByRole('heading', { name: 'Offline library' })).toBeInTheDocument();
  expect(await screen.findByText(/The Kiwix app is not in this box's catalogue/)).toBeInTheDocument();
  expect(fetch.mock.calls.some(([url]) => new URL(url).pathname === '/v1/native-library/library')).toBe(false);
  const tabs = screen.getByRole('tablist', { name: 'Library' });
  expect(within(tabs).getByRole('tab', { name: 'Offline' })).toHaveAttribute('aria-selected', 'true');
  await userEvent.setup().click(within(tabs).getByRole('tab', { name: 'My books' }));
  expect(await screen.findByText('The connection to calibre-web is not set up yet.')).toBeInTheDocument();
  expect(screen.getAllByRole('region', { name: 'Library' })).toHaveLength(1);
});

it.each([false, 'unavailable'] as const)('keeps the legacy /apps/library alias when the inventory reports %s', async (nativeLibrary) => {
  const fetch = mount('/apps/library', nativeLibrary);
  expect(await screen.findByRole('heading', { name: 'Offline library' })).toBeInTheDocument();
  expect(screen.queryByRole('tab', { name: 'My books' })).toBeNull();
  expect(fetch.mock.calls.some(([url]) => new URL(url).pathname === '/v1/native-library/library')).toBe(false);
});

it('shows an eligible guest My books without showing or fetching Offline', async () => {
  const fetch = mount('/apps/library', 'existing', 'guest-demo');
  expect(await screen.findByText('The connection to calibre-web is not set up yet.')).toBeInTheDocument();
  expect(screen.getByRole('tab', { name: 'My books' })).toHaveAttribute('aria-selected', 'true');
  expect(screen.queryByRole('tab', { name: 'Offline' })).toBeNull();
  expect(fetch.mock.calls.some(([url]) => new URL(url).pathname === '/v1/content')).toBe(false);
});

it('keeps a saved native Library pin in place while opening both tabs in its single window', async () => {
  const storage = personStorage('owner')!;
  const prefs = { pinned: ['app:library', 'map', 'library'], recent: [] };
  storage.setItem('dock.v1', JSON.stringify(prefs));
  mount('/apps/library');
  const window = await screen.findByRole('region', { name: 'Library' });
  const dock = within(screen.getByRole('navigation', { name: 'Main' }));
  const tile = await dock.findByRole('link', { name: 'Library' });
  expect(tile).toHaveAttribute('aria-current', 'page');
  expect(tile.closest('li')?.nextElementSibling).toContainElement(dock.getByRole('link', { name: 'OneMap' }));
  await userEvent.click(await within(window).findByRole('tab', { name: 'Offline' }));
  expect(screen.getAllByRole('region', { name: 'Library' })).toEqual([window]);
  expect(dock.getAllByRole('link', { name: 'Library' })).toEqual([tile]);
  expect(JSON.parse(storage.getItem('dock.v1')!).pinned).toEqual(prefs.pinned);
});
