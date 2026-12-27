// SPDX-License-Identifier: Apache-2.0
import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { makeActions } from '../api/fixtures';
import { MockApi } from '../api/mock';
import { renderApp } from '../test/helpers';

const labels = ['OneMind', 'Legacy', 'Apps', 'Home', 'OneMap', 'Approvals', 'Files', 'Market', 'Backups', 'Machines', 'Fabric', 'Trash'];

async function dock() {
  return screen.findByRole('navigation', { name: 'Main' });
}

async function enablePreview(user: ReturnType<typeof userEvent.setup>) {
  const toggle = await screen.findByRole('checkbox', { name: 'Spaces desktop' });
  expect(toggle).not.toBeChecked();
  await user.click(toggle);
  expect(toggle).toBeChecked();
}

afterEach(() => vi.restoreAllMocks());

it('leaves the regular desktop dock in place while the preview is off', async () => {
  renderApp({ token: 'owner-demo' });
  const main = within(await dock());
  expect(main.getByRole('button', { name: /screens and apps/ })).toBeInTheDocument();
  expect(main.getByRole('link', { name: 'Map' })).toBeInTheDocument();
  expect(main.queryByText('Legacy')).not.toBeInTheDocument();
  expect(main.queryByText('Fabric')).not.toBeInTheDocument();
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
  // The dock is dynamic: Settings, just closed, stays after the pins as a recent place (before the Trash).
  expect(shown.map((label) => label.textContent)).toEqual([...labels.slice(0, -1), 'Settings', 'Trash']);
  for (const label of shown) expect(label).toBeVisible();
  expect(within(main).getByRole('link', { name: 'OneMap' })).toHaveAttribute('href', '/map');
  expect(within(main).getByRole('link', { name: 'Trash' })).toHaveAttribute('href', '/files/trash');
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

it('puts the Apps tile right after Legacy, and the disc ring on the OneMind tile with no number', async () => {
  const user = userEvent.setup();
  renderApp({ token: 'owner-demo', route: '/settings/desktop' });
  await enablePreview(user);
  const main = await dock();
  await user.click(await screen.findByRole('button', { name: 'Close Settings' }));
  const names = Array.from(main.querySelectorAll('.dsk-dock-label'), (l) => l.textContent);
  expect(names.indexOf('Apps')).toBe(names.indexOf('Legacy') + 1);
  expect(within(main).getByRole('button', { name: 'Apps' })).toHaveAttribute('aria-haspopup', 'dialog');
  const disc = await within(main).findByRole('img', { name: /^OneMind\. / });
  expect(disc).toHaveAttribute('data-state');
  expect(disc.closest('a')?.textContent).toBe('OneMind');
});

it('opens one launcher from the dock and Alt+A over a focused window', async () => {
  const user = userEvent.setup();
  renderApp({ token: 'owner-demo', route: '/settings/desktop' });
  await enablePreview(user);
  const apps = within(await dock()).getByRole('button', { name: 'Apps' });
  const closeSettings = await screen.findByRole('button', { name: 'Close Settings' });

  await user.click(apps);
  expect(within(screen.getByRole('dialog', { name: 'Launcher' })).getByRole('searchbox')).toHaveFocus();
  expect(apps).toHaveAttribute('aria-expanded', 'true');
  await user.keyboard('{Escape}');
  expect(apps).toHaveFocus();
  expect(closeSettings).toBeVisible();

  closeSettings.focus();
  await user.keyboard('{Alt>}[KeyA]{/Alt}');
  const launcher = within(screen.getByRole('dialog', { name: 'Launcher' }));
  expect(launcher.getByRole('searchbox')).toHaveFocus();
  const recent = launcher.getByRole('region', { name: 'Recent' });
  expect(within(recent).getByRole('link', { name: 'Settings' })).toHaveAttribute('href', '/settings');
  await user.keyboard('{Escape}');
  expect(closeSettings).toHaveFocus();

  await user.keyboard('{Alt>}[KeyA]{/Alt}');
  await user.type(launcher.getByRole('searchbox'), 'Apps Space{Enter}');
  expect(await screen.findByRole('button', { name: 'Close Apps' })).toBeVisible();
  expect(screen.queryByRole('dialog', { name: 'Launcher' })).not.toBeInTheDocument();
});
