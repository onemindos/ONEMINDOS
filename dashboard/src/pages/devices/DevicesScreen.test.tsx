// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { DevicesScreen } from './DevicesScreen';

const state = vi.hoisted(() => ({ devices: [] as unknown[], posts: [] as { path: string; body: unknown }[] }));
vi.mock('../../session', () => ({
  useSignedIn: () => ({ token: 'fixture', mock: false, account: { role: 'owner' } }),
  useSession: () => ({ signOut: vi.fn() }),
}));

beforeEach(() => {
  state.devices = []; state.posts = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const u = new URL(url);
    if (u.pathname === '/v1/integration-devices') return Response.json(state.devices);
    if (u.pathname === '/v1/instance') return Response.json({ name: 'Home', version: '1' });
    if (u.pathname === '/v1/actions' && init?.method === 'POST') {
      state.posts.push({ path: u.pathname, body: JSON.parse(String(init.body)) });
      return Response.json({ id: 'act_1', state: 'awaiting_approval' }, { status: 201 });
    }
    return Response.json({ error: 'not_found', message: 'nope' }, { status: 404 });
  }));
});
afterEach(() => vi.unstubAllGlobals());

const show = () => render(<MemoryRouter><DevicesScreen /></MemoryRouter>);

describe('Devices', () => {
  it('says so, with no sample devices, when nothing has joined', async () => {
    show();
    expect(await screen.findByText('No devices yet')).toBeVisible();
  });

  it('lists a joined device with its age and marks a simulator, and asking for a stop only files an action', async () => {
    state.devices = [{ id: 'rover-1', name: 'Yard rover', type: 'robot', integration_id: 'sim-adapter', simulated: true, capabilities: ['stop'],
      health: 'ok', battery: 64, updated_at: new Date().toISOString(), fix: { lat: 45, lon: 10, heading: 180, speed: 1, at: new Date().toISOString() }, trail: [] }];
    show();
    expect(await screen.findByText('Yard rover')).toBeVisible();
    expect(screen.getByText('simulated')).toBeVisible();
    expect(screen.getByText(/heading 180°/)).toBeVisible();
    await userEvent.setup().click(screen.getByRole('button', { name: 'Ask it to stop' }));
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Stop for Yard rover is waiting for your approval.'));
    expect(state.posts[0]!.body).toMatchObject({ type: 'device.command', params: { device_id: 'rover-1', command: 'stop' } });
  });
});
