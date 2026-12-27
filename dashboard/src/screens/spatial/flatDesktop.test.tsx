// SPDX-License-Identifier: Apache-2.0
import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../../test/helpers';
import { openSpaceMenu } from '../../test/spacesHub';

afterEach(() => vi.unstubAllGlobals());

it('keeps unsupported XR out of Spaces and opens diagnostics from About', async () => {
  vi.stubGlobal('isSecureContext', true);
  const work = {
    id: 'work', name: 'Work', place_id: null, kind: 'panels', layout: 'one',
    split: 0.5, wallpaper: 'default', slots: [],
  };
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const path = new URL(url).pathname;
    if (path === '/v1/me/spaces') return Response.json({
      version: 1, active_space_id: work.id, classic_desktop: false, spaces: [work],
    }, { headers: { etag: '"0"' } });
    if (path === '/v1/sites') return Response.json([]);
    return Response.json({ error: 'not_found' }, { status: 404 });
  }));

  const user = userEvent.setup();
  const app = renderApp({ token: 'owner-demo', route: '/settings/desktop', mock: false });
  const toggle = await screen.findByRole('checkbox', { name: 'Spaces desktop' });
  if (!(toggle as HTMLInputElement).checked) await user.click(toggle);
  await user.click(await screen.findByRole('button', { name: 'Close Settings' }));
  await screen.findByRole('region', { name: 'Spaces desktop' });
  const dock = within(screen.getByRole('navigation', { name: 'Main' }));
  const xr = /spatial|headset|\b(?:AR|XR|VR)\b/i;
  expect(dock.queryByRole('link', { name: xr })).toBeNull();
  expect(dock.queryByRole('button', { name: xr })).toBeNull();
  await user.click((await openSpaceMenu(user)).getByRole('button', { name: 'Add a panel' }));
  const picker = within(await screen.findByRole('dialog', { name: 'Choose a panel' }));
  expect(picker.getByRole('button', { name: 'Approvals' })).toBeVisible();
  expect(picker.queryByRole('button', { name: xr })).toBeNull();
  app.unmount();

  renderApp({ token: 'owner-demo', route: '/settings/about', mock: false });
  await screen.findByText('No immersive modes available');
  await user.click(screen.getByRole('link', { name: 'Spatial diagnostics' }));
  expect(await screen.findByText('No session started.')).toBeVisible();
  expect(screen.getByRole('button', { name: 'Start VR test' })).toBeDisabled();
  expect(screen.getByRole('button', { name: 'Start AR test' })).toBeDisabled();
});
