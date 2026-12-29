// SPDX-License-Identifier: Apache-2.0
import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { makeActions } from '../api/fixtures';
import { MockApi } from '../api/mock';
import { renderApp } from '../test/helpers';
import { fitSpacesDock } from './SpacesDock';
import { routeFor } from './wm/ScreenRoutes';

const labels = ['Legacy', 'Apps', 'Home', 'OneMap', 'Approvals', 'Files', 'Market', 'Backups', 'Fabric', 'Trash'];

async function dock() {
  return screen.findByRole('navigation', { name: 'Main' });
}

async function enablePreview(user: ReturnType<typeof userEvent.setup>) {
  const toggle = await screen.findByRole('checkbox', { name: 'Spaces desktop' });
  expect(toggle).not.toBeChecked();
  await user.click(toggle);
  expect(toggle).toBeChecked();
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

it('leaves the regular desktop dock in place while the preview is off', async () => {
  renderApp({ token: 'owner-demo' });
  const main = within(await dock());
  expect(main.getByRole('button', { name: /screens and apps/ })).toBeInTheDocument();
  expect(main.getByRole('link', { name: 'OneMap' })).toBeInTheDocument();
  expect(main.queryByText('Legacy')).not.toBeInTheDocument();
  expect(await main.findByRole('link', { name: 'Fabric' })).toBeInTheDocument(); // one app, so it stands in this dock too
  expect(main.queryByText('Trash')).not.toBeInTheDocument();
});

it('uses the demo dock order and labels when Spaces is enabled in Desktop settings', async () => {
  const user = userEvent.setup();
  renderApp({ token: 'owner-demo', route: '/settings/desktop' });
  await enablePreview(user);
  const main = await dock();
  expect(Array.from(main.querySelectorAll('.dsk-dock-label'), (label) => label.textContent))
    .toEqual([...labels.slice(0, -1), 'Settings', 'Trash']);
  await user.click(await screen.findByRole('button', { name: 'Close Settings' }));
  const shown = Array.from(main.querySelectorAll('.dsk-dock-label'));
  expect(shown.map((label) => label.textContent)).toEqual(labels);
  for (const label of shown) expect(label).toBeVisible();
  expect(within(main).getByRole('link', { name: 'OneMap' })).toHaveAttribute('href', '/map');
  expect(within(main).getByRole('link', { name: 'Trash' })).toHaveAttribute('href', '/files/trash');
  expect(within(main).getByRole('link', { name: 'Home' })).toHaveAttribute('href', routeFor('/home')?.screen.id === 'home' ? '/home' : '/');
  for (const link of within(main).getAllByRole('link')) {
    const path = link.getAttribute('href')!;
    expect(path === '/' || !!routeFor(path.split('?')[0]!), path).toBe(true);
  }
});

it('counts only awaiting approvals returned by the gateway client', async () => {
  const [waiting, ...decided] = makeActions(Date.now());
  vi.spyOn(MockApi.prototype, 'actions').mockResolvedValue([
    waiting!,
    { ...waiting!, id: 'another-pending-action' },
    ...decided,
  ]);
  const user = userEvent.setup();
  renderApp({ token: 'owner-demo', route: '/settings/desktop' });
  await enablePreview(user);
  const approvals = await within(await dock()).findByRole('link', { name: /^Approvals.*2 waiting$/ });
  expect(within(approvals).getByText('2')).toBeVisible();
});

it('opens Trash for an owner whose role was resolved by the gateway', async () => {
  const user = userEvent.setup();
  renderApp({ token: 'owner-demo', route: '/settings/desktop', knownRole: false });
  await enablePreview(user);
  const trash = await within(await dock()).findByRole('link', { name: 'Trash' });
  expect(trash).toHaveAttribute('href', '/files/trash');
  await user.click(trash);
  expect(await screen.findByRole('heading', { name: 'Trash' })).toBeVisible();
});

it('puts Apps right after Legacy, with one Fabric tile and the OneMind menu in the bar', async () => {
  const user = userEvent.setup();
  renderApp({ token: 'owner-demo', route: '/settings/desktop' });
  await enablePreview(user);
  const main = await dock();
  await user.click(await screen.findByRole('button', { name: 'Close Settings' }));
  const names = Array.from(main.querySelectorAll('.dsk-dock-label'), (l) => l.textContent);
  expect(names.indexOf('Apps')).toBe(names.indexOf('Legacy') + 1);
  expect(within(main).getByRole('link', { name: 'Apps' })).toHaveAttribute('href', '/spaces-apps');
  expect(within(main).queryByText('OneMind')).not.toBeInTheDocument();
  expect(within(main).getAllByRole('link', { name: 'Fabric' })).toHaveLength(1);
  expect(screen.getByRole('button', { name: 'OneMind menu' })).toBeVisible();
});

it('shrinks the tiles before moving any app into More', () => {
  expect(fitSpacesDock(1280, 10, 5)).toEqual({ tile: 60, pinned: 10, open: 5 });
  expect(fitSpacesDock(836, 10, 5)).toEqual({ tile: 50, pinned: 10, open: 5 });
  expect(fitSpacesDock(320, 10, 5)).toEqual({ tile: 44, pinned: 3, open: 1 });
});

it('opens the overflow from the keyboard, restores focus on Escape and keeps Trash outside', async () => {
  const user = userEvent.setup();
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} });
  const measure = HTMLElement.prototype.getBoundingClientRect;
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (this: HTMLElement) {
    return this.classList.contains('dsk-dock-space') ? new DOMRect(0, 0, 220, 0) : measure.call(this);
  });
  renderApp({ token: 'owner-demo', route: '/settings/desktop' });
  await enablePreview(user);
  const main = within(await dock());
  const more = main.getByRole('button', { name: 'More dock items' });
  expect(main.getByRole('link', { name: 'Trash' })).toBeVisible();
  expect(main.queryByRole('link', { name: 'Fabric' })).not.toBeInTheDocument();
  more.focus();
  await user.keyboard('{Enter}');
  const dialog = await screen.findByRole('dialog', { name: 'More dock items' });
  expect(within(dialog).getByRole('link', { name: 'Fabric' })).toBeVisible();
  expect(within(dialog).queryByRole('link', { name: 'Trash' })).not.toBeInTheDocument();
  await user.keyboard('{Escape}');
  expect(screen.queryByRole('dialog', { name: 'More dock items' })).not.toBeInTheDocument();
  expect(more).toHaveFocus();
  await user.keyboard('{Enter}');
  await user.click(within(await screen.findByRole('dialog', { name: 'More dock items' })).getByRole('link', { name: 'Fabric' }));
  expect(screen.queryByRole('dialog', { name: 'More dock items' })).not.toBeInTheDocument();
  expect(await screen.findByRole('region', { name: 'Fabric' })).toBeVisible();
});
