// SPDX-License-Identifier: Apache-2.0
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../../test/helpers';
import { newSpacesDocument } from '../../test/spacesHub';

const DUE = '2027-02-01T15:30:00Z';
afterEach(() => vi.unstubAllGlobals());

function gateway() {
  let doc = newSpacesDocument({ active_space_id: 'home' });
  const writes: string[] = [];
  const calls: string[] = [];
  const task = { id: 'task-one', title: 'Renew local permit', due_at: DUE, labels: ['renewal'], status: 'todo', body: 'Private reference text' };
  vi.stubGlobal('fetch', vi.fn(async (raw: string, init?: RequestInit) => {
    const url = new URL(raw, window.location.origin);
    const method = init?.method ?? 'GET';
    calls.push(url.pathname);
    if (method !== 'GET') writes.push(`${method} ${url.pathname}`);
    if (url.pathname === '/v1/me/spaces') {
      if (method === 'PUT') doc = JSON.parse(String(init?.body)) as typeof doc;
      return Response.json(doc, { headers: { ETag: '"1"' } });
    }
    if (url.pathname === '/v1/vault/credentials') return Response.json([]);
    if (url.pathname === '/v1/work/tasks' && url.searchParams.get('view') === 'inbox') {
      if (url.searchParams.get('cursor') === 'inbox/task-one') {
        return Response.json([{ ...task, id: 'task-two', title: 'Renew library card' }]);
      }
      return Response.json([
        task,
        { ...task, id: 'unlabeled', title: 'Regular task', labels: [] },
        { ...task, id: 'undated', title: 'Undated renewal', due_at: null },
        { ...task, id: 'closed', title: 'Completed renewal', status: 'done' },
      ], { headers: { Link: '</v1/work/tasks?view=inbox&cursor=inbox%2Ftask-one>; rel="next"' } });
    }
    return Response.json({ error: 'not_found' }, { status: 404 });
  }));
  return { calls, writes, get doc() { return doc; } };
}

it('puts dated personal renewal reminders next to Files without exposing their bodies', async () => {
  const fixture = gateway();
  const user = userEvent.setup();
  renderApp({ route: '/vault', mock: false, token: 'owner-demo' });
  await user.click(await screen.findByRole('button', { name: 'Open Sovereignty & Legal' }));
  const renewals = within(await screen.findByRole('region', { name: 'Panel 1' }));
  expect((await renewals.findByText(/Renew local permit/)).querySelector('time')).toHaveAttribute('datetime', DUE);
  expect(renewals.queryByText(/Regular task|Undated renewal|Completed renewal|Private reference text/)).toBeNull();
  expect(renewals.getByRole('link', { name: 'Open Work' })).toHaveAttribute('href', '/work');
  await user.click(renewals.getByRole('button', { name: 'Next page' }));
  expect(await renewals.findByText(/Renew library card/)).toBeVisible();
  expect(renewals.queryByText(/Renew local permit/)).toBeNull();
  await user.click(renewals.getByRole('button', { name: 'Previous page' }));
  expect(await renewals.findByText(/Renew local permit/)).toBeVisible();
  await waitFor(() => expect(fixture.doc.active_space_id).toBe('legal-renewals'));
  expect(fixture.doc.spaces.find(space => space.id === 'legal-renewals')?.slots.map(slot => slot.tabs)).toEqual([
    ['legal-renewals'], ['files'],
  ]);
  expect(fixture.writes).toEqual(['PUT /v1/me/spaces']);
});

it('does not request personal renewal records when an adult opens the panel route', async () => {
  const { calls } = gateway();
  renderApp({ route: '/legal-renewals', mock: false, token: 'adult-demo' });
  expect(await screen.findByText('Only an owner can view these renewal reminders.')).toBeVisible();
  expect(calls).not.toContain('/v1/work/tasks');
  expect(screen.queryByText(/Renew local permit/)).toBeNull();
});
