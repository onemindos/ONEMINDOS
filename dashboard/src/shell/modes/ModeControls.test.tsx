// SPDX-License-Identifier: Apache-2.0
import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { ModeChip, ModeControls, ModeEffects } from './ModeControls';
import { HubModeProvider } from './hubMode';

const state = vi.hoisted(() => ({ enabled: true, mock: false, role: 'owner', now: 0, mode: 'calm', previous: 'calm', expiry: 0,
  writes: [] as string[], signOut: vi.fn() }));
vi.mock('../spacesPreview', () => ({ useSpacesPreview: () => ({ enabled: state.enabled }) }));
vi.mock('../Shell', () => ({ useShell: () => ({ role: state.role }) }));
vi.mock('../../data/hub', () => ({ useHub: () => ({ now: state.now }) }));
vi.mock('../../session', () => ({
  useSignedIn: () => ({ token: 'fixture', mock: state.mock, signOut: state.signOut }),
  useSession: () => ({ signOut: state.signOut }),
}));

beforeEach(() => {
  Object.assign(state, { enabled: true, mock: false, role: 'owner', now: Date.now(), mode: 'calm', previous: 'calm', expiry: 0, writes: [] });
  vi.stubGlobal('fetch', vi.fn(async (path: string, init?: RequestInit) => {
    if (new URL(path).pathname !== '/v1/instance/mode') return Response.json({}, { status: 404 });
    if (init?.method === 'PUT') {
      const { mode } = JSON.parse(String(init.body));
      state.writes.push(mode);
      if (mode === 'omni') {
        state.previous = state.mode;
        state.expiry = state.now + 30 * 60 * 1000;
      }
      state.mode = mode === 'end-omni' ? state.previous : mode;
    }
    return Response.json({ mode: state.mode, previous_mode: state.previous, observed_at: new Date(state.now).toISOString(),
      expires_at: state.mode === 'omni' ? new Date(state.expiry).toISOString() : null });
  }));
});
afterEach(() => vi.unstubAllGlobals());

const tree = () => <MemoryRouter><HubModeProvider><ModeChip /><ModeControls /><ModeEffects /></HubModeProvider></MemoryRouter>;

it('uses the hub mode, confirms Omni, draws its timer and frame, and restores Night', async () => {
  const user = userEvent.setup();
  const { container, rerender } = render(tree());
  expect(await screen.findByRole('link', { name: 'Mode: Calm' })).toBeVisible();
  await user.click(screen.getByRole('button', { name: /^Night/ }));
  expect(await screen.findByRole('link', { name: 'Mode: Night' })).toBeVisible();
  expect(container.querySelector('.dsk-night-veil')).not.toBeNull();
  await user.click(screen.getByRole('button', { name: /^Omni Emergency/ }));
  let confirm = screen.getByRole('dialog', { name: 'Activate Omni mode?' });
  await user.click(within(confirm).getByRole('button', { name: 'Cancel' }));
  expect(state.writes).toEqual(['night']);
  await user.click(screen.getByRole('button', { name: /^Omni Emergency/ }));
  confirm = screen.getByRole('dialog', { name: 'Activate Omni mode?' });
  await user.click(within(confirm).getByRole('button', { name: 'Activate Omni' }));
  const banner = await screen.findByRole('region', { name: 'Omni active' });
  expect(within(banner).getByRole('timer')).toHaveTextContent('30:00 left');
  expect(container.querySelector('.dsk-omni-frame')).not.toBeNull();
  state.now += 61_000;
  rerender(tree());
  expect(screen.getByRole('timer')).toHaveTextContent('28:59 left');
  await user.click(within(banner).getByRole('button', { name: 'End Omni' }));
  expect(await screen.findByRole('link', { name: 'Mode: Night' })).toBeVisible();
  expect(screen.queryByRole('region', { name: 'Omni active' })).toBeNull();
  expect(state.writes).toEqual(['night', 'omni', 'end-omni']);
});

it('clears the frame when the hub expiry passes, including for read-only viewers', async () => {
  Object.assign(state, { mode: 'omni', previous: 'focus', expiry: state.now + 60_000, role: 'adult' });
  const { rerender } = render(tree());
  const banner = await screen.findByRole('region', { name: 'Omni active' });
  expect(within(banner).queryByRole('button', { name: 'End Omni' })).toBeNull();
  expect(screen.getByRole('button', { name: /^Night/ })).toBeDisabled();
  state.now += 60_000;
  rerender(tree());
  expect(screen.queryByRole('region', { name: 'Omni active' })).toBeNull();
  expect(screen.getByRole('link', { name: 'Mode: Focus' })).toBeVisible();
});

it('makes no mode calls with preview disabled', async () => {
  state.enabled = false;
  await act(async () => { render(tree()); });
  expect(screen.queryByRole('link', { name: 'Mode' })).toBeNull();
  expect(fetch).not.toHaveBeenCalled();
});
