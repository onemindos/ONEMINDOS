// SPDX-License-Identifier: Apache-2.0
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { PhonesCard } from './PhonesCard';

const state = vi.hoisted(() => ({ mock: false }));
vi.mock('../session', () => ({ useSignedIn: () => ({ token: 'fixture', mock: state.mock }), useSession: () => ({ signOut: vi.fn() }) }));
afterEach(() => { vi.unstubAllGlobals(); state.mock = false; });

const phone = { id: 'ph_1', label: 'Pixel 9', kind: 'phone', status: 'online', last_seen: new Date().toISOString(), battery_pct: 80, charging: false,
  storage_free_bytes: null, storage_total_bytes: null, network: 'wifi', position: null, lends: ['gps'], grants: [] };

function gateway(phones: unknown[], ask: () => Response = () => Response.json({ id: 'psr_1', phone_id: 'ph_1', sensor: 'gps', reason: 'x', requested_by: 'u', created_at: '', expires_at: '', state: 'pending' }, { status: 201 })) {
  const calls: { m: string; p: string; key: string | null; body?: unknown }[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const p = new URL(url).pathname;
    const h = new Headers(init?.headers);
    calls.push({ m: init?.method ?? 'GET', p, key: h.get('Idempotency-Key'), body: init?.body ? JSON.parse(String(init.body)) : undefined });
    if (p === '/v1/phone-nodes') return Response.json(phones);
    if (p === '/v1/phone-nodes/ph_1/sensor-requests') return ask();
    return Response.json({ error: 'not_found', message: 'no' }, { status: 404 });
  }));
  return calls;
}

it('says so when no phone has joined and draws nothing in demo mode', async () => {
  gateway([]);
  const { unmount } = render(<PhonesCard />);
  expect(await screen.findByText(/No phone has joined this box yet/)).toBeInTheDocument();
  unmount();
  state.mock = true;
  const { container } = render(<PhonesCard />);
  expect(container).toBeEmptyDOMElement();
});

it('asks for a lent sensor with a reason and a key, and says nothing is used until the phone allows it', async () => {
  const calls = gateway([phone]);
  const user = userEvent.setup();
  render(<PhonesCard />);
  expect(await screen.findByText('Pixel 9')).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Ask Pixel 9 for gps' }));
  const send = screen.getByRole('button', { name: 'Ask for gps' });
  expect(send).toBeDisabled();
  await user.type(screen.getByLabelText(/Why, in a sentence/), 'Find the truck');
  await user.click(send);
  expect(await screen.findByText(/Nothing is used until its person allows it on the phone/)).toBeInTheDocument();
  const post = calls.find((c) => c.m === 'POST');
  expect(post?.body).toEqual({ sensor: 'gps', reason: 'Find the truck' });
  expect(post?.key).toBeTruthy();
});

it('explains a refusal in words', async () => {
  gateway([phone], () => Response.json({ error: 'conflict', message: 'not lent' }, { status: 409 }));
  const user = userEvent.setup();
  render(<PhonesCard />);
  await user.click(await screen.findByRole('button', { name: 'Ask Pixel 9 for gps' }));
  await user.type(screen.getByLabelText(/Why, in a sentence/), 'x');
  await user.click(screen.getByRole('button', { name: 'Ask for gps' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('not lending that sensor');
});
