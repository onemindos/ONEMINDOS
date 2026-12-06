// SPDX-License-Identifier: Apache-2.0
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { DevicesScreen } from './DevicesScreen';

vi.mock('../../session', () => ({
  useSignedIn: () => ({ token: 'fixture', mock: false, account: { role: 'owner' } }),
  useSession: () => ({ signOut: vi.fn() }),
}));
const device = (id: string, integration: string, name: string) => ({ id, kind: 'device', integration, type: 'robot', name, state: 'idle', battery: 64.2, position: null, simulated: false, commands: ['stop'], last_seen: new Date().toISOString() });
function gateway(integrations: unknown[], devices: unknown[]) {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const path = new URL(url).pathname;
    if (path === '/v1/integrations') return Response.json(integrations);
    if (path === '/v1/integrations/devices') return Response.json(devices);
    if (path === '/v1/integration-devices') return Response.json([]);
    return Response.json({ error: 'not_found', message: path }, { status: 404 });
  }));
}
afterEach(() => vi.unstubAllGlobals());
const show = () => render(<MemoryRouter><DevicesScreen /></MemoryRouter>);

it('says so when no integration has joined', async () => {
  gateway([], []);
  show();
  expect(await screen.findByText(/No integration has joined yet/)).toBeVisible();
});

it('lists each integration with its device count and shows only its own devices', async () => {
  gateway([{ id: 'rover-kit', name: 'Rover kit', devices: 1, simulated: false }, { id: 'sim', name: 'Simulator', devices: 1, simulated: true }],
    [device('d1', 'rover-kit', 'Yard rover'), device('d2', 'sim', 'Fake plane')]);
  show();
  const list = await screen.findByRole('list', { name: 'Integrations' });
  expect(within(list).getByText('Simulated')).toBeVisible();
  await userEvent.setup().click(within(list).getByRole('button', { name: 'Show the devices of Rover kit' }));
  const devices = await screen.findByRole('list', { name: 'Devices of Rover kit' });
  expect(within(devices).getByText('Yard rover')).toBeVisible();
  expect(within(devices).getByText(/battery 64%/)).toBeVisible();
  expect(screen.queryByText('Fake plane')).toBeNull();
});
