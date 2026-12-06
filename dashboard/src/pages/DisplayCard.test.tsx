// SPDX-License-Identifier: Apache-2.0
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../App';
import { DEMO_TOKENS } from '../api/fixtures';
import { MockApi } from '../api/mock';
import { SessionProvider } from '../session';

function response(value: unknown, code = 200) {
  return new Response(JSON.stringify(value), { status: code, headers: { 'content-type': 'application/json' } });
}

const DELL = 'Dell Inc. 0x4A2D';
const monitors = [
  { id: DELL, connector: 'eDP-1', name: 'Dell Inc. 0x4A2D (eDP-1)', enabled: true, rotation: 'normal', modes: [
    { mode: '1920x1080@60.001Hz', preferred: true, current: true }, { mode: '1280x720@60Hz', preferred: false, current: false }] },
];

// A gateway that remembers the PUT: the next GET returns what was saved, as the real one does.
function mount(opts: { token?: string; known?: boolean; refuse?: boolean; mock?: boolean; saved?: unknown[] } = {}) {
  const token = opts.token ?? 'owner-demo';
  let saved = { blank_after_minutes: 0, lock_after_minutes: 10, brightness_percent: null as number | null, outputs: (opts.saved ?? []) as unknown[] };
  const calls: { method: string; path: string; body?: unknown }[] = [];
  const fetch = vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    const path = new URL(String(url)).pathname;
    const method = init?.method ?? 'GET';
    calls.push({ method, path, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    if (path === '/v1/auth/screen/lock' && method === 'POST') return response({ locked_sessions: 1, lock_screen: true, locked_at: '2026-12-06T10:00:00Z' });
    if (path !== '/v1/system/display') return response({ error: 'not_found', message: 'no' }, 404);
    if (opts.refuse) return response({ error: 'permission_denied', message: 'only an owner may change the box screen' }, 403);
    if (method === 'PUT') saved = JSON.parse(String(init?.body));
    return response({ ...saved, monitors: opts.known === false ? [] : monitors, monitors_known: opts.known !== false, apply: 'soon' });
  });
  vi.stubGlobal('fetch', fetch);
  window.sessionStorage.setItem('onemind.token', token);
  render(
    <MemoryRouter initialEntries={['/settings/appearance']}>
      <SessionProvider deps={{ mock: opts.mock ?? false, makeApi: () => new MockApi(token), knownPrincipal: () => DEMO_TOKENS[token] }}>
        <App mock={opts.mock ?? false} />
      </SessionProvider>
    </MemoryRouter>,
  );
  return calls;
}
afterEach(() => vi.unstubAllGlobals());

it('saves blank time, brightness, and a monitor size and rotation with one PUT of the whole setting', async () => {
  const calls = mount();
  const user = userEvent.setup();
  await user.selectOptions(await screen.findByLabelText(/Turn the screen off after/), '15');
  await user.click(screen.getByRole('checkbox', { name: /Set the brightness/ }));
  const panel = within(screen.getByRole('group', { name: /on eDP-1/ }));
  await user.selectOptions(panel.getByLabelText(/Size/), '1280x720@60Hz');
  await user.selectOptions(panel.getByLabelText(/Turn/), '90');
  await user.click(screen.getByRole('button', { name: 'Save display settings' }));
  await vi.waitFor(() => expect(calls.filter((c) => c.method === 'PUT')).toHaveLength(1));
  expect(calls.filter((c) => c.method === 'PUT')[0]).toEqual({ method: 'PUT', path: '/v1/system/display', body: {
    blank_after_minutes: 15, lock_after_minutes: 10, brightness_percent: 80, outputs: [{ output: DELL, mode: '1280x720@60Hz', rotation: '90' }] } });
});

// Worklist 60: the screen lock time is part of the setting, and an owner can lock the box's screen from here.
it('saves when the screen locks and locks it now on request', async () => {
  const calls = mount();
  const user = userEvent.setup();
  await user.selectOptions(await screen.findByLabelText(/Lock the screen after/), '0');
  await user.click(screen.getByRole('button', { name: 'Save display settings' }));
  await vi.waitFor(() => expect(calls.filter((c) => c.method === 'PUT')).toHaveLength(1));
  expect(calls.find((c) => c.method === 'PUT')?.body).toMatchObject({ lock_after_minutes: 0 });
  await user.click(screen.getByRole('button', { name: "Lock the box's screen now" }));
  expect(await screen.findByText(/The box's screen is locked \(1 signed-in session\)/)).toBeInTheDocument();
  expect(calls.filter((c) => c.method === 'POST').map((c) => c.path)).toEqual(['/v1/auth/screen/lock']);
});

it('shows what was saved and leaves a monitor at its defaults out of the request', async () => {
  const calls = mount({ saved: [{ output: 'eDP-1', mode: null, rotation: '180' }] });
  const panel = within(await screen.findByRole('group', { name: /on eDP-1/ }));
  expect((panel.getByLabelText(/Turn/) as HTMLSelectElement).value).toBe('180');   // saved by port, shown under the monitor
  await userEvent.setup().selectOptions(panel.getByLabelText(/Turn/), 'normal');
  await userEvent.setup().click(screen.getByRole('button', { name: 'Save display settings' }));
  await vi.waitFor(() => expect(calls.some((c) => c.method === 'PUT')).toBe(true));
  expect(calls.find((c) => c.method === 'PUT')?.body).toMatchObject({ outputs: [] });
});

it('says when the screen has not reported its monitors, and still saves blanking', async () => {
  const calls = mount({ known: false });
  expect(await screen.findByText(/has not reported its monitors yet/)).toBeInTheDocument();
  expect(screen.queryByRole('group', { name: /on eDP-1/ })).not.toBeInTheDocument();
  await userEvent.setup().click(screen.getByRole('button', { name: 'Save display settings' }));
  await vi.waitFor(() => expect(calls.some((c) => c.method === 'PUT')).toBe(true));
});

it('shows nothing when the gateway says the person is not an owner', async () => {
  mount({ refuse: true });
  expect(await screen.findByRole('heading', { level: 1, name: 'Appearance' })).toBeInTheDocument();
  await vi.waitFor(() => expect(screen.queryByRole('button', { name: 'Save display settings' })).not.toBeInTheDocument());
});

it('never asks the gateway for an adult, and shows nothing in demo mode', async () => {
  const adult = mount({ token: 'adult-demo' });
  expect(await screen.findByRole('heading', { level: 1, name: 'Appearance' })).toBeInTheDocument();
  // The shell reads the Spaces layout on every screen; only the display settings must stay unasked.
  expect(adult.filter((c) => c.path === '/v1/system/display')).toHaveLength(0);
  expect(screen.queryByText('Display')).not.toBeInTheDocument();
});
