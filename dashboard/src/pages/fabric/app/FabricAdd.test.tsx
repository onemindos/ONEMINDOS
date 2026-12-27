// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { expect, it, vi } from 'vitest';
import type { PhonePairing } from '@onemind/ui';
import { App } from '../../../App';
import { MockApi } from '../../../api/mock';
import { SessionProvider } from '../../../session';
import { seriousViolations } from '../../../test/helpers';

const CODE = 'ABCD-EFGH-JKLM';
const pairing = (): PhonePairing => ({ payload: 'test-pairing-text', code: CODE, expiresAt: new Date(Date.now() + 600_000).toISOString(), ticketId: 't1' });

function setup(make: (() => Promise<PhonePairing | undefined>) | undefined, role: 'owner' | 'adult' = 'owner', route = '/fabric/add') {
  const api = Object.assign(new MockApi('owner-demo'), { createPhoneJoinTicket: make });
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  const view = render(<MemoryRouter initialEntries={[route]}><SessionProvider deps={{ mock: false, makeApi: () => api, knownPrincipal: () => ({ id: 'p1', kind: 'person', role }) }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return { ...view, user: userEvent.setup() };
}
const heading = () => screen.findByRole('heading', { level: 1, name: 'Add' });

it('offers each kind with the way that exists, and does not press like one where there is none', async () => {
  const { container } = setup(async () => pairing());
  await heading();
  expect(screen.getByRole('link', { name: /^Computer ?Make/ })).toHaveAttribute('href', '/add-machine');
  expect(screen.getByRole('link', { name: /^Virtual machine ?A computer/ })).toHaveAttribute('href', '/fabric/virtual-machines');
  expect(screen.getByRole('link', { name: /^Move from a cluster/ })).toHaveAttribute('href', '/migrate');
  expect(screen.getByRole('button', { name: /^Phone/ })).toBeEnabled();
  expect(screen.getByText(/Not connected yet: an integration/)).toBeVisible();
  expect(screen.queryByRole('button', { name: /^Device/ })).toBeNull();
  expect(screen.queryByRole('link', { name: /^Device ?A sensor/ })).toBeNull();
  expect(await seriousViolations(container)).toEqual([]);
});

it('makes a phone its code only when asked, and forgets it when closed', async () => {
  const make = vi.fn(async () => pairing());
  const { user } = setup(make);
  await heading();
  expect(make).not.toHaveBeenCalled();
  await user.click(screen.getByRole('button', { name: /^Phone/ }));
  const dialog = await screen.findByRole('dialog', { name: 'Add a phone' });
  expect(await within(dialog).findByRole('img', { name: 'Phone pairing QR code' })).toBeVisible();
  expect(within(dialog).getByText(CODE)).toBeVisible();
  expect(make).toHaveBeenCalledTimes(1);
  await user.click(within(dialog).getByRole('button', { name: 'Done' }));
  await waitFor(() => expect(screen.queryByText(CODE)).toBeNull());
});

it('never shows a code that arrives after the window was closed', async () => {
  let give!: (p: PhonePairing) => void;
  const { user } = setup(() => new Promise(resolve => { give = resolve; }));
  await heading();
  await user.click(screen.getByRole('button', { name: /^Phone/ }));
  const dialog = await screen.findByRole('dialog', { name: 'Add a phone' });
  await user.click(within(dialog).getAllByRole('button', { name: 'Close' }).at(-1)!);
  give(pairing());
  await new Promise(resolve => setTimeout(resolve, 50));
  expect(screen.queryByText(CODE)).toBeNull();
});

it('says so when the hub makes no code, refuses, or makes one that is over', async () => {
  const make = vi.fn<() => Promise<PhonePairing | undefined>>()
    .mockResolvedValueOnce(undefined).mockRejectedValueOnce(new Error('too many codes')).mockResolvedValueOnce({ ...pairing(), expiresAt: '2020-01-01T00:00:00Z' });
  const { user } = setup(make);
  await heading();
  for (const text of [/Not connected yet: this hub/, /too many codes/, /This code is over/]) {
    await user.click(screen.getByRole('button', { name: /^Phone/ }));
    const dialog = await screen.findByRole('dialog', { name: 'Add a phone' });
    expect(await within(dialog).findByText(text)).toBeVisible();
    expect(within(dialog).queryByRole('img')).toBeNull();
    await user.click(within(dialog).getAllByRole('button', { name: 'Close' }).at(-1)!);
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Add a phone' })).toBeNull());
  }
});

it.each([['an adult', 'adult' as const, async () => pairing(), /Only an owner/], ['a hub without the way', 'owner' as const, undefined, /this hub makes no code/]])('offers no phone code to %s', async (_, role, make, why) => {
  setup(make, role);
  await heading();
  expect(await screen.findByText(why)).toBeVisible();
  expect(screen.queryByRole('button', { name: /^Phone/ })).toBeNull();
});

it.each([['/add-machine', 'Add a machine'], ['/migrate', 'Move from a cluster']])('keeps %s as a way of its own inside Fabric', async (route, title) => {
  setup(async () => pairing(), 'owner', route);
  expect(await screen.findByRole('heading', { level: 1, name: title })).toBeVisible();
  expect(screen.getByRole('navigation', { name: 'Fabric' })).toBeVisible();
  expect(screen.getByRole('link', { name: 'Add something else' })).toHaveAttribute('href', '/fabric/add');
});
