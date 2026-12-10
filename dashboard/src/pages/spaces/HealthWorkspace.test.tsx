// SPDX-License-Identifier: Apache-2.0
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../../test/helpers';
import { newSpacesDocument } from '../../test/spacesHub';
import type { Space, SpacesDocument } from '../../shell/spaces/model';

const health: Space = {
  id: 'health', name: 'Health', kind: 'panels', place_id: null, layout: 'one', split: 0.6, wallpaper: 'ripple',
  slots: [{ tabs: ['health'], active_tab: 0 }],
};

function mount(space: Space = health, token = 'owner-demo') {
  let doc = newSpacesDocument({ active_space_id: 'health', spaces: [space] });
  const writes: SpacesDocument[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    switch (new URL(url).pathname) {
      case '/v1/me/spaces':
        if (init?.method === 'PUT') {
          expect(new Headers(init.headers).get('if-match')).toBe(`"${writes.length + 1}"`);
          doc = JSON.parse(String(init.body)) as SpacesDocument;
          writes.push(doc);
        }
        return Response.json(doc, { headers: { ETag: `"${writes.length + 1}"` } });
      case '/v1/sites':
      case '/v1/alerts':
      case '/v1/series':
        return Response.json([]);
      case '/v1/usage':
        return Response.json({ nodes: [
          { node_id: 'dell', hostname: 'Dell', cpu_pct: 0, status: 'online', stale: false },
          { node_id: 'worker', hostname: 'Worker', status: 'stale', stale: true },
        ] });
      case '/v1/os/updates':
        return Response.json({ nodes: [], install: { available: false } });
      case '/v1/os/updates/history':
        return Response.json({ events: [], requests: [] });
      default:
        return Response.json({ error: 'permission_denied' }, { status: 403 });
    }
  }));
  renderApp({ route: '/', token, mock: false });
  return writes;
}

afterEach(() => vi.unstubAllGlobals());

it('opens live Health, Activity, OS updates and Approvals from the desktop and saves the layout', async () => {
  const writes = mount();
  const user = userEvent.setup();
  const dell = await screen.findByRole('row', { name: /^Dell\b/ });
  expect(within(dell).getByRole('meter', { name: 'CPU' })).toHaveAttribute('aria-valuetext', '0%');
  const worker = within(screen.getByRole('row', { name: /Worker/ }));
  expect(worker.getByText('Last report')).toBeVisible();
  expect(worker.queryByRole('meter', { name: 'CPU' })).toBeNull();
  await user.click(screen.getByRole('button', { name: 'Use Health workspace layout' }));

  const activity = within(await screen.findByRole('region', { name: 'Panel 2' }));
  expect(await activity.findByRole('heading', { name: 'Activity' })).toBeVisible();
  const maintenance = within(await screen.findByRole('region', { name: 'Panel 3' }));
  expect(await maintenance.findByRole('heading', { name: 'OS updates' })).toBeVisible();
  await user.click(maintenance.getByRole('button', { name: 'Approvals' }));
  expect(await maintenance.findByRole('heading', { name: 'Approvals' })).toBeVisible();
  await waitFor(() => expect(writes.at(-1)?.spaces[0]).toMatchObject({
    ...health, layout: 'main-two', split: 0.66,
    slots: [{ tabs: ['health'] }, { tabs: ['activity'] }, { tabs: ['updates', 'approvals'], active_tab: 1 }],
  }));
});

it('keeps a customized Health Space as the owner arranged it', async () => {
  const writes = mount({ ...health, wallpaper: 'tide' });
  expect(await screen.findByRole('row', { name: /^Dell\b/ })).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Use Health workspace layout' })).toBeNull();
  expect(writes).toEqual([]);
});

it('offers a guest Health and Activity without inserting restricted maintenance tabs', async () => {
  const writes = mount(health, 'guest-demo');
  await userEvent.setup().click(await screen.findByRole('button', { name: 'Use Health workspace layout' }));
  expect(await screen.findByRole('region', { name: 'Panel 2' })).toBeVisible();
  expect(screen.queryByRole('region', { name: 'Panel 3' })).toBeNull();
  await waitFor(() => expect(writes[0]?.spaces[0]).toMatchObject({
    layout: 'two', slots: [{ tabs: ['health'] }, { tabs: ['activity'] }],
  }));
});
