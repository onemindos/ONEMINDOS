// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { SystemServices } from './SystemServices';

const state = vi.hoisted(() => ({ role: 'owner' }));
vi.mock('../session', () => ({ useSignedIn: () => ({ token: 'fixture', mock: false }), useSession: () => ({ signOut: vi.fn() }) }));
vi.mock('../shell/Shell', () => ({ useShell: () => ({ role: state.role }) }));
afterEach(() => vi.unstubAllGlobals());

const card = (unit: string, name: string, extra: Record<string, unknown> = {}) => ({ unit, known: true, name, description: `${name} does its job.`, restartable: true, risk: 'medium', installed: true, active_state: 'active', ...extra });
const view = { available: true, services: [card('onemind-gateway.service', 'Gateway'), card('onemind-boot.service', 'First boot', { restartable: false, risk: 'high' })] };

function hub(restart?: (body: unknown) => Response) {
  const calls: string[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const u = new URL(String(url));
    calls.push(`${init?.method ?? 'GET'} ${u.pathname}${u.search}`);
    if (u.pathname === '/v1/system/services') return Response.json(view);
    if (u.pathname.endsWith('/logs')) return new Response('line one\nline two', { headers: { 'content-type': 'text/plain' } });
    if (u.pathname.endsWith('/restart')) return restart ? restart(JSON.parse(String(init!.body))) : Response.json({ id: 'act7', type: 'system.service.restart', state: 'awaiting_approval' }, { status: 202 });
    return Response.json({}, { status: 404 });
  }));
  return calls;
}

it('lists services in plain words and offers restart only where the box allows it', async () => {
  state.role = 'owner';
  hub();
  render(<MemoryRouter><SystemServices /></MemoryRouter>);
  expect(await screen.findByText('Gateway')).toBeVisible();
  expect(screen.getByRole('button', { name: 'Request restart of Gateway' })).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Request restart of First boot' })).toBeNull();
  expect(screen.getByRole('button', { name: 'Logs of First boot' })).toBeVisible();
  expect(screen.queryByText(/onemind-gateway\.service/)).toBeNull(); // no internal unit names
});

it('shows the last log lines of a service', async () => {
  state.role = 'owner';
  const calls = hub();
  render(<MemoryRouter><SystemServices /></MemoryRouter>);
  await userEvent.setup().click(await screen.findByRole('button', { name: 'Logs of Gateway' }));
  expect(await screen.findByLabelText('Service log')).toHaveTextContent('line one line two');
  expect(calls).toContain('GET /v1/system/services/onemind-gateway.service/logs?tail=200');
});

it('files a restart request that waits in Approvals and links to it', async () => {
  state.role = 'owner';
  let body: unknown;
  hub((b) => { body = b; return Response.json({ id: 'act7', type: 'system.service.restart', state: 'awaiting_approval' }, { status: 202 }); });
  render(<MemoryRouter><SystemServices /></MemoryRouter>);
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Request restart of Gateway' }));
  const dialog = await screen.findByRole('alertdialog');
  expect(within(dialog).getByText(/feature stops for everyone/)).toBeVisible();
  await user.type(within(dialog).getByLabelText(/Why/), 'It hangs');
  await user.click(within(dialog).getByRole('button', { name: 'Send restart request' }));
  await waitFor(() => expect(body).toMatchObject({ reason: 'It hangs' }));
  expect(await screen.findByText(/Restart of Gateway requested/)).toBeVisible();
  expect(screen.getByRole('link', { name: 'Open in Approvals' })).toBeVisible();
});

it('gives a non-owner the list and no logs or restart', async () => {
  state.role = 'adult';
  hub();
  render(<MemoryRouter><SystemServices /></MemoryRouter>);
  expect(await screen.findByText('Gateway')).toBeVisible();
  expect(screen.queryByRole('button', { name: /Logs of|restart/ })).toBeNull();
  expect(screen.getByText(/Only an owner can read service logs/)).toBeVisible();
});
