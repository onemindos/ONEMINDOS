// SPDX-License-Identifier: Apache-2.0
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../../test/helpers';
import { newSpacesDocument } from '../../test/spacesHub';

const ARCHIVE = 'prj_00000000000000000000000001';
const EDITORIAL = 'prj_00000000000000000000000002';
const SPACE = 'brand-content-00000000000000000000000002';
const projects = [
  { id: ARCHIVE, name: 'Archive', ai_access: 'none' },
  { id: EDITORIAL, name: 'Editorial', ai_access: 'none' },
];

afterEach(() => vi.unstubAllGlobals());

it('opens the chosen project and checks File permission before offering each asset link', async () => {
  let doc = newSpacesDocument({ active_space_id: 'home' });
  const requests: URL[] = [];
  const task = {
    project_id: EDITORIAL, labels: [], status: 'todo', dependencies: [], priority: 4, revision: 1,
    updated_at: '2026-12-10T07:00:00Z',
  };
  vi.stubGlobal('fetch', vi.fn(async (raw: string, init?: RequestInit) => {
    const url = new URL(raw, window.location.origin);
    const path = url.pathname;
    requests.push(url);
    if (path === '/v1/me/spaces') {
      if (init?.method === 'PUT') doc = JSON.parse(String(init.body)) as typeof doc;
      return Response.json(doc, { headers: { ETag: '"1"' } });
    }
    if (path === '/v1/work/projects') return Response.json(projects);
    const project = projects.find(row => path === `/v1/work/projects/${row.id}`);
    if (project) return Response.json(project);
    if (path === '/v1/work/tasks' && url.searchParams.get('project_id') === EDITORIAL) return Response.json([
      { ...task, id: 'a', title: 'Review flyer', body: 'Notes\n/files?root=shared&path=%2FFlyer.pdf' },
      { ...task, id: 'b', title: 'Review draft', body: '/files?root=shared&path=%2FSecret.pdf' },
    ]);
    if (path === '/v1/files/stat') return url.searchParams.get('path') === '/Flyer.pdf'
      ? Response.json({ root: 'shared', path: '/Flyer.pdf', name: 'Flyer.pdf', type: 'file', mtime: task.updated_at, size: 101 })
      : Response.json({ error: 'permission_denied', message: 'Denied' }, { status: 403 });
    if (path.startsWith('/v1/work/') || path === '/v1/sites') return Response.json([]);
    return Response.json({ error: 'not_found' }, { status: 404 });
  }));
  const user = userEvent.setup();
  renderApp({ route: '/work', mock: false, token: 'owner-demo' });
  await screen.findByRole('option', { name: 'Editorial' });
  await user.selectOptions(screen.getByRole('combobox', { name: 'Project' }), EDITORIAL);
  await user.click(await screen.findByRole('button', { name: 'Open Brand & Content for Editorial' }));

  const panel = within(await screen.findByRole('region', { name: 'Panel 1' }));
  expect(await panel.findByRole('heading', { name: 'Editorial' })).toBeVisible();
  expect(panel.getByText('Audience data is unavailable.')).toBeVisible();
  const allowed = within((await panel.findByText('Review flyer')).closest('li')!);
  const denied = within(panel.getByText('Review draft').closest('li')!);
  expect(requests.some(url => url.pathname === '/v1/files/stat')).toBe(false);
  await user.click(allowed.getByRole('button', { name: 'Check linked file' }));
  expect(await allowed.findByRole('link', { name: 'Open Flyer.pdf' })).toHaveAttribute('href', '/files?root=shared&path=%2FFlyer.pdf');
  await user.click(denied.getByRole('button', { name: 'Check linked file' }));
  expect(await denied.findByText('Linked file is unavailable for this account.')).toBeVisible();
  expect(denied.queryByRole('link')).toBeNull();
  await waitFor(() => expect(doc.active_space_id).toBe(SPACE));
  expect(doc.spaces.find(space => space.id === SPACE)?.slots.map(slot => slot.tabs)).toEqual([['brand-content'], ['files']]);
});
