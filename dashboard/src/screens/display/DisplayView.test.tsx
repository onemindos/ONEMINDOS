// SPDX-License-Identifier: Apache-2.0
import { act, screen, waitFor } from '@testing-library/react';
import type { SpacesDocument } from '@onemind/sdk';
import { afterEach, expect, it, vi } from 'vitest';
import { saveLock } from '../../shell/lock/state';
import { renderApp } from '../../test/helpers';

const kiosk = '/display/HDMI-A-1?kiosk=1';
const doc: SpacesDocument = {
  version: 1,
  classic_desktop: false,
  active_space_id: 'overview',
  display_pins: { 'HDMI-A-1': 'office' },
  spaces: [
    { id: 'overview', name: 'Overview', place_id: null, kind: 'panels', layout: 'one', split: 0.5, wallpaper: 'default', slots: [] },
    { id: 'office', name: 'Office wall', place_id: null, kind: 'panels', layout: 'main-side', split: 0.65, wallpaper: 'dusk', display_id: 'HDMI-A-2',
      slots: [{ active_tab: 1, tabs: ['work', 'activity'] }, { active_tab: 0, tabs: ['missing-panel'] }] },
  ],
};

function stubHub(read: () => SpacesDocument | number = () => doc) {
  const spaces = vi.fn<(method: string, authorization: string | null) => Response>(() => {
    const value = read();
    return typeof value === 'number' ? Response.json({}, { status: value }) : Response.json(value, { headers: { ETag: '"1"' } });
  });
  const fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    if (new URL(String(input)).pathname === '/v1/me/spaces') {
      return spaces(init?.method ?? 'GET', new Headers(init?.headers).get('authorization'));
    }
    return Response.json({}, { status: 404 });
  });
  vi.stubGlobal('fetch', fetch);
  return spaces;
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

it('does not render a Space when the display is only a saved layout hint', async () => {
  const spaces = stubHub();
  renderApp({ token: 'owner-demo', route: '/display/HDMI-A-2?kiosk=1', mock: false });
  expect(await screen.findByText('No Space is pinned to this display.')).toBeVisible();
  expect(screen.queryByRole('heading', { name: 'Office wall' })).toBeNull();
  expect(screen.queryByRole('link', { name: 'Display settings' })).toBeNull();
  expect(spaces.mock.calls).toEqual([['GET', 'Bearer owner-demo']]);
});

it('renders the display’s Space and saved tabs without altering the active Space', async () => {
  const spaces = stubHub();
  const { container } = renderApp({ token: 'owner-demo', route: kiosk, mock: false });
  expect(await screen.findByRole('heading', { name: 'Office wall' })).toBeVisible();
  const panel = await screen.findByRole('heading', { name: 'Activity', level: 1 });
  expect(panel.closest('[inert]')).toBeInTheDocument();
  expect(screen.queryByText('Work')).toBeNull();
  expect(screen.getByText('Panel is not connected yet.')).toBeVisible();
  expect(screen.queryByRole('navigation', { name: 'Main' })).toBeNull();
  expect(screen.queryByRole('link', { name: 'Display settings' })).toBeNull();
  expect(container.querySelector('.dash-display')).toHaveAttribute('data-wallpaper', 'dusk');
  expect(container.querySelectorAll('.dash-display-wallpaper .om-cz-wp')).toHaveLength(2);
  expect(spaces.mock.calls).toEqual([['GET', 'Bearer owner-demo']]);
});

it('refreshes the display pin and removes a Space when it is unpinned', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] });
  let saved = doc;
  const spaces = stubHub(() => saved);
  renderApp({ token: 'owner-demo', route: '/display/HDMI-A-1', mock: false });
  await screen.findByRole('heading', { name: 'Office wall' });
  expect(screen.getByRole('link', { name: 'Display settings' })).toHaveAttribute('href', '/settings/desktop');
  saved = { ...doc, display_pins: {} };
  await act(async () => { await vi.advanceTimersByTimeAsync(30_000); });
  expect(screen.getByText('No Space is pinned to this display.')).toBeVisible();
  expect(screen.queryByRole('heading', { name: 'Office wall' })).toBeNull();
  expect(spaces.mock.calls.map(([method]) => method)).toEqual(['GET', 'GET']);
});

it('omits panels that exceed the viewer’s role', async () => {
  stubHub(() => ({
    ...doc,
    spaces: doc.spaces.map(space => space.id === 'office'
      ? { ...space, slots: [{ active_tab: 0, tabs: ['network'] }] }
      : space),
  }));
  renderApp({ token: 'guest-demo', route: kiosk, mock: false });
  expect(await screen.findByText('This panel is unavailable for your account.')).toBeVisible();
  expect(screen.queryByRole('heading', { name: 'Network' })).toBeNull();
});

it('clears the display when the gateway revokes access to the pin', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] });
  let saved: SpacesDocument | number = doc;
  stubHub(() => saved);
  renderApp({ token: 'owner-demo', route: kiosk, mock: false });
  await screen.findByRole('heading', { name: 'Office wall' });
  saved = 403;
  await act(async () => { await vi.advanceTimersByTimeAsync(30_000); });
  await waitFor(() => expect(screen.queryByRole('heading', { name: 'Office wall' })).toBeNull());
  expect(screen.getByText('Display pins are unavailable for your account.')).toBeVisible();
});

it('does not fetch pins when the signed-in tab is locked', async () => {
  const spaces = stubHub();
  saveLock({ boxName: 'OneMind', waiting: 0 });
  renderApp({ token: 'owner-demo', route: kiosk, mock: false });
  expect(await screen.findByRole('button', { name: /unlock/i })).toBeVisible();
  expect(spaces).not.toHaveBeenCalled();
});
