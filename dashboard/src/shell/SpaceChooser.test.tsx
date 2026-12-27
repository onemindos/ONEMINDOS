// SPDX-License-Identifier: Apache-2.0
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../test/helpers';
import { openSpaceChooser, openSpaceMenu, spaceName } from '../test/spacesHub';
import type { Space, SpacesDocument } from './spaces/model';

afterEach(() => vi.unstubAllGlobals());

it('switches Spaces from the menu bar beside a front window, in the menu and in the chooser', async () => {
  const space: Space = { id: 'work', name: 'Work', place_id: null, kind: 'panels', layout: 'one', split: 0.5, wallpaper: 'default', slots: [] };
  let doc: SpacesDocument = { version: 1, classic_desktop: false, active_space_id: 'work',
    spaces: [{ ...space, id: 'overview', name: 'Overview' }, space] };
  let revision = 0;
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url).pathname;
    if (path === '/v1/sites') return Response.json([]);
    if (path !== '/v1/me/spaces') return Response.json({ error: 'not_found' }, { status: 404 });
    if (init?.method === 'PUT') {
      if (new Headers(init.headers).get('if-match') !== `"${revision}"`) return Response.json({ error: 'stale_precondition' }, { status: 412 });
      doc = JSON.parse(String(init.body)) as SpacesDocument;
      revision += 1;
    }
    return Response.json(doc, { headers: { etag: `"${revision}"` } });
  }));

  const user = userEvent.setup();
  renderApp({ token: 'owner-demo', route: '/settings/desktop', mock: false });
  const toggle = await screen.findByRole('checkbox', { name: 'Spaces desktop' });
  if (!(toggle as HTMLInputElement).checked) await user.click(toggle);
  await user.click(await screen.findByRole('button', { name: 'Close Settings' }));

  const desk = within(await screen.findByRole('region', { name: 'Spaces desktop' }));
  await user.click((await openSpaceMenu(user)).getByRole('button', { name: 'Customize this Space' }));
  const name = within(screen.getByRole('dialog', { name: 'Customize space' })).getByRole('textbox', { name: 'Name' });
  await user.clear(name);
  await user.type(name, 'Workshop');
  await user.tab();
  await user.keyboard('{Escape}');
  await waitFor(() => expect(doc.spaces[1]?.name).toBe('Workshop'));

  await user.click((await openSpaceMenu(user)).getByRole('button', { name: 'Add a panel' }));
  await user.click(within(screen.getByRole('dialog', { name: 'Choose a panel' })).getByRole('button', { name: 'Approvals' }));
  await user.click(desk.getByRole('button', { name: 'Pop out Approvals' }));
  expect(await screen.findByRole('button', { name: 'Approvals window menu' })).toBeVisible();

  spaceName('Workshop').focus();
  await user.keyboard('{Enter}');
  const menu = screen.getByRole('group', { name: 'Space menu' });
  expect(menu).toContainElement(document.activeElement as HTMLElement);
  expect(within(menu).getByRole('button', { name: /Workshop/ })).toHaveAttribute('aria-pressed', 'true');
  await user.keyboard('{Escape}');
  expect(spaceName('Workshop')).toHaveFocus();
  await user.click((await openSpaceMenu(user)).getByRole('button', { name: /Overview/ }));
  expect(spaceName('Overview')).toBeVisible();
  await waitFor(() => expect(doc.active_space_id).toBe('overview'));

  await user.keyboard('{Alt>}1{/Alt}');
  expect(spaceName('Workshop')).toBeVisible();
  // Every Space keeps its own windows: the app is still open where the person left it.
  expect(await screen.findByRole('region', { name: 'Approvals' })).toBeVisible();

  // The chooser with the pictures stays at its address.
  const picker = await openSpaceChooser(user);
  expect(screen.getByRole('dialog', { name: 'Spaces' })).toContainElement(document.activeElement as HTMLElement);
  expect(picker.getByRole('button', { name: /Workshop/ })).toHaveAttribute('aria-pressed', 'true');
  await user.click(picker.getByRole('button', { name: /Overview/ }));
  expect(spaceName('Overview')).toBeVisible();
});
