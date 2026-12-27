// SPDX-License-Identifier: Apache-2.0
// The Overview against made-up answers of the hub: the heading and the map never say more than those answers.
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { seriousViolations } from '../../../test/helpers';
import type { FleetView, Member } from '../../OneFleet';
import { FabricOverview, heading, MAP_LIMIT } from './FabricOverview';

const shell = vi.hoisted(() => ({ view: 'pro', role: 'owner' }));
vi.mock('../../../session', () => ({ useSignedIn: () => ({ token: 't', person: 'nia', mock: false, signOut: vi.fn() }), useSession: () => ({ signOut: vi.fn() }) }));
vi.mock('../../../shell/Shell', () => ({ useShell: () => shell }));
vi.mock('../../updates/Fleet', () => ({ Fleet: () => null }));
afterEach(() => { vi.unstubAllGlobals(); shell.role = 'owner'; });

const thing = (id: string, kind: Member['kind'], health: Member['health'] = 'online', more: Partial<Member> = {}): Member => ({ id, kind, name: id.split(':')[1]!, health, last_seen: null, detail: null, role: null, os: null, rollout: null, location: null, actions: [], ...more });
const fleet = (members: Member[], sources: FleetView['sources'] = [{ name: 'nodes', state: 'ok' }]): FleetView => ({ members, sources, counts: { total: members.length }, versions: [], active_rollout_id: null });
const box = thing('node:box', 'hub');
const engine = { at: '', scope: 'all', monitor: { state: 'up', checked_at: '' }, health: { status: 'ok' }, server: null, links: { up: 1, down: 1 }, accounts: [], slow_consumers: null,
  nodes: [{ node_id: 'a', link: 'up', outbox: { stream: 's', lag: 3 } }, { node_id: 'b', link: 'down', outbox: { stream: 's', lag: 4 } }], jetstream: { state: 'ready', enabled: true, used_bytes: 2_000_000, cap_bytes: 1_000_000_000, reason: '' } };

function open(answer: FleetView | undefined, nats: unknown = engine, at = '/fabric') {
  const asked: string[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const path = new URL(String(url), window.location.origin).pathname; asked.push(path);
    const body = path === '/v1/fleet' ? answer : path === '/v1/engine' ? nats : undefined;
    return body ? Response.json(body) : Response.json({ error: 'unavailable', message: 'x' }, { status: 503 });
  }));
  return { asked, ...render(<MemoryRouter initialEntries={[at]}><FabricOverview /></MemoryRouter>) };
}

describe('the heading is true', () => {
  it.each<[string, FleetView | undefined, boolean, string]>([
    ['everything online', fleet([box, thing('node:a', 'node')]), false, '2 joined, all online'],
    ['a silent computer', fleet([box, thing('node:a', 'node', 'offline')]), false, '2 joined, 1 needs you'],
    ['a late hub', fleet([thing('node:box', 'hub', 'stale')]), false, '1 joined, 1 needs you'],
    ['a failed update', fleet([box, thing('node:a', 'node', 'online', { rollout: { id: 'r', state: 'failed', version: null } })]), false, '2 joined, 1 needs you'],
    ['a phone that is away', fleet([box, thing('phone:p', 'phone', 'offline')]), false, '2 joined, 1 not online'],
    ['a phone nobody heard from', fleet([box, thing('phone:p', 'phone', 'unknown')]), false, '2 joined, 1 not heard from yet'],
    ['one that is away and one nobody heard from', fleet([box, thing('phone:p', 'phone', 'offline'), thing('device:d', 'integration_device', 'unknown')]), false, '3 joined, 1 not online, 1 not heard from yet'],
    // The hub never says how a browser is: not a fault, and not "all online" either.
    ['a browser', fleet([box, thing('app:x', 'app_device', 'unknown')]), false, '2 joined'],
    ['the web app of the hub itself', fleet([box, thing('app:dashboard', 'app_device', 'unknown')]), false, 'Only this hub so far'],
    ['the web app of the hub and a computer', fleet([box, thing('app:dashboard', 'app_device', 'unknown'), thing('node:a', 'node')]), false, '2 joined, all online'],
    ['a phone a person named dashboard', fleet([box, thing('phone:dashboard', 'phone')]), false, '2 joined, all online'],
    ['a list that could not be read', fleet([box], [{ name: 'machines', state: 'unavailable' }]), false, '1 joined, not everything could be read'],
    ['a list that is switched off', fleet([box], [{ name: 'mesh', state: 'off' }]), false, 'Only this hub so far'],
    ['an old answer', fleet([box]), true, '1 joined, not up to date'],
    ['no answer', undefined, true, 'What joined could not be read'],
    ['nothing', fleet([]), false, '0 joined'],
  ])('%s', (_, answer, error, said) => expect(heading(answer, error)).toBe(said));
});

