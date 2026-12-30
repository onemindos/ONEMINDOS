// SPDX-License-Identifier: Apache-2.0
// Settings > Notifications: the test button, the sources, a channel's edit and one notification in full (#1232).
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { ToastProvider } from '@onemind/ui';
import { afterEach, expect, it, vi } from 'vitest';
import { NotificationSettings } from './Inbox';

const notice = { id: 'n1', severity: 'info', topic: 'security', title: 'Test from OneMind', body: 'It works.', link: null, source: 'notify.test', action_id: null, alert_id: null, created_at: '2026-11-26T00:00:00Z', read_at: null };
const chan = { id: 'chn_1', kind: 'webhook', label: 'Garage hook', content_level: 'title', config: { url: 'https://x.example/h' }, verified: true, state: 'ok', last_error: null, owner_person_id: null, secret: null, created_at: '2026-11-26T00:00:00Z', updated_at: '2026-11-26T00:00:00Z' };
const source = { id: 'app:photos', kind: 'app', name: 'Photos', app_id: 'photos', topics: [{ id: 't1', topic: 'photos.backup', title: 'Backups' }], muted: false, muted_at: null, muted_by: null, muted_reason: null, posts_last_hour: 2 };
let role = 'owner';
const api = { notifications: async () => [notice], channels: async () => [chan], markRead: vi.fn() };
const signOut = vi.fn();
vi.mock('../session', () => ({
  useSession: () => ({ signOut }),
  useSignedIn: () => ({ token: 'owner-session', person: 'owner', principal: { id: 'owner', kind: 'person', role: 'owner' }, mock: false, api }),
}));
vi.mock('../shell/Shell', () => ({ useShell: () => ({ role }) }));
vi.mock('../data/hub', () => ({ useHub: () => ({ now: Date.parse('2026-11-26T00:05:00Z') }) }));
vi.mock('./TopicDeliverySettings', () => ({ TopicDeliverySettings: () => null }));
afterEach(() => { vi.unstubAllGlobals(); role = 'owner'; });

function gateway() {
  const fetch = vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    const path = new URL(String(url)).pathname;
    const method = init?.method ?? 'GET';
    if (path === '/v1/notifications/test' && method === 'POST') return Response.json({ notification_id: 'n9', results: [{ kind: 'inbox', id: 'n9', label: 'Dashboard inbox and desktop banner', delivered: true }, { kind: 'webhook', id: 'chn_1', label: 'Garage hook', delivered: false, error: 'connection refused' }] });
    if (path === '/v1/notifications/sources' && method === 'GET') return Response.json([source]);
    if (path === '/v1/notifications/sources/app%3Aphotos' || path === '/v1/notifications/sources/app:photos') return Response.json({ ...source, muted: true, muted_reason: 'owner' });
    if (path === '/v1/notifications/channels/chn_1' && method === 'PATCH') return Response.json({ ...chan, label: 'Garage' });
    if (path === '/v1/notifications/n1' && method === 'GET') return Response.json(notice);
    return Response.json({ error: 'not_found', message: path }, { status: 404 });
  });
  vi.stubGlobal('fetch', fetch);
  return fetch;
}
const mount = () => render(<MemoryRouter><ToastProvider><NotificationSettings /></ToastProvider></MemoryRouter>);
const sent = (fetch: ReturnType<typeof gateway>, method: string, path: string) => fetch.mock.calls.find(([u, i]) => (i?.method ?? 'GET') === method && decodeURIComponent(new URL(String(u)).pathname) === path);

it('sends a test and says which places got it', async () => {
  const fetch = gateway();
  mount();
  await userEvent.setup().click(await screen.findByRole('button', { name: 'Send a test notification' }));
  const list = await screen.findByRole('list', { name: 'Test results' });
  expect(within(list).getByText('Dashboard inbox and desktop banner')).toBeInTheDocument();
  expect(within(list).getByText('Not delivered')).toBeInTheDocument();
  expect(within(list).getByText('connection refused')).toBeInTheDocument();
  expect(sent(fetch, 'POST', '/v1/notifications/test')).toBeTruthy();
});

it('lists the sources and lets the owner mute one', async () => {
  const fetch = gateway();
  mount();
  const list = await screen.findByRole('list', { name: 'Notification sources' });
  expect(within(list).getByText('Photos')).toBeInTheDocument();
  expect(within(list).getByText(/2 in the last hour · Backups/)).toBeInTheDocument();
  await userEvent.setup().click(within(list).getByRole('button', { name: 'Mute Photos' }));
  await vi.waitFor(() => expect(sent(fetch, 'PUT', '/v1/notifications/sources/app:photos')).toBeTruthy());
  expect(JSON.parse(String(sent(fetch, 'PUT', '/v1/notifications/sources/app:photos')![1]!.body))).toEqual({ muted: true });
});

it('shows no mute button to anyone but the owner', async () => {
  role = 'adult';
  gateway();
  mount();
  const list = await screen.findByRole('list', { name: 'Notification sources' });
  expect(within(list).queryByRole('button')).toBeNull();
});

it('renames a channel and sets what it may carry', async () => {
  const fetch = gateway();
  mount();
  const u = userEvent.setup();
  await u.click(await screen.findByRole('button', { name: 'Edit Garage hook' }));
  const name = screen.getByLabelText('Name');
  await u.clear(name);
  await u.type(name, 'Garage');
  await u.selectOptions(screen.getByLabelText('What it may carry'), 'opaque');
  await u.click(screen.getByRole('button', { name: 'Save' }));
  await vi.waitFor(() => expect(sent(fetch, 'PATCH', '/v1/notifications/channels/chn_1')).toBeTruthy());
  expect(JSON.parse(String(sent(fetch, 'PATCH', '/v1/notifications/channels/chn_1')![1]!.body))).toEqual({ label: 'Garage', content_level: 'opaque' });
});

it('opens one notification in full', async () => {
  const fetch = gateway();
  mount();
  await userEvent.setup().click(await screen.findByRole('button', { name: 'Details: Test from OneMind' }));
  expect(await within(await screen.findByRole('dialog')).findByText('It works.')).toBeInTheDocument();
  expect(sent(fetch, 'GET', '/v1/notifications/n1')).toBeTruthy();
});
