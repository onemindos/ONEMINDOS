// SPDX-License-Identifier: Apache-2.0
import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { SpacesDocument } from '@onemind/sdk';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../../test/helpers';
import type { Space } from './model';

const scopedSpace = (id: string, name: string, place_id: string | null): Space => ({
  id, name, place_id, kind: 'panels', layout: 'one', split: 0.5, wallpaper: 'default',
  slots: [{ tabs: ['projects'], active_tab: 0 }],
});
const projects = [
  { id: 'prj_plants', name: 'Check irrigation', place_id: 'greenhouse', ai_access: 'none' },
  { id: 'prj_stock', name: 'Count stock', place_id: 'warehouse', ai_access: 'none' },
  { id: 'prj_unsorted', name: 'Plan the next quarter', place_id: null, ai_access: 'none' },
];

function mount({ denyProjects = false, route = '/' } = {}) {
  let version = 1;
  let doc: SpacesDocument = {
    version: 1, classic_desktop: false, active_space_id: 'greenhouse-space',
    display_pins: { 'HDMI-A-1': 'warehouse-space' },
    spaces: [
      scopedSpace('greenhouse-space', 'Greenhouse desk', 'greenhouse'),
      scopedSpace('warehouse-space', 'Warehouse desk', 'warehouse'),
      scopedSpace('all-work', 'All work', null),
      scopedSpace('old-site', 'Old site', 'gone'),
    ],
  };
  const fetch = vi.fn(async (input: string, init?: RequestInit) => {
    const path = new URL(input).pathname;
    if (path === '/v1/me/spaces') {
      if (init?.method === 'PUT') {
        if (new Headers(init.headers).get('if-match') !== `"${version}"`) return Response.json({}, { status: 412 });
        doc = JSON.parse(String(init.body)) as SpacesDocument;
        version++;
      }
      return Response.json(doc, { headers: { etag: `"${version}"` } });
    }
    if (path === '/v1/sites') return Response.json([
      { id: 'greenhouse', name: 'Greenhouse' }, { id: 'warehouse', name: 'Warehouse' },
    ]);
    if (path === '/v1/builtin-apps') return Response.json([
      { id: 'projects', name: 'Projects', route: '/work', state: 'existing' },
    ]);
    if (path === '/v1/work/projects') return denyProjects
      ? Response.json({ error: 'permission_denied' }, { status: 403 })
      : Response.json(projects);
    const project = projects.find(project => path === `/v1/work/projects/${project.id}`);
    if (project) return Response.json(project);
    return Response.json([], { status: path.startsWith('/v1/work/') ? 200 : 404 });
  });
  vi.stubGlobal('fetch', fetch);
  renderApp({ token: 'owner-demo', route, mock: false });
  return { user: userEvent.setup(), fetch };
}

afterEach(() => vi.unstubAllGlobals());

it('filters the saved Projects panel by each Space place and keeps All places available', async () => {
  const { user, fetch } = mount();
  const pane = within(await screen.findByRole('region', { name: 'Panel 1' }));
  expect(await pane.findByRole('heading', { name: 'Projects at Greenhouse' })).toBeVisible();
  expect(await pane.findByRole('option', { name: 'Check irrigation' })).toBeVisible();
  expect(pane.queryByRole('option', { name: 'Count stock' })).toBeNull();
  expect(pane.getByText('1 project has no assigned place.')).toBeVisible();
  expect(fetch.mock.calls.some(([input]) => new URL(input).pathname === '/v1/work/projects/prj_stock')).toBe(false);

  async function openSpace(name: RegExp) {
    const desk = within(screen.getByRole('region', { name: 'Spaces desktop' }));
    await user.click(desk.getByRole('button', { name: 'Spaces' }));
    await user.click(within(screen.getByRole('dialog', { name: 'Spaces' })).getByRole('button', { name }));
  }

  await openSpace(/^Warehouse desk/);
  expect(await pane.findByRole('heading', { name: 'Projects at Warehouse' })).toBeVisible();
  expect(await pane.findByRole('option', { name: 'Count stock' })).toBeVisible();
  expect(pane.queryByRole('option', { name: 'Check irrigation' })).toBeNull();

  await openSpace(/^All work/);
  expect(await pane.findByText('All places')).toBeVisible();
  expect(await pane.findAllByRole('option')).toHaveLength(3);
  expect(pane.getByRole('option', { name: 'Plan the next quarter' })).toBeVisible();

  await openSpace(/^Old site/);
  expect(await pane.findByText('This Space place is unavailable.')).toBeVisible();
  expect(pane.queryByRole('combobox', { name: 'Project' })).toBeNull();
});

it('preserves the Projects place when opening the panel as a window', async () => {
  const { user } = mount();
  await user.click(await screen.findByRole('button', { name: 'Pop out Projects' }));
  const win = within(await screen.findByRole('region', { name: 'Projects' }));
  expect(await win.findByRole('heading', { name: 'Projects at Greenhouse' })).toBeVisible();
  expect(await win.findByRole('option', { name: 'Check irrigation' })).toBeVisible();
  expect(win.queryByRole('option', { name: 'Count stock' })).toBeNull();
});

it('shows a denied Projects list without reading any project details', async () => {
  const { fetch } = mount({ denyProjects: true });
  expect(await screen.findByText('Projects are unavailable for this account.')).toBeVisible();
  expect(fetch.mock.calls.some(([input]) => new URL(input).pathname.startsWith('/v1/work/projects/'))).toBe(false);
});

it('uses the pinned Space place on a display', async () => {
  mount({ route: '/display/HDMI-A-1' });
  const pane = within(await screen.findByRole('region', { name: 'Panel 1' }));
  expect(await pane.findByRole('heading', { name: 'Projects at Warehouse' })).toBeVisible();
  expect(await pane.findByRole('option', { name: 'Count stock' })).toBeVisible();
  expect(pane.queryByRole('option', { name: 'Check irrigation' })).toBeNull();
});

it('keeps the built-in Projects app link on Work', async () => {
  mount({ route: '/apps/projects' });
  expect(await screen.findByRole('heading', { name: 'Work' })).toBeVisible();
  expect(await screen.findByRole('heading', { name: 'Tasks' })).toBeVisible();
});