it('puts the hub in the middle and everything around it, each a link to its page, with the NATS line below', async () => {
  const { container } = open(fleet([box, thing('node:shed', 'node', 'offline'), thing('vm:web', 'vm')], [{ name: 'mesh', state: 'off' }]));
  expect(await screen.findByRole('heading', { level: 1, name: '3 joined, 1 needs you' })).toBeVisible();
  expect(screen.getByText('Look at shed.')).toBeVisible();
  const map = within(screen.getByRole('list', { name: 'Everything that joined' }));
  expect(map.getAllByRole('link').map(link => [link.getAttribute('aria-label'), link.getAttribute('href')])).toEqual([
    ['box, The box, online', '/fabric/joined/node%3Abox'], ['shed, Computer, offline, needs you', '/fabric/joined/node%3Ashed'], ['web, Virtual machine, online', '/fabric/joined/vm%3Aweb'],
  ]);
  expect(screen.getByText('Not in this list: mesh is off.')).toBeVisible();
  const nats = await screen.findByRole('link', { name: /NATS Working Computers linked 1 of 2 Messages waiting 7 Message storage 2(\.0)? MB of 1(\.0)? GB/ });
  expect(nats).toHaveAttribute('href', '/fabric/messages');
  expect(await seriousViolations(container)).toEqual([]);
});

it('keeps the web app of the hub off the map, and names it a part of the hub in the list', async () => {
  const user = userEvent.setup();
  open(fleet([box, thing('app:dashboard', 'app_device', 'unknown')]));
  expect(await screen.findByRole('heading', { level: 1, name: 'Only this hub so far' })).toBeVisible();
  expect(within(screen.getByRole('list', { name: 'Everything that joined' })).getAllByRole('link')).toHaveLength(1);
  expect(screen.getByRole('link', { name: 'Add something' })).toHaveAttribute('href', '/fabric/add');
  await user.click(screen.getByRole('button', { name: 'List' }));
  expect(screen.getByText(/^1 in all, /)).toBeVisible();
  const row = within(screen.getByRole('list', { name: 'Fleet members' })).getAllByRole('listitem')[1]!;
  expect(row).toHaveTextContent('dashboard · Part of the hub');
  expect(row).not.toHaveTextContent(/not heard|unknown/);
});

it('groups the map by kind when there is too much, and a group opens as a list', async () => {
  const user = userEvent.setup();
  open(fleet([box, thing('vm:web', 'vm'), ...Array.from({ length: MAP_LIMIT }, (_, i) => thing(`phone:p${i}`, 'phone', i ? 'online' : 'offline'))]));
  await user.click(await screen.findByRole('button', { name: `${MAP_LIMIT} Phones ${MAP_LIMIT - 1} online` }));
  expect(within(screen.getByRole('list', { name: 'Fleet members' })).getAllByRole('listitem')).toHaveLength(MAP_LIMIT);
  expect(screen.getByRole('button', { name: 'List' })).toHaveAttribute('aria-pressed', 'true');
  await user.click(screen.getByRole('button', { name: 'Map' }));
  expect(screen.getByRole('list', { name: 'Everything that joined' })).toBeVisible();
});

it('says what it does not know: no fleet, and a NATS that does not answer or gives no numbers', async () => {
  const first = open(undefined, { ...engine, monitor: { state: 'down', checked_at: '' }, health: { status: 'unknown' } });
  expect(await screen.findByRole('heading', { level: 1, name: 'What joined could not be read' })).toBeVisible();
  expect(screen.getByRole('alert')).toHaveTextContent('The hub did not say what joined. Try again');
  expect(await screen.findByRole('link', { name: 'NATS Does not answer' })).toBeVisible();
  first.unmount();
  open(fleet([box]), { ...engine, nodes: [{ node_id: 'a', link: 'unknown', outbox: null }], links: { up: 0, down: 0 }, jetstream: { state: 'error', enabled: null, reason: '' } });
  expect(await screen.findByRole('link', { name: 'NATS Working Computers linked not reported Messages waiting not reported Message storage not reported' })).toBeVisible();
  expect(screen.getByText(/Nothing else has joined yet/)).toBeVisible();
});

it('does not ask for NATS for somebody who may not read it', async () => {
  shell.role = 'teen';
  const { asked } = open(fleet([box]));
  await screen.findByRole('heading', { level: 1, name: 'Only this hub so far' });
  expect(asked).not.toContain('/v1/engine');
  expect(screen.queryByText('NATS')).toBeNull();
});
