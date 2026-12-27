// SPDX-License-Identifier: Apache-2.0
// The page of one joined thing, against made-up answers: every kind gets the same page, and gaps are named.
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { seriousViolations } from '../../../test/helpers';
import { FabricThing } from './FabricThing';
import { placeOf, thingPath } from './parts';

const shell = vi.hoisted(() => ({ view: 'pro', role: 'owner' }));
const signOut = vi.hoisted(() => vi.fn()); // the same one at every draw, as in the page: a new one would start every reading again
vi.mock('../../../session', () => ({ useSignedIn: () => ({ token: 't', person: 'nia', mock: false, signOut, api: {} }), useSession: () => ({ signOut }) }));
vi.mock('../../../shell/Shell', () => ({ useShell: () => shell }));
vi.mock('../../../data/hub', () => ({ useHub: () => ({ now: Date.now(), freshness: 'live', canRequest: 'yes', nodes: {}, reloadAll: vi.fn() }) }));
vi.mock('../../updates/Fleet', () => ({ Fleet: () => null }));
afterEach(() => { vi.unstubAllGlobals(); shell.role = 'owner'; });

const ask = { id: 'x', label: 'Update to 2', kind: 'request', type: 'os.update.install', params: { node_id: 'shed' }, method: null, path: null, body: null, confirm: null };
const base = { role: null, last_seen: new Date(Date.now() - 120_000).toISOString(), detail: null, os: null, rollout: null, location: null, actions: [] as unknown[] };
const members = [
  { ...base, id: 'node:shed', kind: 'node', name: 'shed-server', role: 'worker', health: 'stale', detail: 'amd64', os: { version: '1', available_version: '2' }, actions: [ask] },
  { ...base, id: 'vm:web', kind: 'vm', name: 'web', role: 'vm', health: 'online' },
  { ...base, id: 'device:cam', kind: 'integration_device', name: 'Yard camera', role: 'camera', health: 'unknown', last_seen: null, location: { latitude: 1, longitude: 2, accuracy_m: 5, source: 'device' } },
];
function hub(answers: Record<string, unknown> = {}) {
  const sent: { call: string; body?: unknown }[] = [];
  const all: Record<string, unknown> = {
    '/v1/fleet': { members, sources: [], counts: {}, versions: [], active_rollout_id: null },
    '/v1/machines': [{ name: 'web', node_id: 'shed', state: 'running' }, { name: 'other', node_id: 'box', state: 'running' }],
    '/v1/engine': { monitor: { state: 'up' }, nodes: [{ node_id: 'shed', link: 'down', rtt: null, outbox: { lag: 12 } }] },
    '/v1/audit/events': Array.from({ length: 8 }, (_, i) => ({ seq: i + 1, ts: new Date(Date.now() - 3_600_000).toISOString(), event: `node.event${i + 1}`, data: {}, principal: null, action_id: null, hash: 'abcdefghij' })), ...answers,
  };
  vi.stubGlobal('fetch', vi.fn(async (url: string, options?: RequestInit) => {
    const at = new URL(String(url), window.location.origin);
    if (options?.method && options.method !== 'GET') { sent.push({ call: `${options.method} ${at.pathname}`, body: JSON.parse(String(options.body)) }); return Response.json({ id: 'act_1' }); }
    sent.push({ call: at.pathname + at.search });
    const body = all[at.pathname];
    if (typeof body === 'number') return Response.json({ error: 'x', message: 'x' }, { status: body });
    return body ? Response.json(body) : Response.json({ error: 'not_found', message: 'no' }, { status: 404 });
  }));
  return sent;
}
const open = (id: string) => render(<MemoryRouter><FabricThing id={id} from={placeOf(thingPath(id)).part} /></MemoryRouter>);
const card = async (name: string) => within(await screen.findByRole('region', { name }));

it('shows a computer: how it is and since when, what runs on it, its link, the newest events, and what may be asked', async () => {
  const sent = hub(), user = userEvent.setup();
  const { container } = open('node:shed');
  expect(await screen.findByRole('heading', { level: 1, name: 'shed-server' })).toBeVisible();
  expect(screen.getByRole('link', { name: 'All computers' })).toHaveAttribute('href', '/fabric/computers');
  expect((await card('How it is')).getByText('late to answer')).toBeVisible();
  expect((await card('How it is')).getByText(/last heard 2 min ago/)).toBeVisible();
  expect((await card('How it is')).getByText('1, 2 on offer')).toBeVisible();
  const runs = within(await (await card('What runs on it')).findByRole('list'));
  expect(runs.getAllByRole('link').map(link => link.getAttribute('href'))).toEqual(['/fabric/joined/vm%3Aweb']);
  expect(await (await card('Its link')).findByText('Not linked')).toBeVisible();
  expect((await card('Its link')).getByText('Not reported')).toBeVisible();
  const events = within(await (await card('Lately')).findByRole('list'));
  expect(events.getAllByRole('link').map(link => link.textContent)).toEqual([8, 7, 6, 5, 4, 3].map(i => `node.event${i}`));
  expect(sent.find(one => one.call.startsWith('/v1/audit'))!.call).toContain('node_id=shed');
  await user.click((await card('What you can do')).getByRole('button', { name: 'Ask: Update to 2' }));
  expect(await screen.findByText(/waiting for an owner/)).toBeVisible();
  // Filed is filed: reading the list again afterwards must not turn it into a failure.
  await waitFor(() => expect(screen.getByRole('button', { name: /^Ask:/ })).toBeEnabled());
  expect(screen.queryByText(/Try again/)).toBeNull();
  expect(sent.filter(one => one.call.startsWith('POST'))).toEqual([{ call: 'POST /v1/actions', body: expect.objectContaining({ type: 'os.update.install', params: { node_id: 'shed' } }) }]);
  // It still answers, only late: there is nothing to wake.
  expect(screen.queryByRole('button', { name: 'Request wake' })).toBeNull();
  expect(await seriousViolations(container)).toEqual([]);
});

