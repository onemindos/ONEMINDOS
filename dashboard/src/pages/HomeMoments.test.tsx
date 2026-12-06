// SPDX-License-Identifier: Apache-2.0
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { HomeMoments } from './HomeMoments';

const state = vi.hoisted(() => ({ mock: false }));
vi.mock('../session', () => ({ useSignedIn: () => ({ token: 'fixture', mock: state.mock }), useSession: () => ({ signOut: vi.fn() }) }));
vi.mock('@onemind/ui', async (orig) => ({ ...(await orig<object>()), useToast: () => ({ show: vi.fn() }) }));
afterEach(() => { vi.unstubAllGlobals(); state.mock = false; });

const moment = { id: 'mom_1', app: 'calendar', kind: 'soon', ref: { kind: 'record', id: 'r1' }, title: 'Dentist', line: 'In 20 minutes', place: 'Town',
  class: 'timely', actions: [{ label: 'Open calendar', href: '/apps/calendar' }], created_at: '2026-12-03T10:00:00Z', expires_at: '2026-12-03T11:00:00Z', why: 'It starts within the hour.' };

function gateway(list: unknown[], settings = { muted: ['mail'], push_limit: 3, pushes_used: 1, push_window_resets_at: null },
  availability: { available: boolean; reason: string | null } = { available: true, reason: null }) {
  const calls: { m: string; p: string; body?: unknown }[] = [];
  let cur = { ...settings };
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const p = new URL(url).pathname;
    const m = init?.method ?? 'GET';
    calls.push({ m, p, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    if (p === '/v1/me/moments') return Response.json({ mode: 'calm', moments: list, held: 2, more: 0, ...availability });
    if (p === '/v1/me/moments/settings' && m === 'PUT') { cur = { ...cur, ...JSON.parse(String(init?.body)) }; return Response.json(cur); }
    if (p === '/v1/me/moments/settings') return Response.json(cur);
    if (p === '/v1/me/moments/mom_1/dismiss') return Response.json(cur);
    return Response.json({ error: 'not_found', message: 'no' }, { status: 404 });
  }));
  return calls;
}

it('shows the rail with its rule, and a calm empty state when nothing needs you', async () => {
  gateway([moment]);
  const { unmount } = render(<MemoryRouter><HomeMoments /></MemoryRouter>);
  expect(await screen.findByText('Dentist')).toBeInTheDocument();
  expect(screen.getByText('It starts within the hour.')).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Open calendar' })).toHaveAttribute('href', '/apps/calendar');
  expect(screen.getByText(/2 held back by calm mode/)).toBeInTheDocument();
  unmount();
  gateway([]);
  render(<MemoryRouter><HomeMoments /></MemoryRouter>);
  expect(await screen.findByText(/Nothing needs you right now \(calm mode\)/)).toBeInTheDocument();
});

it('dismisses by scope and edits the push limit and the muted list', async () => {
  const calls = gateway([moment]);
  const user = userEvent.setup();
  render(<MemoryRouter><HomeMoments /></MemoryRouter>);
  await user.click(await screen.findByRole('button', { name: 'Fewer like Dentist' }));
  expect(calls.find((c) => c.p === '/v1/me/moments/mom_1/dismiss')?.body).toEqual({ scope: 'kind' });
  await user.click(screen.getByRole('button', { name: 'Moment settings' }));
  const settings = await screen.findByRole('region', { name: 'Moment settings' });
  expect(within(settings).getByText(/Used today: 1 of 3/)).toBeInTheDocument();
  await user.selectOptions(within(settings).getByRole('combobox'), '1');
  expect(calls.filter((c) => c.m === 'PUT').at(-1)?.body).toEqual({ muted: ['mail'], push_limit: 1 });
  await user.click(within(settings).getByRole('button', { name: 'Stop muting mail' }));
  expect(calls.filter((c) => c.m === 'PUT').at(-1)?.body).toEqual({ muted: [], push_limit: 1 });
});

it('says why the rail is empty when nothing on the box offers moments (alpha truth batch)', async () => {
  const reason = 'Moments are not available on this box yet, because no app on this box offers moments yet; the rail stays empty until one does.';
  gateway([], undefined, { available: false, reason });
  render(<MemoryRouter><HomeMoments /></MemoryRouter>);
  expect(await screen.findByText(reason)).toBeInTheDocument();
  expect(screen.queryByText(/Nothing needs you right now/)).toBeNull(); // not a calm box: nothing could ever arrive
  expect(screen.queryByRole('button', { name: 'Moment settings' })).toBeNull();
});

it('draws nothing in demo mode instead of inventing moments', () => {
  state.mock = true;
  const { container } = render(<MemoryRouter><HomeMoments /></MemoryRouter>);
  expect(container).toBeEmptyDOMElement();
});
