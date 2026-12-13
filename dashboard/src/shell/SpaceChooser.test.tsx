// SPDX-License-Identifier: Apache-2.0
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../test/helpers';
import type { Space, SpacesDocument } from './spaces/model';

afterEach(() => vi.unstubAllGlobals());

it('opens the saved Spaces chooser from the menu bar beside a front window', async () => {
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

  const switcher = (name: string) => screen.getByRole('link', { name: `Switch Spaces, current Space: ${name}` });
  const desk = within(await screen.findByRole('region', { name: 'Spaces desktop' }));
  await user.click(desk.getByRole('button', { name: 'Customize' }));
  const name = within(screen.getByRole('dialog', { name: 'Customize space' })).getByRole('textbox', { name: 'Name' });
  await user.clear(name);
  await user.type(name, 'Workshop');
  await user.tab();
  await user.keyboard('{Escape}');
  await waitFor(() => expect(doc.spaces[1]?.name).toBe('Workshop'));

  await user.click(desk.getAllByRole('button', { name: '+ Panel' })[0]!);
  await user.click(within(screen.getByRole('dialog', { name: 'Choose a panel' })).getByRole('button', { name: 'Approvals' }));
  await user.click(desk.getByRole('button', { name: 'Pop out Approvals' }));
  expect(await screen.findByRole('button', { name: 'Approvals window menu' })).toBeVisible();

  switcher('Workshop').focus();
  await user.keyboard('{Enter}');
  const picker = await screen.findByRole('dialog', { name: 'Spaces' });
  expect(picker).toContainElement(document.activeElement as HTMLElement);
  expect(within(picker).getByRole('button', { name: /Workshop/ })).toHaveAttribute('aria-pressed', 'true');
  await user.keyboard('{Escape}');
  expect(switcher('Workshop')).toHaveFocus();
  await user.click(switcher('Workshop'));
  await user.click(within(await screen.findByRole('dialog', { name: 'Spaces' })).getByRole('button', { name: /Overview/ }));
  expect(switcher('Overview')).toBeVisible();
  await waitFor(() => expect(doc.active_space_id).toBe('overview'));

  await user.keyboard('{Alt>}1{/Alt}');
  expect(switcher('Workshop')).toBeVisible();
});
