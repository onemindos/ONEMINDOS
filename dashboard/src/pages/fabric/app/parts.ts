// SPDX-License-Identifier: Apache-2.0
// The parts of the Fabric app, its side list, and which address opens which part. The addresses from before Fabric
// was one app (/nodes, /machines, /devices, /onefleet, /control-hub, /add-machine, /migrate) keep working: each is a screen of
// its own in the registry with `partOf: 'fabric'`, so its permission stays the one it had.
import type { NavItem } from '@onemind/ui';
import type { View } from '../../../shell/roles';

export type PartId = 'overview' | 'computers' | 'virtual-machines' | 'phones' | 'devices' | 'services' | 'messages' | 'live' | 'logs' | 'secrets' | 'add';

export interface Part {
  id: PartId;
  label: string;
  group: string;
  icon: NavItem['icon'];
  /** Offered to owners and adults only, as the page it comes from always was. Without it everybody signed in may open the part. */
  pro?: boolean;
  /** Needs the hub's monitoring:read, which a guest, a child and a teen do not have (ROLE_SCOPES in core/onemind_core/identity/scopes.py). */
  monitoring?: boolean;
  /** Not in the side list: the Add button opens it. */
  button?: boolean;
}

export const PARTS: readonly Part[] = [
  { id: 'overview', label: 'Overview', group: '', icon: 'hub', pro: true },
  { id: 'computers', label: 'Computers', group: 'Joined', icon: 'monitor', pro: true },
  { id: 'virtual-machines', label: 'Virtual machines', group: 'Joined', icon: 'layers', pro: true },
  { id: 'phones', label: 'Phones', group: 'Joined', icon: 'phone', pro: true },
  { id: 'devices', label: 'Devices', group: 'Joined', icon: 'radio', monitoring: true },
  { id: 'services', label: 'Apps and services', group: 'Running', icon: 'apps', pro: true },
  { id: 'messages', label: 'Messages', group: 'NATS', icon: 'messages', monitoring: true },
  { id: 'live', label: 'Live events', group: 'NATS', icon: 'live' },
  { id: 'logs', label: 'Logs', group: 'Look inside', icon: 'text', pro: true },
  { id: 'secrets', label: 'Secrets', group: 'Look inside', icon: 'lock', pro: true },
  { id: 'add', label: 'Add', group: '', icon: 'plus', pro: true, button: true },
];

export const partPath = (id: PartId) => (id === 'overview' ? '/fabric' : `/fabric/${id}`);
/** The page of one joined thing. The id is the one GET /v1/fleet gives, e.g. "node:abc" or "vm:web". */
export const thingPath = (id: string) => `/fabric/joined/${encodeURIComponent(id)}`;

/** Whether this person may read a part. The hub decides the same again for every answer. */
export function mayOpen(part: Part, view: View, role?: string | null): boolean {
  if (part.monitoring && (view === 'unknown' || role === 'guest' || role === 'child' || role === 'teen')) return false;
  return !part.pro || view === 'pro';
}

const OLD: Readonly<Record<string, PartId>> = {
  nodes: 'computers', machines: 'virtual-machines', devices: 'devices', onefleet: 'overview', 'add-machine': 'add', migrate: 'add',
};

export type Place = { part: Part; thing?: string };
const part = (id: PartId) => PARTS.find((p) => p.id === id)!;

/** Which part an address opens. `thing` is the joined thing whose page it is. */
export function placeOf(pathname: string, search = ''): Place {
  const [first = '', second = '', third = ''] = pathname.split('/').filter(Boolean);
  if (first === 'control-hub') {
    const tab = new URLSearchParams(search).get('tab');
    return { part: part(tab === 'logs' || tab === 'secrets' ? tab : 'services') };
  }
  const old = OLD[first];
  if (old) return { part: part(old) };
  if (second === 'joined' && third) {
    let thing = third;
    try { thing = decodeURIComponent(third); } catch { /* A broken address names nothing that joined: the page says so. */ }
    return { part: part(partOfThing(thing)), thing };
  }
  return { part: PARTS.find((p) => p.id === second) ?? part('overview') };
}

/** Which list a joined thing belongs to, from the kind its id starts with. */
export function partOfThing(id: string): PartId {
  const kind = id.split(':')[0];
  if (kind === 'node') return 'computers';
  if (kind === 'vm') return 'virtual-machines';
  if (kind === 'device') return 'devices';
  return 'phones';
}
