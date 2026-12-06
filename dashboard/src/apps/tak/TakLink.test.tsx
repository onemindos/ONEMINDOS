// SPDX-License-Identifier: Apache-2.0
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { ToastProvider } from '@onemind/ui';
import { MockApi } from '../../api/mock';
import { SessionProvider } from '../../session';
import { TakLink } from './TakLink';

const OFF = {
  enabled: false, state: 'off', connected_since: null, last_error: null, last_sent_at: null, last_received_at: null,
  counters: { sent: 0, received: 0, refused: 0, tasking_ignored: 0, other_ignored: 0, oversize: 0 }, markers: 0,
  server: null, share: [], share_box: false, callsign: null, interval_s: null, client_cert: null, updated_by: null, updated_at: null,
};
const CERT = { source: 'box_ca', subject: 'CN=onemind-home', issuer: 'CN=OneMind box CA', sha256: 'sha256:ab', not_after: '2027-11-11T22:00:00Z' };

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
}

function mount(handle: (url: URL, init?: RequestInit) => Response) {
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  const fetch = vi.fn(async (input: string, init?: RequestInit) => handle(new URL(input, window.location.origin), init));
  vi.stubGlobal('fetch', fetch);
  render(<MemoryRouter><SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'),
    knownPrincipal: () => ({ id: 'owner', kind: 'person', role: 'owner' }) }}>
    <ToastProvider><TakLink /></ToastProvider>
  </SessionProvider></MemoryRouter>);
  return fetch;
}

afterEach(() => vi.unstubAllGlobals());

it('says the link is off, makes a box certificate, and only files a request to connect', async () => {
  let view: Record<string, unknown> = OFF;
  const fetch = mount((url, init) => {
    if (url.pathname === '/v1/tak/bridge/certificate') { view = { ...view, client_cert: CERT }; return json(CERT); }
    if (url.pathname === '/v1/tak/bridge' && init?.method === 'PUT') return json({ id: 'act-tak-1', type: 'tak.bridge.connect', state: 'awaiting_approval' }, 202);
    if (url.pathname === '/v1/tak/bridge') return json(view);
    return json({ error: 'not_found', message: 'no' }, 404);
  });
  const user = userEvent.setup();
  expect(await screen.findByText('Off. This box sends nothing to TAK.')).toBeVisible();
  expect(screen.getByText('None yet')).toBeVisible();
  await user.click(screen.getByRole('button', { name: 'Make one from this box' }));
  expect(await screen.findByText('CN=onemind-home (box ca)')).toBeVisible();
  await user.type(screen.getByLabelText('TAK Server address'), 'tak.example.org');
  await user.type(screen.getByLabelText('TAK Server CA certificate (PEM)'), '-----BEGIN CERTIFICATE-----');
  await user.type(screen.getByLabelText('Things to send (class.id, separated by spaces)'), 'machine.m1 camera.c2');
  await user.click(screen.getByLabelText("Send this box's position"));
  await user.click(screen.getByRole('button', { name: 'Ask to connect' }));
  expect(await screen.findByText(/Waiting for your approval in Needs you \(request act-tak-1\)/)).toBeVisible();
  const put = fetch.mock.calls.find(([, init]) => init?.method === 'PUT')?.[1];
  expect(JSON.parse(String(put?.body))).toEqual({ host: 'tak.example.org', port: 8089, server_ca_pem: '-----BEGIN CERTIFICATE-----',
    share_box: true, share: ['machine.m1', 'camera.c2'] });
  expect(fetch.mock.calls.some(([u]) => String(u).includes('/approve'))).toBe(false);
});

it('shows a connected link with real counters and switches it off at once', async () => {
  let view: Record<string, unknown> = { ...OFF, enabled: true, state: 'connected', markers: 3, client_cert: CERT,
    server: { host: 'tak.example.org', port: 8089, verify_hostname: true, ca: [] }, share: ['machine.m1'], share_box: true,
    counters: { ...OFF.counters, sent: 12, received: 30, tasking_ignored: 2 } };
  const fetch = mount((url, init) => {
    if (url.pathname === '/v1/tak/bridge' && init?.method === 'DELETE') { view = { ...view, enabled: false, state: 'off' }; return json(view); }
    return json(view);
  });
  expect(await screen.findByText('Connected')).toBeVisible();
  expect(screen.getByText('tak.example.org:8089')).toBeVisible();
  expect(screen.getByText('this box, machine.m1')).toBeVisible();
  expect(screen.getByText('12 / 30')).toBeVisible();
  await userEvent.setup().click(screen.getByRole('button', { name: 'Switch off' }));
  expect(await screen.findByText('Off. This box sends nothing to TAK.')).toBeVisible();
  expect(fetch.mock.calls.some(([, init]) => init?.method === 'DELETE')).toBe(true);
});
