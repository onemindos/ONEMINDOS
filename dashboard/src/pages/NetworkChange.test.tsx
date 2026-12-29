// SPDX-License-Identifier: Apache-2.0
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../App';
import { DEMO_TOKENS } from '../api/fixtures';
import { MockApi } from '../api/mock';
import { SessionProvider } from '../session';
import { withClassicDesktop } from '../test/spacesHub';

// P-08. Addresses are RFC 5737 documentation ranges.
const base = {
  available: true, reason: null, message: null, at: '2026-11-25T12:00:00Z', dropped: 0,
  interfaces: [
    { name: 'eth0', kind: 'ethernet', state: 'up', mac: '00:00:5e:00:53:01', mtu: 1500, addresses: ['192.0.2.10/24'], wifi: null },
    { name: 'wlan0', kind: 'wifi', state: 'down', mac: null, mtu: 1500, addresses: [], wifi: null },
  ],
  gateways: [{ interface: 'eth0', via: '192.0.2.1', family: 'ipv4' }], dns: ['192.0.2.53'], ports: [],
};
const idle = { can_change: true, reason: null, pending: null, last: null };
const json = (v: unknown, code = 200) => new Response(JSON.stringify(v), { status: code, headers: { 'content-type': 'application/json' } });

type Call = { method: string; path: string; body: Record<string, unknown> | null };

function mount(changes: unknown | (() => unknown), answer: (c: Call) => Response | undefined = () => undefined, entry = '/network') {
  const calls: Call[] = [];
  const fetch = vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    const call: Call = { method: init?.method ?? 'GET', path: new URL(String(url)).pathname, body: init?.body ? JSON.parse(String(init.body)) : null };
    calls.push(call);
    if (call.method === 'GET' && call.path === '/v1/network') return json({ ...base, changes: typeof changes === 'function' ? (changes as () => unknown)() : changes });
    return answer(call) ?? (call.method === 'GET' && call.path === '/v1/network/wifi'
      ? json({ available: false, can_join: false, networks: [] })
      : json({ error: 'not_found', message: 'unexpected call' }, 404));
  });
  vi.stubGlobal('fetch', withClassicDesktop(fetch));
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  render(<MemoryRouter initialEntries={[entry]}><SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'), knownPrincipal: () => DEMO_TOKENS['owner-demo'] }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return calls;
}
afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers(); });

it('asks for a fixed address, files a request and points to the approval; nothing else is sent', async () => {
  const calls = mount(idle, (c) => (c.method === 'PUT' ? json({ id: 'act-5', type: 'network.configure', state: 'awaiting_approval' }, 202) : undefined));
  const user = userEvent.setup();
  expect(await screen.findByRole('form', { name: 'Change a cable connection' })).toBeInTheDocument();
  const options = screen.getAllByRole('option').map((o) => o.textContent);
  expect(options.some((o) => o?.startsWith('eth0 (192.0.2.10/24)'))).toBe(true);
  expect(options.some((o) => o?.startsWith('wlan0'))).toBe(false); // cables only
  await user.type(screen.getByLabelText('IP address with prefix'), '192.0.2.50/24');
  await user.type(screen.getByLabelText('Router (gateway)'), '192.0.2.1');
  await user.type(screen.getByLabelText(/DNS servers/), '192.0.2.53, 192.0.2.54');
  await user.selectOptions(screen.getByLabelText('Time to confirm'), '60');
  await user.click(screen.getByRole('button', { name: 'Ask to change' }));
  expect(await screen.findByRole('link', { name: 'Open request in Approvals' })).toHaveAttribute('href', '/approvals?highlight=act-5');
  expect(screen.getByText(/open the box at 192\.0\.2\.50 and press Confirm on this page within 60 seconds/)).toBeInTheDocument();
  const put = calls.filter((c) => c.method !== 'GET');
  expect(put).toHaveLength(1);
  expect(put[0]).toMatchObject({ method: 'PUT', path: '/v1/network/eth0' });
  expect(put[0]?.body).toMatchObject({ mode: 'static', address: '192.0.2.50/24', gateway: '192.0.2.1', dns: ['192.0.2.53', '192.0.2.54'], rollback_seconds: 60 });
  expect(typeof put[0]?.body?.idempotency_key).toBe('string');
});