it('asks only for newer events once it has read the last week', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  try {
    const event = (seq: number) => ({ seq, ts: new Date(Date.now() - 3_600_000).toISOString(), event: `node.event${seq}`, data: {}, principal: null, action_id: null, hash: 'abcdefghij' });
    const sent = hub({ '/v1/audit/events': [event(7), event(8)] });
    const asked = () => sent.filter(one => one.call.startsWith('/v1/audit')).map(one => new URLSearchParams(one.call.split('?')[1]).get('after_seq'));
    open('node:shed');
    await (await card('Lately')).findByText('node.event8');
    expect(asked()).toEqual(['0']);
    hub({ '/v1/audit/events': [event(9)] });
    const next = vi.mocked(fetch);
    await vi.advanceTimersByTimeAsync(61_000);
    expect(await (await card('Lately')).findByText('node.event9')).toBeVisible();
    expect(next.mock.calls.map(([url]) => String(url)).filter(url => url.includes('/v1/audit')).map(url => new URL(url, window.location.origin).searchParams.get('after_seq'))).toEqual(['8']);
    // What was there before stays on the list.
    expect(within(await (await card('Lately')).findByRole('list')).getAllByRole('link').map(link => link.textContent)).toEqual(['node.event9', 'node.event8', 'node.event7']);
  } finally { vi.useRealTimers(); }
});

it('offers to wake a computer only when it is off', async () => {
  hub({ '/v1/fleet': { members: [{ ...members[0]!, health: 'offline' }], sources: [], counts: {}, versions: [] } });
  open('node:shed');
  expect((await card('What you can do')).getByRole('button', { name: 'Request wake' })).toBeVisible();
});

it('calls the web app of the hub a part of the hub, and does not guess how it is', async () => {
  hub({ '/v1/fleet': { members: [{ ...base, id: 'app:d', kind: 'app_device', name: 'dashboard', role: 'app', health: 'unknown' }], sources: [], counts: {}, versions: [] } });
  open('app:d');
  expect(await screen.findByText('Part of the hub · app')).toBeVisible();
  expect((await card('How it is')).getByText('the hub does not hear how it is')).toBeVisible();
});

it('gives a virtual machine and a device the same page, without parts the hub knows nothing about', async () => {
  hub();
  const first = open('vm:web');
  expect((await card('What you can do')).getByRole('link', { name: 'Open its screen' })).toHaveAttribute('href', '/machines/web');
  expect(screen.queryByRole('region', { name: 'Its link' })).toBeNull();
  first.unmount();
  open('device:cam');
  expect((await card('How it is')).getByText(/the hub does not say since when/)).toBeVisible();
  expect((await card('How it is')).getByRole('link', { name: 'On OneMap' })).toHaveAttribute('href', '/map');
  expect((await card('Lately')).getByText(/keeps no events for a single integration device yet/)).toBeVisible();
  expect((await card('What you can do')).getByText('The hub offers no action of its own for this one.')).toBeVisible();
});

it('says what is not shown to a person, and what could not be read', async () => {
  shell.role = 'adult';
  hub({ '/v1/audit/events': 403, '/v1/engine': 503 });
  open('node:shed');
  expect(await (await card('Lately')).findByText('This is not shown to you.')).toBeVisible();
  expect(await (await card('Its link')).findByText('This could not be read now.')).toBeVisible();
});

it('tells "gone" from "could not be read"', async () => {
  hub();
  const first = open('vm:gone');
  expect(await screen.findByRole('heading', { level: 1, name: 'Not joined any more' })).toBeVisible();
  first.unmount();
  hub({ '/v1/fleet': { members: [], sources: [{ name: 'machines', state: 'unavailable' }], counts: {}, versions: [] } });
  const second = open('vm:gone');
  expect(await screen.findByRole('heading', { level: 1, name: 'This could not be read' })).toBeVisible();
  second.unmount();
  hub({ '/v1/fleet': 503 });
  open('vm:gone');
  expect(await screen.findByRole('heading', { level: 1, name: 'This could not be read' })).toBeVisible();
});
