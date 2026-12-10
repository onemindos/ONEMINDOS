// SPDX-License-Identifier: Apache-2.0
import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { SpacesDocument } from '@onemind/sdk';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../../test/helpers';

async function openPropertyKit(token: 'owner-demo' | 'adult-demo', denied = false) {
  let revision = 1;
  let document: SpacesDocument = { version: 1, classic_desktop: false, active_space_id: 'work', spaces: [
    { id: 'work', name: 'Work', place_id: null, kind: 'panels', layout: 'one', split: 0.5, wallpaper: 'default', slots: [] },
  ] };
  vi.stubGlobal('fetch', vi.fn(async (input: string, init?: RequestInit) => {
    const path = new URL(input).pathname;
    if (path === '/v1/me/spaces') {
      if (init?.method === 'PUT') {
        document = JSON.parse(String(init.body));
        revision++;
      }
      return Response.json(document, { headers: { etag: `"${revision}"` } });
    }
    if (path === '/v1/sites') return Response.json([
      { id: 'cottage', name: 'Cottage' },
      { id: 'studio', name: 'Studio' },
    ]);
    if (path === '/v1/work/projects') {
      if (denied) return Response.json({ code: 'permission_denied', message: 'Forbidden' }, { status: 403 });
      const projects = [{ id: 'prj_cottage', name: 'Roof repairs', place_id: 'cottage', ai_access: 'none' }];
      if (new Headers(init?.headers).get('authorization') === 'Bearer owner-demo') {
        projects.push({ id: 'prj_studio', name: 'Electrical inspection', place_id: 'studio', ai_access: 'none' });
      }
      return Response.json(projects);
    }
    return Response.json({}, { status: 404 });
  }));
  renderApp({ token, route: '/', mock: false });
  const user = userEvent.setup();
  const desktop = within(await screen.findByRole('region', { name: 'Spaces desktop' }));
  await user.click(desktop.getByRole('button', { name: 'Spaces' }));
  await user.click(within(screen.getByRole('dialog', { name: 'Spaces' })).getByRole('button', { name: 'New space' }));
  await user.click(within(screen.getByRole('dialog', { name: 'New space' }))
    .getByRole('button', { name: /^Real Estate & Investments/ }));
  return within(await desktop.findByRole('region', { name: 'Panel 1' }));
}

afterEach(() => vi.unstubAllGlobals());

it('shows both linked properties for the owner and marks missing finance figures', async () => {
  const panel = await openPropertyKit('owner-demo');
  expect(await panel.findByRole('link', { name: 'Cottage' })).toHaveAttribute('href', '/map?site=cottage');
  expect(panel.getByRole('link', { name: 'Studio' })).toHaveAttribute('href', '/map?site=studio');
  expect(panel.getByText('Electrical inspection')).toBeVisible();
  expect(panel.getByText('Finance figures are unavailable for this Space.')).toBeVisible();
  expect(panel.queryByText(/\$0/)).toBeNull();
});

it('shows only the property linked to a project the signed-in member can read', async () => {
  const panel = await openPropertyKit('adult-demo');
  expect(await panel.findByRole('link', { name: 'Cottage' })).toBeVisible();
  expect(panel.getByText('Roof repairs')).toBeVisible();
  expect(panel.queryByText('Studio')).toBeNull();
  expect(panel.queryByText('Electrical inspection')).toBeNull();
});

it('shows a permission error without listing any site when the projects read is denied', async () => {
  const panel = await openPropertyKit('adult-demo', true);
  expect(await panel.findByRole('status')).toHaveTextContent(/not allowed to see/i);
  expect(panel.queryByRole('link', { name: 'Cottage' })).toBeNull();
  expect(panel.queryByRole('link', { name: 'Studio' })).toBeNull();
});