it('going back to DHCP sends no address, gateway or DNS', async () => {
  const calls = mount(idle, (c) => (c.method === 'PUT' ? json({ id: 'act-6', type: 'network.configure', state: 'awaiting_approval' }, 202) : undefined));
  const user = userEvent.setup();
  await user.click(await screen.findByRole('radio', { name: /Automatic \(DHCP\)/ }));
  expect(screen.queryByLabelText('IP address with prefix')).not.toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Ask to change' }));
  expect(await screen.findByText(/the address your router gives it/)).toBeInTheDocument();
  const body = calls.find((c) => c.method === 'PUT')?.body ?? {};
  expect(body).toMatchObject({ mode: 'dhcp', rollback_seconds: 120 });
  expect(body).not.toHaveProperty('address');
  expect(body).not.toHaveProperty('gateway');
  expect(body).not.toHaveProperty('dns');
});

it('shows the gateway\'s refusal word for word and files nothing', async () => {
  mount(idle, (c) => (c.method === 'PUT' ? json({ error: 'conflict', reason: 'invalid_gateway', message: 'The gateway must be another host inside 192.0.2.0/24.' }, 422) : undefined));
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText('IP address with prefix'), '192.0.2.50/24');
  await user.type(screen.getByLabelText('Router (gateway)'), '198.51.100.1');
  await user.click(screen.getByRole('button', { name: 'Ask to change' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('The gateway must be another host inside 192.0.2.0/24.');
  expect(screen.queryByRole('link', { name: 'Open request in Approvals' })).not.toBeInTheDocument();
});

it('a change waiting for confirmation shows a countdown and a Confirm button instead of the form', async () => {
  const deadline = new Date(Date.now() + 90_000).toISOString();
  const pending = { action_id: 'act-7', interface: 'eth0', mode: 'static', address: '192.0.2.50/24', gateway: '192.0.2.1', dns: [], result: 'pending', started_at: new Date().toISOString(), deadline, ended_at: null };
  const calls = mount({ ...idle, pending }, (c) => (c.method === 'POST' && c.path === '/v1/network/eth0/confirm' ? json({ confirmed: true, interface: 'eth0' }) : undefined));
  const user = userEvent.setup();
  expect(await screen.findByText(/eth0 now has the fixed address 192\.0\.2\.50\/24/)).toBeInTheDocument();
  expect(screen.getByText(/goes back to its old settings in/)).toBeInTheDocument();
  expect(screen.getByText(/Open the box at 192\.0\.2\.50/)).toBeInTheDocument();
  expect(screen.queryByRole('form', { name: 'Change a cable connection' })).not.toBeInTheDocument();
  const button = screen.getByRole('button', { name: 'Confirm eth0' });
  expect(button).toBeDisabled();
  await user.click(button);
  expect(calls.some((c) => c.method === 'POST')).toBe(false);
  await user.click(screen.getByRole('checkbox', { name: /verified the Network page at the new IPv4 address/ }));
  await user.click(button);
  await waitFor(() => expect(calls).toContainEqual({
    method: 'POST', path: '/v1/network/eth0/confirm', body: { action_id: 'act-7', verified_reachable: true },
  }));
});

it('a late confirm says why it failed', async () => {
  const pending = { action_id: 'act-8', interface: 'eth0', mode: 'dhcp', address: null, gateway: null, dns: [], result: 'pending', started_at: new Date().toISOString(), deadline: new Date(Date.now() + 60_000).toISOString(), ended_at: null };
  mount({ ...idle, pending }, (c) => (c.method === 'POST' ? json({ error: 'conflict', reason: 'no_pending_change', message: 'no change to eth0 is waiting for confirmation (it may have rolled back already)' }, 409) : undefined));
  const user = userEvent.setup();
  await user.click(await screen.findByRole('checkbox', { name: /verified the Network page/ }));
  await user.click(screen.getByRole('button', { name: 'Confirm eth0' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('it may have rolled back already');
});

it('says when the last change rolled back by itself', async () => {
  const last = { interface: 'eth0', mode: 'static', address: '192.0.2.50/24', gateway: '192.0.2.1', dns: [], result: 'rolled_back', started_at: '2026-11-25T12:00:00Z', deadline: '2026-11-25T12:02:00Z', ended_at: '2026-11-25T12:02:00Z' };
  mount({ ...idle, last });
  expect(await screen.findByText(/was not confirmed in time, so the box went back to its old settings/)).toBeInTheDocument();
});

it('explains why it cannot change the network, with no form', async () => {
  mount({ can_change: false, reason: 'NetworkManager is not running on this box', pending: null, last: null });
  expect(await screen.findByText('NetworkManager is not running on this box')).toBeInTheDocument();
  expect(screen.queryByRole('form', { name: 'Change a cable connection' })).not.toBeInTheDocument();
});

it('shows nothing to change against a gateway that does not report changes', async () => {
  mount(undefined);
  expect(await screen.findByRole('heading', { level: 1, name: 'Network' })).toBeInTheDocument();
  expect(screen.queryByRole('form', { name: 'Change a cable connection' })).not.toBeInTheDocument();
});

it('a countdown that runs out is a rollback, never a confirmation', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const started = new Date().toISOString();
  const deadline = new Date(Date.now() + 5_000).toISOString();
  const pending = { action_id: 'act-9', interface: 'eth0', mode: 'static', address: '192.0.2.50/24', gateway: '192.0.2.1', dns: [], result: 'pending', started_at: started, deadline, ended_at: null };
  const last = { ...pending, result: 'rolled_back', ended_at: deadline };
  let rolledBack = false;
  const calls = mount(() => (rolledBack ? { ...idle, last } : { ...idle, pending }));
  const button = await screen.findByRole('button', { name: 'Confirm eth0' });
  fireEvent.click(screen.getByRole('checkbox', { name: /verified the Network page/ }));
  expect(button).toBeEnabled();
  rolledBack = true; // the box puts the old settings back by itself once the time is up
  await act(async () => { await vi.advanceTimersByTimeAsync(5_000 + 4_000 + 1_000); });
  expect(await screen.findByText(/was not confirmed in time, so the box went back to its old settings/)).toBeInTheDocument();
  expect(screen.queryByText(/Confirmed\. The change stays/)).not.toBeInTheDocument();
  expect(calls.some((c) => c.method === 'POST')).toBe(false);
});


it('selects Wi-Fi on the real Settings route and sends the private field only in the join request', async () => {
  const wifi = { interface: 'wlan-test', name: 'Synthetic Wi-Fi <b>', join_zones: ['home'], security: 'wpa-psk', strength: 78, connected: false,
    ap: '/org/freedesktop/NetworkManager/AccessPoint/7' };
  const marker = crypto.randomUUID();
  let passwordMatches = false;
  let connected = false;
  const calls = mount(idle, (c) => {
    if (c.path === '/v1/network/wifi') return json({
      available: true, can_join: true, networks: [{ ...wifi, connected }],
      change: connected ? { action_id: 'act-wifi', result: 'connected' } : null,
    });
    if (c.path === '/v1/network/wifi/join' && c.body) {
      passwordMatches = c.body.password === marker;
      delete c.body.password;
      return json({ id: 'act-wifi', type: 'network.wifi.join', state: 'awaiting_approval' }, 202);
    }
    return undefined;
  }, '/settings/network');
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Select Synthetic Wi-Fi <b>' }));
  expect(screen.queryByLabelText('Wi-Fi password')).not.toBeInTheDocument();
  const request = screen.getByRole('button', { name: 'Request join' });
  expect(request).toBeDisabled();
  await user.selectOptions(screen.getByLabelText('Where are you connecting?'), 'home');
  const input = screen.getByLabelText('Wi-Fi password');
  expect(input).toHaveAttribute('type', 'password');
  expect(input).toHaveAttribute('autocomplete', 'off');
  await user.type(input, marker);
  await user.click(request);
  expect(await screen.findByRole('link', { name: 'Open Wi-Fi request in Approvals' })).toHaveAttribute('href', '/approvals?highlight=act-wifi');
  expect(screen.queryByLabelText('Wi-Fi password')).not.toBeInTheDocument();
  expect(JSON.stringify(window.sessionStorage)).not.toContain(marker);
  expect(JSON.stringify(window.localStorage ?? {})).not.toContain(marker);
  expect(window.location.href).not.toContain(marker);
  const writes = calls.filter((c) => c.method !== 'GET');
  expect(writes).toHaveLength(1);
  expect(writes[0]).toMatchObject({ method: 'POST', path: '/v1/network/wifi/join', body: {
    interface: wifi.interface, ap: wifi.ap, name: wifi.name, security: wifi.security, zone: 'home',
  } });
  expect(passwordMatches).toBe(true);
  connected = true;
  await user.click(screen.getByRole('button', { name: 'Refresh Wi-Fi status' }));
  expect(await screen.findByText(/^Connected\. The saved profile/)).toBeVisible();
  expect(screen.queryByRole('link', { name: 'Open Wi-Fi request in Approvals' })).not.toBeInTheDocument();
});

it('requires independent reachability attestation before keeping a Wi-Fi trial', async () => {
  const pending = { action_id: 'act-wifi', name: 'Fixture Network', zone: 'home', interface: 'wlan-test',
    address: '192.0.2.31', deadline: new Date(Date.now() + 90_000).toISOString(), result: 'pending_confirmation' };
  let canKeep = false;
  let result = pending.result;
  const calls = mount(idle, (c) => {
    if (c.path === '/v1/network/wifi') return json({ available: true, can_join: true, networks: [], change: { ...pending, result, can_keep: canKeep } });
    if (c.path === '/v1/network/wifi/keep') {
      result = 'connected';
      return json({ ...pending, result });
    }
    return undefined;
  });
  const user = userEvent.setup();
  expect(await screen.findByText(/no verified path from another device/)).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Keep Wi-Fi connection' })).not.toBeInTheDocument();
  canKeep = true;
  await user.click(screen.getByRole('button', { name: 'Refresh Wi-Fi status' }));
  const keep = await screen.findByRole('button', { name: 'Keep Wi-Fi connection' });
  expect(keep).toBeDisabled();
  expect(screen.getByText('192.0.2.31')).toBeVisible();
  await user.click(screen.getByRole('checkbox', { name: 'I verified the hub from another device.' }));
  await user.click(keep);
  expect(await screen.findByText(/^Connected\. The saved profile/)).toBeVisible();
  expect(calls.filter((c) => c.method !== 'GET')).toEqual([{
    method: 'POST', path: '/v1/network/wifi/keep', body: { action_id: 'act-wifi', verified_reachable: true },
  }]);
});

it('keeps discovery usable while refusing a saved reconnect without current verifier support', async () => {
  const wifi = { interface: 'wlan-test', name: 'Saved fixture', security: 'wpa-psk', strength: 70,
    connected: false, ap: '/org/freedesktop/NetworkManager/AccessPoint/7', profile: '/org/freedesktop/NetworkManager/Settings/4', zone: 'home' };
  let supported = true;
  const calls = mount(idle, c => c.path === '/v1/network/wifi' ? json({
    available: true, can_join: supported, networks: [{ ...wifi, join_zones: supported ? ['home'] : [] }],
    message: supported ? null : 'Switching Wi-Fi is unavailable here.',
  }) : undefined);
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Reconnect Saved fixture' }));
  expect(screen.getByRole('button', { name: 'Request reconnect' })).toBeEnabled();
  supported = false;
  await user.click(screen.getByRole('button', { name: 'Refresh Wi-Fi status' }));
  expect(await screen.findByText('Switching Wi-Fi is unavailable here.')).toBeVisible();
  expect(screen.queryByRole('button', { name: /reconnect/i })).not.toBeInTheDocument();
  expect(screen.queryByLabelText('Wi-Fi password')).not.toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Look for networks' })).toBeEnabled();
  expect(calls.every(c => c.method === 'GET')).toBe(true);
});

it('distinguishes uncertain Wi-Fi recovery from verified previous connection', async () => {
  let result = 'recovery_unverified';
  const calls = mount(idle, c => c.path === '/v1/network/wifi' ? json({
    available: true, can_join: false, recovery_pending: result === 'recovery_unverified', networks: [],
    change: { action_id: 'act-recovery', interface: 'wlan-test', name: 'Fixture Wi-Fi', zone: 'home',
      deadline: new Date(Date.now() + 120_000).toISOString(), result, can_keep: false },
  }) : undefined);
  expect(await screen.findByText(/previous connection could not be verified/i)).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Keep Wi-Fi connection' })).not.toBeInTheDocument();
  result = 'previous_verified';
  await userEvent.setup().click(screen.getByRole('button', { name: 'Refresh Wi-Fi status' }));
  expect(await screen.findByText(/previous Wi-Fi connection is active again/i)).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Keep Wi-Fi connection' })).not.toBeInTheDocument();
  expect(calls.every(c => c.method === 'GET')).toBe(true);
});
