// SPDX-License-Identifier: Apache-2.0
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { expect, it, vi } from 'vitest';
import { NotificationBell } from '@onemind/ui';
import { NeedsYouMenu, NeedsYouProvider } from './NeedsYou';

const signOut = vi.fn();
vi.mock('../session', () => ({
  useSignedIn: () => ({ api: { alerts: async () => [] } }),
  useSession: () => ({ signOut }),
}));
vi.mock('../data/hub', () => ({
  useHub: () => ({ actions: { data: [] }, actionList: [] }),
}));

it('keeps other notifications and the read controls in the Spaces menu', async () => {
  const user = userEvent.setup();
  const mark = vi.fn();
  const markAll = vi.fn();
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
  render(<MemoryRouter><NeedsYouProvider><NeedsYouMenu bell={
    <NotificationBell items={[notice]} now={Date.parse(notice.created)} onSetRead={mark} onReadAll={markAll}
      trigger={{ label: 'Needs you', content: 'Needs you' }} />
  } /></NeedsYouProvider></MemoryRouter>);

  await user.click(await screen.findByRole('button', { name: 'Needs you · All fine' }));
  const drawer = screen.getByRole('dialog', { name: 'Needs you' });
  expect(within(drawer).queryByText(notice.title)).toBeNull();
  await user.keyboard('{Escape}');
  await user.click(screen.getByRole('button', { name: 'Notifications, 1 unread' }));
  expect(screen.getByText(notice.title)).toBeVisible();
  await user.click(screen.getByRole('button', { name: `Mark as read: ${notice.title}` }));
  expect(mark).toHaveBeenCalledWith([notice.id], true);
  await user.click(screen.getByRole('button', { name: 'Mark all read' }));
  expect(markAll).toHaveBeenCalledOnce();
});
