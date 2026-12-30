// SPDX-License-Identifier: Apache-2.0
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { expect, it, vi } from 'vitest';
import { BarProvider } from './bar/barItem';
import { NotificationItem } from './bar/NotificationItem';
import { NeedsYouProvider } from './NeedsYou';
import { steadyNow } from '../lib/steadyClock';
import { NotificationBell } from '@onemind/ui';
import { NotificationRecovery } from './bar/NotificationRecovery';
import { notificationHubAvailable } from '../data/notificationPrivacy';

const signOut = vi.fn();
const api = { alerts: async () => [] };
vi.mock('../session', () => ({
  useSignedIn: () => ({ api, person: 'fixture', principal: { id: 'fixture' } }),
  useSession: () => ({ signOut }),
}));
vi.mock('../data/hub', () => ({
  useHub: () => ({ actions: { data: [], asked: { fetchedAt: steadyNow() } }, actionList: [] }),
}));

it('keeps other notifications and the read controls beside what needs the person, in one panel', async () => {
  const user = userEvent.setup();
  const mark = vi.fn();
  const notice = {
    id: 'release-ready',
    kind: 'update_applied' as const,
    severity: 'info' as const,
    source: 'Updates',
    title: 'Box updated',
    created: '2026-11-28T12:00:00Z',
    read: false,
    href: '/settings/updates',
  };
  render(<MemoryRouter><BarProvider><NeedsYouProvider>
    <NotificationItem now={Date.parse(notice.created)} timeZone="UTC"
      notices={{ items: [notice], covered: new Set(), state: 'ready', onRetry: vi.fn(), onOpen: vi.fn(), onSetRead: mark }} />
  </NeedsYouProvider></BarProvider></MemoryRouter>);

  await user.click(await screen.findByRole('button', { name: /nothing needs you$/ }));
  const needs = screen.getByRole('region', { name: 'Needs you' });
  expect(within(needs).getByText('Nothing needs you right now.')).toBeVisible();
  expect(within(needs).queryByText(notice.title)).toBeNull();
  const messages = within(screen.getByRole('region', { name: 'Messages' }));
  expect(messages.getByText(notice.title)).toBeVisible();
  await user.click(messages.getByRole('button', { name: `Clear ${notice.title}` }));
  expect(mark).toHaveBeenLastCalledWith([notice.id], true);
  await user.click(messages.getByRole('button', { name: 'Clear Updates' }));
  expect(mark).toHaveBeenCalledTimes(2);
});

it('keeps the privacy scope open when one routine poll is late', () => {
  expect(notificationHubAvailable({ state: 'late' })).toBe(true);
  expect(notificationHubAvailable({ state: 'silent' })).toBe(false);
  expect(notificationHubAvailable({ state: 'connecting', heldAt: 1 })).toBe(false);
});

it.each(['desktop', 'console'])('keeps keyboard recovery available in the %s notification panel', async (layout) => {
  const retry = vi.fn();
  const now = Date.now();
  const actions = { onOpen: vi.fn(), onSetRead: vi.fn(), onRetry: retry };
  render(<MemoryRouter><BarProvider>
    {layout === 'desktop'
      ? <NotificationItem now={now} timeZone="UTC" notices={{ ...actions, items: [], covered: new Set(), state: 'ready', privateHidden: true, alertsHref: '/alerts' }} />
      : <NotificationBell {...actions} now={now} items={[]} onReadAll={vi.fn()}
          unavailable={<NotificationRecovery onRetry={retry} alertsHref="/alerts" />} />}
  </BarProvider></MemoryRouter>);
  const user = userEvent.setup();
  const trigger = screen.getByRole('button', { name: /Notifications.*critical alert status unavailable/i });
  trigger.focus();
  await user.keyboard('{Enter}');
  const button = screen.getByRole('button', { name: 'Try again' });
  expect(button).toHaveFocus();
  expect(screen.getByRole('link', { name: 'All alerts' })).toHaveAttribute('href', '/alerts');
  await user.keyboard('{Enter}');
  expect(retry).toHaveBeenCalledOnce();
  await user.keyboard('{Escape}');
  expect(trigger).toHaveFocus();
});
