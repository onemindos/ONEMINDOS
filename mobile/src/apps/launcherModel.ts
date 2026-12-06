// SPDX-License-Identifier: Apache-2.0
// The Apps launcher (G1h) as pure functions: which group an app sits in, search, and the small status tags.
// Everything shown comes from the box's registry (`GET /v1/builtin-apps`): name, icon, colour, state. The group a
// registry app sits in is the phone's own filing (the registry has no category), so an id it does not know goes to
// "More" rather than being hidden.
import type { BuiltinApp } from '../api/client';
import type { StatusView } from '../api/types';
import { healthState } from '../lib/health';

export type Group = 'daily' | 'home' | 'media' | 'tools' | 'box' | 'more';
export const GROUPS: ReadonlyArray<{ id: Group; label: string }> = [
  { id: 'daily', label: 'Daily' },
  { id: 'home', label: 'Home & site' },
  { id: 'media', label: 'Media' },
  { id: 'tools', label: 'Tools' },
  { id: 'box', label: 'Your box' },
];

const FILED: Record<Group, string[]> = {
  daily: ['notes', 'calendar', 'contacts', 'messages', 'mail', 'calls', 'files', 'clock', 'calculator', 'weather', 'recorder', 'boards', 'home'],
  home: ['find', 'nearby', 'onemap', 'cameras', 'tak', 'wellness', 'family'],
  media: ['photos', 'media', 'library', 'news'],
  tools: ['agents', 'automation', 'studio', 'terminal', 'vault', 'fabric', 'projects', 'legacy', 'onemcp'],
  box: ['approvals', 'backups', 'health', 'machines', 'onefleet', 'network', 'settings', 'updates', 'feed', 'market'],
  more: [],
};
const GROUP_OF = new Map<string, Group>(Object.entries(FILED).flatMap(([g, ids]) => ids.map(id => [id, g as Group] as const)));
export const groupOf = (app: Pick<BuiltinApp, 'id'>): Group => GROUP_OF.get(app.id) ?? 'more';

/** Market is its own screen, so it is not a tile in the launcher. */
export const launcherApps = (apps: BuiltinApp[]) => apps.filter(app => app.id !== 'market');

export function searchApps(apps: BuiltinApp[], query: string): BuiltinApp[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return apps;
  return apps.filter(app => {
    const hay = `${app.name} ${app.id} ${app.description ?? ''}`.toLowerCase();
    return words.every(w => hay.includes(w));
  });
}

/** Apps in one group, in the box's order. */
export const inGroup = (apps: BuiltinApp[], group: Group) => apps.filter(app => groupOf(app) === group);

/** Which apps the phone opens itself; the rest hand over to the dashboard. */
const NATIVE_EXISTING = new Set([
  'home', 'onemap', 'approvals', 'files', 'photos', 'backups', 'machines', 'settings', 'network', 'updates', 'agents', 'automation',
  'family', 'feed', 'health', 'find', 'calls', 'nearby', 'weather', 'market', 'messages', 'recorder', 'calculator', 'clock', 'media', 'news', 'library',
]);
export const opensOnPhone = (app: BuiltinApp) => app.state === 'records' || NATIVE_EXISTING.has(app.id);

/** The box's health source an app stands for (`GET /v1/status`). */
const SOURCE_OF: Record<string, 'approvals' | 'backups' | 'updates' | 'mesh' | undefined> = {
  approvals: 'approvals', backups: 'backups', updates: 'updates', network: 'mesh',
};

export interface Tag { short: string; long: string; tone: 'ok' | 'warn' | 'bad' | 'info' | 'neutral' }

/** The status tags for one app: nothing when nothing is worth saying. */
export function tagsFor(app: BuiltinApp, status: StatusView | undefined, pending: number): Tag[] {
  const tags: Tag[] = [];
  if (app.state === 'unavailable') return [{ short: 'Unavailable', long: 'unavailable on this box', tone: 'neutral' }];
  const source = SOURCE_OF[app.id];
  const src = source ? status?.[source] : undefined;
  const state = src ? healthState(src.state) : undefined;
  if (app.id === 'approvals' && pending > 0) tags.push({ short: String(pending), long: `${pending} waiting for you`, tone: 'warn' });
  else if (app.id === 'updates' && (state === 'attention' || state === 'critical')) tags.push({ short: 'Update', long: 'an update is waiting', tone: 'info' });
  else if (app.id === 'backups' && state === 'attention' && /not set up/i.test(src?.summary ?? '')) tags.push({ short: 'Set up', long: 'needs set-up: no backup destination yet', tone: 'warn' });
  else if (source && source !== 'approvals' && (state === 'attention' || state === 'critical')) tags.push({ short: 'Look', long: `needs a look: ${src?.summary ?? 'see details'}`, tone: state === 'critical' ? 'bad' : 'warn' });
  if (!opensOnPhone(app)) tags.push({ short: 'Dashboard', long: 'opens on the dashboard', tone: 'neutral' });
  return tags;
}
