// SPDX-License-Identifier: Apache-2.0
import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../App';
import { DEMO_TOKENS } from '../api/fixtures';
import { MockApi } from '../api/mock';
import { SessionProvider } from '../session';

function mount(token = 'owner-demo') {
  window.sessionStorage.setItem('onemind.token', token);
  return render(<MemoryRouter initialEntries={['/oneradio']}><SessionProvider deps={{ mock: false, makeApi: () => new MockApi(token), knownPrincipal: () => DEMO_TOKENS[token] }}><App mock={false} /></SessionProvider></MemoryRouter>);
}
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });
const VIEW = {
  schema: 'onemind.oneradio/v1', package_list: true,
  tools: [
    { package: 'libhamlib-utils', command: 'rigctl', purpose: 'Rig and rotator control.', present: true, version: '4.6.2-1' },
    { package: 'ax25-apps', command: 'axlisten', purpose: 'AX.25 programs.', present: false, version: null },
  ],
  receivers: [{ node_id: 'abc123', hostname: 'garage', node_status: 'online', kind: 'rtl-sdr', model: 'RTL2832U receiver (RTL-SDR)', usb_id: '0bda:2838', usb_port: '1-4' }],
  radios: [],
  kits: [{ id: 'packet-aprs', name: 'Packet and APRS', task: 'hamradio-packetmodes', description: 'APRS and AX.25 packet.', installed: false,
    packages: [{ name: 'direwolf', version: '1.7+dfsg-2+deb13u1', installed_kib: 1812, gui: false, in_image: true },
      { name: 'xastir', version: '2.2.0-1', installed_kib: 1964, gui: true, in_image: false }] }],
  kit_install: { available: false, reason: 'OneRadio kits are listed but cannot be installed on this box yet.' },
  messages: { available: false, reason: 'APRS and LoRa messages on the map are not built yet.' },
};
function gateway(view: unknown = VIEW) {
  const calls: { path: string; method: string }[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    const path = new URL(String(url)).pathname;
    calls.push({ path, method: init?.method ?? 'GET' });
    if (path === '/v1/oneradio') return json(view);
    if (path === '/v1/radios') return json([]);
    return json({ error: 'not_found', message: path }, 404);
  }));
  return calls;
}
afterEach(() => vi.unstubAllGlobals());
const T = { timeout: 5000 };

it('shows the radio tools with their Debian versions, the receivers and the kits from GET /v1/oneradio', async () => {
  gateway();
  mount();
  const tools = await screen.findByRole('region', { name: 'Radio tools on this box' }, T);
  expect(within(tools).getByText('rigctl')).toBeInTheDocument();
  expect(within(tools).getByText('installed 4.6.2-1')).toBeInTheDocument();
  expect(within(tools).getByText('not installed')).toBeInTheDocument();
  const rx = screen.getByRole('region', { name: 'Receivers' });
  expect(rx).toHaveTextContent(/RTL2832U receiver \(RTL-SDR\) on garage/);
  const kits = screen.getByRole('region', { name: 'OneRadio kits' });
  expect(within(kits).getByRole('listitem', { name: 'Packet and APRS' })).toHaveTextContent(/1 of 2 in the image/);
  expect(kits).toHaveTextContent(/Debian task hamradio-packetmodes: 2 packages, 3.7 MB of their own, 1 with a window/);
  // Nothing installable yet: the reason is shown and no install button is offered.
  expect(within(kits).getByRole('status')).toHaveTextContent(/cannot be installed on this box yet/);
  expect(within(kits).queryByRole('button', { name: /install/i })).toBeNull();
  expect(screen.getByRole('region', { name: 'Messages on the map' })).toHaveTextContent(/not built yet/);
  // The USB radio cards (owner confirm) are on the same screen.
  expect((await screen.findAllByRole('region', { name: 'Radios' }, T)).length).toBeGreaterThan(0);
});

it('reads only and sends nothing', async () => {
  const calls = gateway();
  mount();
  await screen.findByRole('region', { name: 'Radio tools on this box' }, T);
  expect(calls.filter((c) => c.path.startsWith('/v1/oneradio') || c.path.startsWith('/v1/radios')).every((c) => c.method === 'GET')).toBe(true);
});

it('says when the hub cannot read its package list, and says so plainly when it answers something else', async () => {
  gateway({ ...VIEW, package_list: false, tools: VIEW.tools.map((t) => ({ ...t, present: false, version: null })) });
  const { unmount } = mount();
  expect(await screen.findByText(/cannot read its image's package list/, undefined, T)).toBeInTheDocument();
  unmount();
  gateway({ nope: true });
  mount();
  expect(await screen.findByText(/does not understand/, undefined, T)).toBeInTheDocument();
});
