// SPDX-License-Identifier: Apache-2.0
// NMD-07 (#132): the OS updates page shows and edits the gateway's update policy via @onemind/sdk.
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../App';
import { DEMO_TOKENS } from '../api/fixtures';
import { MockApi } from '../api/mock';
import { SessionProvider } from '../session';
import { withClassicDesktop } from '../test/spacesHub';

const knobs = { window_id: 'win_nightly', cool_off_hours: 48, same_major_only: true, backoff_after_failures: 3, ai_schedule: { enabled: false, tz: 'box', off: [{ days: ['mon'], start: '23:00', end: '07:00' }] } };
const policy = { ...knobs, customized: false, updated_at: null, updated_by: null, paused_apps: [{ app_id: 'whoami', failures: 3 }] };
const dry = {
  evaluated_at: '2026-11-11T22:00:00Z', at: '2026-11-12T02:00:00Z', automation_paused: false,
  window: { id: 'win_nightly', name: 'nightly', open_now: false, next_open_at: '2026-11-12T02:00:00Z' },
  apps: [
    { app_id: 'uptime-kuma', name: 'Uptime Kuma', from_version: '1.0.0', to_version: '1.0.1', kind: 'patch', released_at: null, outcome: 'would_update', reason: 'policy_ok', until: null },
    { app_id: 'whoami', name: 'whoami', from_version: '1.10.1', to_version: '2.0.0', kind: 'major', released_at: null, outcome: 'held', reason: 'major_update', until: null },
  ],
  ai: { enabled: false, off_now: false, next_change_at: null, apps: ['hermes-like'] },
};
const autoOff = {
  on: false, policy_id: null, state: null, expires_at: null, forever: false,
  window: { id: 'win_nightly', name: 'nightly', open_now: false },
  apps: [
    { app_id: 'vaultwarden', name: 'Vaultwarden', eligible: true, reason: null },
    { app_id: 'whoami', name: 'whoami', eligible: false, reason: 'not_marked_auto' },
  ],
  text: ['OneMind updates the apps its catalogue marks as safe to update on their own, inside your maintenance window.'],
};
function response(value: unknown, status = 200) { return new Response(JSON.stringify(value), { status, headers: { 'content-type': 'application/json' } }); }

