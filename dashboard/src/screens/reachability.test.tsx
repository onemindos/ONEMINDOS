// SPDX-License-Identifier: Apache-2.0
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { oneMindApps } from '../apps/catalogue';
import { renderApp } from '../test/helpers';
import { spacesResponse } from '../test/spacesHub';
import { routeFor } from '../shell/wm/ScreenRoutes';
import { SCREENS } from './registry';

afterEach(() => vi.unstubAllGlobals());

it('offers every non-hidden screen through the dock, Apps or Settings', async () => {
  vi.stubGlobal('fetch', vi.fn(async (raw: string) => {
    switch (new URL(raw).pathname) {
      case '/v1/me/spaces': return spacesResponse();
      case '/v1/system-apps':
      case '/v1/builtin-apps': return Response.json([]);
      default: return Response.json({ error: 'not_found' }, { status: 404 });
    }
  }));

  const rendered = renderApp({ token: 'owner-demo', mock: false });
  const dock = await screen.findByRole('navigation', { name: 'Main' });
  const appsLink = await within(dock).findByRole('link', { name: 'Apps' });
  expect(appsLink).toHaveAttribute('href', '/spaces-apps');
  const offered = Array.from(dock.querySelectorAll('a[href]'), link => link.getAttribute('href')!);
  await userEvent.click(appsLink);
  const apps = await screen.findByRole('region', { name: 'Apps' });
  const expected = oneMindApps({ inventory: [], systemApps: [], view: 'pro', role: 'owner' });
  await waitFor(() => {
    const links = new Set([...apps.querySelectorAll('a[href]')].map(link => link.getAttribute('href')));
    expect(expected.map(app => app.to).filter(path => path !== '/spaces-apps' && !links.has(path))).toEqual([]);
  });
  offered.push(...Array.from(apps.querySelectorAll('a[href]'), link => link.getAttribute('href')!));
  rendered.unmount();
  renderApp({ token: 'owner-demo', mock: false, route: '/settings' });
  const settings = await screen.findByRole('navigation', { name: 'Settings sections' });
  offered.push(...Array.from(settings.querySelectorAll('a[href]'), link => link.getAttribute('href')!));

  const redirects = new Map(SCREENS.flatMap(item => (item.redirects ?? []).map(({ from, to }) => [from, to] as const)));
  const reached = new Set(offered.map(href => routeFor(redirects.get(href) ?? href)?.window));
  expect(SCREENS.filter(item => !item.hidden && !reached.has(item.id)).map(item => item.path)).toEqual([]);
});
