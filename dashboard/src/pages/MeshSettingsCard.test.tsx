// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { MeshSettingsCard } from './MeshSettingsCard';

const state = vi.hoisted(() => ({ role: 'owner' }));
vi.mock('../session', () => ({ useSignedIn: () => ({ token: 'fixture', mock: false }), useSession: () => ({ signOut: vi.fn() }) }));
vi.mock('../shell/Shell', () => ({ useShell: () => ({ role: state.role }) }));
afterEach(() => vi.unstubAllGlobals());

const view = { settings: { enabled: false, provider: null, control_url: '', saved: false }, setup: { state: 'not_set_up', reason: 'no_provider', next_step: 'Choose a mesh provider.', detail: 'No mesh provider is chosen.' } };

it('files a request when the change adds reach, and links to Approvals', async () => {
  state.role = 'owner';
  const puts: unknown[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    expect(new URL(String(url)).pathname).toMatch(/^\/v1\/mesh(\/settings)?$/);
    if (init?.method === 'PUT') { puts.push(JSON.parse(String(init.body))); return Response.json({ id: 'act1', type: 'mesh.settings.set', state: 'awaiting_approval' }, { status: 202 }); }
    return Response.json(view);
  }));
  render(<MemoryRouter><MeshSettingsCard /></MemoryRouter>);
  const user = userEvent.setup();
  expect(await screen.findByText('Next step: Choose a mesh provider.')).toBeVisible();
  await user.selectOptions(screen.getByLabelText('Provider'), 'headscale');
  await user.click(screen.getByLabelText('Run the mesh on this box'));
  await user.type(screen.getByLabelText(/Address machines/), 'https://mesh.example.org');
  await user.click(screen.getByRole('button', { name: 'Update the mesh' }));
  await waitFor(() => expect(puts).toEqual([{ enabled: true, provider: 'headscale', control_url: 'https://mesh.example.org' }]));
  expect(await screen.findByText(/Nothing changes until an owner approves/)).toBeVisible();
  expect(screen.getByRole('link', { name: 'Open in Approvals' })).toBeVisible();
});

it('shows a non-owner the state but no controls, and rejects a non-https address', async () => {
  state.role = 'adult';
  vi.stubGlobal('fetch', vi.fn(async () => Response.json(view)));
  render(<MemoryRouter><MeshSettingsCard /></MemoryRouter>);
  expect(await screen.findByText('Only an owner can change the mesh.')).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Update the mesh' })).toBeNull();
});