function mount(token: 'owner-demo' | 'adult-demo' = 'owner-demo') {
  const calls: Array<{ method: string; path: string; body: unknown; headers?: Headers }> = [];
  const fetch = vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    const path = new URL(String(url)).pathname;
    const method = init?.method ?? 'GET';
    calls.push({ method, path, body: init?.body ? JSON.parse(String(init.body)) : undefined, headers: new Headers(init?.headers) });
    if (path === '/v1/update-policy/auto-update' && method === 'PUT') {
      const on = (JSON.parse(String(init!.body)) as { on: boolean }).on;
      return response({ ...autoOff, on, policy_id: on ? 'pol_auto' : null, state: on ? 'active' : null, expires_at: on ? '2027-05-10T00:00:00Z' : null });
    }
    if (path === '/v1/update-policy/auto-update') return response(autoOff);
    if (path === '/v1/update-policy/dry-run') return response(dry);
    if (path === '/v1/update-policy' && method === 'PUT') return response({ ...policy, ...JSON.parse(String(init!.body)), customized: true, updated_at: '2026-11-11T22:00:00Z' });
    if (path === '/v1/update-policy/resume') return response({ ...policy, paused_apps: [] });
    return response(policy);
  });
  vi.stubGlobal('fetch', withClassicDesktop(fetch));
  window.sessionStorage.setItem('onemind.token', token);
  render(<MemoryRouter initialEntries={['/updates']}><SessionProvider deps={{ mock: false, makeApi: () => new MockApi(token), knownPrincipal: () => DEMO_TOKENS[token] }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return calls;
}
afterEach(() => vi.unstubAllGlobals());

it('shows the knobs, the paused apps and what would update tonight from the gateway', async () => {
  const calls = mount();
  expect(await screen.findByLabelText('Cool-off after a release (hours)')).toHaveValue(48);
  expect(screen.getByLabelText('Same major version only')).toBeChecked();
  expect(screen.getByText(/3 failed updates in a row/)).toBeInTheDocument();
  expect(await screen.findByText('Uptime Kuma')).toBeInTheDocument();
  expect(screen.getByText('Would update')).toBeInTheDocument();
  expect(screen.getByText(/New major version: only a person updates it/)).toBeInTheDocument();
  expect(screen.getByText(/Covers: hermes-like/)).toBeInTheDocument();
  expect(calls.some((c) => c.method === 'GET' && c.path === '/v1/update-policy')).toBe(true);
  expect(calls.some((c) => c.path === '/v1/update-policy/dry-run')).toBe(true);
});

it('saves the edited knobs with PUT and lifts a back-off with resume', async () => {
  const calls = mount();
  const u = userEvent.setup();
  const cool = await screen.findByLabelText('Cool-off after a release (hours)');
  await u.clear(cool);
  await u.type(cool, '12');
  await u.click(screen.getByLabelText('Turn AI apps off on a schedule'));
  await u.click(screen.getByRole('button', { name: 'Save update policy' }));
  await waitFor(() => expect(calls.some((c) => c.method === 'PUT' && c.path === '/v1/update-policy')).toBe(true));
  const put = calls.find((c) => c.method === 'PUT' && c.path === '/v1/update-policy')!.body as typeof knobs;
  expect(put.cool_off_hours).toBe(12);
  expect(put.ai_schedule.enabled).toBe(true);
  expect(put.ai_schedule.off[0]).toEqual({ days: ['mon'], start: '23:00', end: '07:00' });
  expect(put).not.toHaveProperty('paused_apps');
  await u.click(screen.getByRole('button', { name: 'Resume whoami' }));
  await waitFor(() => expect(calls.some((c) => c.path === '/v1/update-policy/resume' && (c.body as { app_id: string }).app_id === 'whoami')).toBe(true));
});

it('lets a non-owner read the policy but not change it', async () => {
  mount('adult-demo');
  expect(await screen.findByText('Only the owner can change these rules.')).toBeInTheDocument();
  expect(await screen.findByLabelText('Cool-off after a release (hours)')).toBeDisabled();
  expect(screen.queryByRole('button', { name: 'Save update policy' })).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Resume whoami' })).not.toBeInTheDocument();
});

it('sets what happens when an updated app stays unhealthy (app rollback)', async () => {
  const calls = mount();
  const u = userEvent.setup();
  const mode = await screen.findByLabelText('When an updated app stays unhealthy');
  expect(mode).toHaveValue('notify');
  await u.selectOptions(mode, 'rollback');
  const minutes = screen.getByLabelText('Unhealthy for this many minutes');
  await u.clear(minutes);
  await u.type(minutes, '5');
  await u.click(screen.getByRole('button', { name: 'Save update policy' }));
  await waitFor(() => expect(calls.some((c) => c.method === 'PUT')).toBe(true));
  const put = calls.find((c) => c.method === 'PUT')!.body as { after_update_unhealthy: string; unhealthy_minutes: number };
  expect(put.after_update_unhealthy).toBe('rollback');
  expect(put.unhealthy_minutes).toBe(5);
});

it('turns automatic app updates on with one switch and shows which apps it covers', async () => {
  const calls = mount();
  const u = userEvent.setup();
  const toggle = await screen.findByLabelText('Update apps automatically from the OneMind catalogue');
  expect(toggle).not.toBeChecked();
  expect(screen.getByText('Updates by itself')).toBeInTheDocument();
  expect(screen.getByText(/the catalogue does not mark it safe to update on its own/)).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Standing approvals' })).toHaveAttribute('href', '/settings/standing-approvals');
  await u.click(toggle);
  await waitFor(() => expect(calls.some((c) => c.method === 'PUT' && c.path === '/v1/update-policy/auto-update')).toBe(true));
  const put = calls.find((c) => c.method === 'PUT' && c.path === '/v1/update-policy/auto-update')!;
  expect(put.body).toEqual({ on: true });
  expect(put.headers?.get('Idempotency-Key')).toBeTruthy();
  expect(calls.some((c) => c.method === 'PUT' && c.path === '/v1/update-policy')).toBe(false);
});

it('keeps the automatic update switch read-only for a non-owner', async () => {
  mount('adult-demo');
  expect(await screen.findByLabelText('Update apps automatically from the OneMind catalogue')).toBeDisabled();
});
