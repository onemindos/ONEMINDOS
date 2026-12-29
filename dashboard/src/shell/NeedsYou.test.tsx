// SPDX-License-Identifier: Apache-2.0
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { expect, it, vi } from 'vitest';
import { BarProvider } from './bar/barItem';
import { NotificationItem } from './bar/NotificationItem';
import { NeedsYouProvider } from './NeedsYou';
import { steadyNow } from '../lib/steadyClock';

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
