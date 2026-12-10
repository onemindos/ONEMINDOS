// SPDX-License-Identifier: Apache-2.0
import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../test/helpers';
import { newSpacesDocument, spacesResponse } from '../test/spacesHub';

afterEach(() => vi.unstubAllGlobals());

function hub() {
  let doc = newSpacesDocument();
  let projects = Response.json([
    { id: 'plan', name: 'Plan' },
    { id: 'launch', name: 'Launch' },
    { id: 'shipped', name: 'Shipped' },
    { id: 'untasked', name: 'Untasked' },
  ]);
  let failSecondPage = false;
  const calls: { path: string; method: string }[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const { pathname, searchParams } = new URL(url);
    const method = init?.method ?? 'GET';
    calls.push({ path: pathname, method });
    if (pathname === '/v1/me/spaces') {
      if (method === 'PUT') doc = JSON.parse(String(init?.body));
      return spacesResponse(doc);
    }
    if (pathname === '/v1/work/projects') return projects.clone();
    if (pathname === '/v1/work/tasks') {
      if (searchParams.get('view') !== 'all') return Response.json([]);
      if (searchParams.has('cursor')) {
        expect(searchParams.get('cursor')).toBe('launch/t-2');
        if (failSecondPage) return Response.json({ error: 'permission_denied' }, { status: 403 });
        return Response.json([
          { project_id: 'launch', status: 'todo' },
          { project_id: 'shipped', status: 'done' },
          { project_id: 'private', status: 'done' },
        ]);
      }
      return Response.json([{ project_id: 'plan', status: 'todo' }, { project_id: 'launch', status: 'done' }], {
        headers: { Link: '</v1/work/tasks?view=all&limit=100&cursor=launch%2Ft-2>; rel="next"' },
      });
    }
    if (pathname === '/v1/sites') return Response.json([]);
    return Response.json({ error: 'not_found' }, { status: 404 });
  }));
  return {
    calls,
    denyProjects: () => { projects = Response.json({ error: 'permission_denied' }, { status: 403 }); },
    denySecondPage: () => { failSecondPage = true; },
    emptyProjects: () => { projects = Response.json([]); },
  };
}

it('opens the Ventures kit with authorized projects grouped across all task pages', async () => {
  const gateway = hub();
  const user = userEvent.setup();
  renderApp({ token: 'owner-demo', route: '/', mock: false });
  await user.click(await screen.findByRole('button', { name: 'Spaces' }));
  await user.click(within(screen.getByRole('dialog', { name: 'Spaces' })).getByRole('button', { name: 'New space' }));
  await user.click(within(screen.getByRole('dialog', { name: 'New space' })).getByRole('button', { name: /^Ventures/ }));
  const panel = within(await screen.findByRole('region', { name: 'Venture stages' }));
  expect(await panel.findByRole('region', { name: 'Unclassified' })).toHaveTextContent('Untasked');
  expect(panel.getByRole('region', { name: 'To do' })).toHaveTextContent('Plan');
  expect(panel.getByRole('region', { name: 'In progress' })).toHaveTextContent('Launch');
  expect(panel.getByRole('region', { name: 'Done' })).toHaveTextContent('Shipped');
  expect(panel.queryByText('private')).not.toBeInTheDocument();
  expect(await screen.findByRole('button', { name: 'Edit project' })).toBeVisible();
  expect(gateway.calls.filter(call => call.path.startsWith('/v1/work')).every(call => call.method === 'GET')).toBe(true);

  gateway.denySecondPage();
  await user.click(panel.getByRole('button', { name: 'Refresh' }));
  expect(await panel.findByText('Your account does not have access to venture stages.')).toBeVisible();
  expect(panel.queryByText('Launch')).not.toBeInTheDocument();
});

it.each([
  ['denied', 'Your account does not have access to venture stages.'],
  ['empty', 'No Work projects are available to your account.'],
])('skips task reads when the project list is %s', async (access, message) => {
  const gateway = hub();
  if (access === 'denied') gateway.denyProjects();
  else gateway.emptyProjects();
  renderApp({ token: 'adult-demo', route: '/ventures', mock: false });
  const panel = within(await screen.findByRole('region', { name: 'Venture stages' }));
  expect(await panel.findByText(message)).toBeVisible();
  expect(panel.queryByRole('list')).not.toBeInTheDocument();
  expect(gateway.calls.some(call => call.path === '/v1/work/tasks')).toBe(false);
});
