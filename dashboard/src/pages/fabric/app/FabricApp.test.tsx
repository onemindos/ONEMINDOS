// SPDX-License-Identifier: Apache-2.0
import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { renderApp, seriousViolations } from '../../../test/helpers';
import { mayOpen, PARTS, partOfThing, placeOf, thingPath } from './parts';

const side = async () => within(await screen.findByRole('navigation', { name: 'Fabric' }));

describe('where an address leads in Fabric', () => {
  it.each([
    ['/fabric', '', 'overview'], ['/onefleet', '', 'overview'], ['/nodes', '', 'computers'], ['/machines', '', 'virtual-machines'],
    ['/devices', '', 'devices'], ['/add-machine', '', 'add'], ['/migrate', '', 'add'], ['/control-hub', '', 'services'], ['/control-hub', '?tab=logs', 'logs'],
    ['/control-hub', '?tab=secrets', 'secrets'], ['/fabric/live', '', 'live'], ['/fabric/no-such-part', '', 'overview'],
  ])('%s%s opens %s', (path, search, part) => expect(placeOf(path, search).part.id).toBe(part));

  it('opens a joined thing under its own list', () => {
    expect(thingPath('vm:web server')).toBe('/fabric/joined/vm%3Aweb%20server');
    expect(placeOf(thingPath('vm:web server'))).toMatchObject({ part: { id: 'virtual-machines' }, thing: 'vm:web server' });
    expect(['node:a', 'vm:a', 'phone:a', 'app:a', 'mesh:a', 'device:a'].map(partOfThing)).toEqual(['computers', 'virtual-machines', 'phones', 'phones', 'phones', 'devices']);
    expect(placeOf('/fabric/joined/%E0%A4%A').thing).toBe('%E0%A4%A');
  });
});

// Nobody is offered a part the hub refuses them: a guest, a child and a teen have no monitoring:read.
describe('who is offered a part', () => {
  const everyone = ['live'];
  it.each(PARTS.map(part => [part.id, part] as const))('%s', (id, part) => {
    expect(mayOpen(part, 'pro', 'owner')).toBe(true);
    expect(mayOpen(part, 'pro', 'adult')).toBe(true);
    for (const role of ['guest', 'child', 'teen']) expect(mayOpen(part, 'simple', role)).toBe(everyone.includes(id));
    expect(mayOpen(part, 'unknown')).toBe(everyone.includes(id));
  });
});

it('is one window with a list of its parts, and old addresses open theirs in it', async () => {
  const user = userEvent.setup();
  const { container } = renderApp({ token: 'owner-demo', route: '/control-hub?tab=logs' });
  const list = await side();
  expect(list.getByRole('link', { name: 'Logs' })).toHaveAttribute('aria-current', 'page');
  expect(list.getAllByRole('link').map(link => link.textContent)).toEqual([
    'Add', 'Overview', 'Computers', 'Virtual machines', 'Phones', 'Devices', 'Apps and services', 'Messages', 'Live events', 'Logs', 'Secrets',
  ]);
  await user.click(list.getByRole('link', { name: 'Computers' }));
  expect(await screen.findByRole('heading', { level: 1, name: 'Computers' })).toBeVisible();
  await user.click((await side()).getByRole('link', { name: 'Virtual machines' }));
  expect(await screen.findByRole('heading', { level: 1, name: 'Virtual machines' })).toBeVisible();
  expect(screen.getAllByRole('region', { name: 'Fabric' })).toHaveLength(1);
  expect(await seriousViolations(container)).toEqual([]);
});

it.each(['guest-demo', 'child-demo'])('offers %s only the part they may read, and says no on any other address', async (token) => {
  const first = renderApp({ token, route: '/fabric' });
  expect((await side()).getAllByRole('link').map(link => link.textContent)).toEqual(['Live events']);
  expect(await screen.findByRole('heading', { level: 1, name: 'Live events' })).toBeVisible();
  first.unmount();
  renderApp({ token, route: '/fabric/secrets' });
  expect(await screen.findByText(/for the people who run this box/)).toBeVisible();
  expect(screen.queryByRole('combobox', { name: 'App' })).toBeNull();
});

it.each([['owner-demo', true], ['guest-demo', false], ['child-demo', false]])('About this box offers %s the way to Messages: %s', async (token, offered) => {
  renderApp({ token, route: '/settings/about' });
  expect(await screen.findByText('Plugin signing trust')).toBeVisible();
  expect(!!screen.queryByRole('link', { name: 'Open Messages in Fabric' })).toBe(offered);
});
