// SPDX-License-Identifier: Apache-2.0
import { screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../test/helpers';

function mount(path: string, hasNativeLibrary = true) {
  const fetch = vi.fn(async (input: string) => {
    switch (new URL(input).pathname) {
      case '/v1/builtin-apps':
        return Response.json(hasNativeLibrary
          ? [{ id: 'library', name: 'Library', route: '/apps/library', state: 'existing' }]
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
  renderApp({ route: path, token: 'owner-demo', mock: false });
  return fetch;
}

afterEach(() => vi.unstubAllGlobals());

it('opens registered Library at /apps/library with its own catalogue', async () => {
  const fetch = mount('/apps/library');
  expect(await screen.findByRole('heading', { name: 'Library' })).toBeInTheDocument();
  expect(await screen.findByText('The connection to calibre-web is not set up yet.')).toBeInTheDocument();
  expect(fetch.mock.calls.some(([url]) => new URL(url).pathname === '/v1/content')).toBe(false);
});

it('opens the separate Offline library at /library even with native Library registered', async () => {
  const fetch = mount('/library');
  expect(await screen.findByRole('heading', { name: 'Offline library' })).toBeInTheDocument();
  expect(await screen.findByText(/The Kiwix app is not in this box's catalogue/)).toBeInTheDocument();
  expect(fetch.mock.calls.some(([url]) => new URL(url).pathname === '/v1/native-library/library')).toBe(false);
});

it('keeps the legacy /apps/library alias when native Library is unavailable to the account', async () => {
  mount('/apps/library', false);
  expect(await screen.findByRole('heading', { name: 'Offline library' })).toBeInTheDocument();
});
