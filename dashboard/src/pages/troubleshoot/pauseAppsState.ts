// SPDX-License-Identifier: Apache-2.0
// What the hub says about pausing the installed apps, read strictly: an answer this page does not understand is an
// error (state unknown), never a guess. Nothing here changes anything.
import type { OneMind, components } from '@onemind/sdk';
import { viaSdk } from '../../lib/gateway';

type StopView = components['schemas']['StopView'];
export type Hold = Pick<StopView, 'id' | 'level' | 'duration' | 'created_at' | 'expires_at' | 'targets'> & { kind: string; of: string | null };
export interface AppRow { id: string; name: string; status: string }
export interface Snapshot {
  account: { id: string; owner: boolean };
  apps: AppRow[];
  /** Every Stop that is active now, whatever it covers. */
  holds: Hold[];
  /** The hub lists its latest Stops only (core/onemind_core/stop.py): an older active one may be missing. */
  cutOff: boolean;
}
const LISTED = 100;

const text = (value: unknown): value is string => typeof value === 'string' && value !== '';
const record = (value: unknown): Record<string, unknown> => {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error('The hub returned an answer this page cannot read.');
  return value as Record<string, unknown>;
};
const rows = (value: unknown): Record<string, unknown>[] => {
  if (!Array.isArray(value)) throw new Error('The hub returned an answer this page cannot read.');
  return value.map(record);
};

/** One Stop as the hub describes it, with whether it is still active. */
export function holdOf(value: unknown): Hold & { active: boolean } {
  const row = record(value), scope = record(row.scope);
  const targets = rows(row.targets);
  const valid = text(row.id) && typeof row.active === 'boolean' && text(scope.kind) && (scope.kind === 'everything' || text(scope.id))
    && ['pause', 'freeze', 'safe_state'].includes(String(row.level)) && ['15m', '1h', 'until_resumed'].includes(String(row.duration))
    && text(row.created_at) && (row.expires_at === null || text(row.expires_at))
    && targets.every(target => text(target.kind) && text(target.id) && text(target.status) && typeof target.detail === 'string');
  if (!valid) throw new Error('The hub returned a Stop this page cannot read.');
  const stop = value as StopView;
  return {
    id: stop.id, active: stop.active, kind: stop.scope.kind, of: stop.scope.id ?? null, level: stop.level, duration: stop.duration,
    created_at: stop.created_at, expires_at: stop.expires_at,
    targets: stop.targets.map(({ kind, id, status, detail }) => ({ kind, id, status, detail })),
  };
}

/** The apps, the active Stops and, last, who is signed in. `fresh` never shares an answer that is already on its way. */
export async function readSnapshot(client: OneMind, fresh = false): Promise<Snapshot> {
  const get = (path: string) => viaSdk(() => client.call<unknown>({ method: 'GET', path, headers: fresh ? { 'Cache-Control': 'no-store' } : undefined }));
  const [apps, stops] = await Promise.all([get('/v1/apps'), get('/v1/stop')]);
  const who = record(record(await get('/v1/me')).principal);
  if (!text(who.id)) throw new Error('The hub did not say who is signed in.');
  return {
    account: { id: who.id, owner: who.kind === 'person' && who.role === 'owner' },
    apps: rows(apps).map(app => {
      if (!text(app.id) || !text(app.status) || typeof app.installed !== 'boolean') throw new Error('The hub returned an app this page cannot read.');
      // The two fields of one answer must agree before the app counts as running.
      const status = app.installed === (app.status === 'installed') ? app.status : 'unknown';
      return { id: app.id, name: text(app.name) ? app.name : app.id, status };
    }).filter(app => app.status !== 'not_installed').sort((a, b) => a.id.localeCompare(b.id)),
    holds: rows(stops).filter(stop => stop.active !== false).map(holdOf).filter(stop => stop.active),
    cutOff: rows(stops).length >= LISTED,
  };
}

export const isGroup = (hold: Hold) => hold.kind === 'category' && hold.of === 'apps';
export const isNamedApp = (hold: Hold) => hold.kind === 'app';
/** Everything as a pause only holds requests; the stricter levels also switch the apps off (core/onemind_core/stop.py). */
export const isWide = (hold: Hold) => hold.kind === 'everything' && hold.level !== 'pause';

/** What the group hold takes: exactly the apps the hub calls installed. */
export const eligible = (now: Snapshot) => now.apps.filter(app => app.status === 'installed');
export const failed = (now: Snapshot) => now.apps.filter(app => app.status === 'failed');
/** Left alone by the group hold as well, although the app may still run. Its own Stop is allowed (core/onemind_core/lifecycle.py). */
export const unknown = (now: Snapshot) => now.apps.filter(app => app.status === 'unknown');
/** The apps the group hold leaves alone, each with the reason. */
export function excluded(now: Snapshot): { app: AppRow; why: string }[] {
  return now.apps.filter(app => app.status !== 'installed' && app.status !== 'failed').map(app => ({
    app,
    why: app.status === 'stopped' ? 'already stopped. It stays stopped after Resume.'
      : app.status === 'unknown' ? 'state unknown. It may still be running.'
      : `busy (${app.status.replace(/_/g, ' ')}). It may still be running or start again.`,
  }));
}

/** An approval for this app cannot go ahead while one of these is active. */
export const approvalHeld = (now: Snapshot, appId: string) => now.holds.some(hold =>
  isGroup(hold) || hold.kind === 'everything' || (hold.kind === 'category' && hold.of === 'actions') || (isNamedApp(hold) && hold.of === appId));

const names = (apps: AppRow[]) => apps.map(app => app.name).join(', ');

/** Why the apps cannot be paused as a group now; undefined when they can. */
export function pauseBlocked(now: Snapshot): string | undefined {
  if (now.holds.some(isGroup)) return 'The installed apps already have a group pause. Resume it before you start another.';
  if (now.holds.some(isWide)) return 'A Stop of everything already covers the apps. Review and resume that one first.';
  const broken = failed(now);
  if (broken.length) return `Failed: ${names(broken)}. Each failed app needs its own approved Stop first. The group pause would skip it and then hold that approval.`;
  if (!eligible(now).length) return 'No installed app can be paused now.';
  return undefined;
}

export type Review = { kind: 'pause'; seen: Snapshot } | { kind: 'resume'; seen: Snapshot; hold: Hold };

/** Throws unless what the person reviewed is still exactly what the hub says, for the same owner. */
export function assertUnchanged(review: Review, now: Snapshot): void {
  if (now.account.id !== review.seen.account.id) throw new Error('Another account is signed in now. Review it again.');
  if (!now.account.owner) throw new Error('Only the owner can pause or resume the apps.');
  if (review.kind === 'resume') {
    const same = now.holds.find(hold => hold.id === review.hold.id);
    if (!same || !isGroup(same) || JSON.stringify(same) !== JSON.stringify(review.hold)) throw new Error('This pause changed or is no longer active. Review the current one.');
  } else {
    const blocked = pauseBlocked(now);
    if (blocked) throw new Error(blocked);
    if (JSON.stringify(now.apps) !== JSON.stringify(review.seen.apps)) throw new Error('The list of apps changed. Review it again.');
  }
  if (JSON.stringify(now.holds) !== JSON.stringify(review.seen.holds)) throw new Error('Another Stop changed. Review it again.');
}

/** The hub's own count, from when the hold was made. */
export function counted(hold: Hold) {
  const apps = hold.targets.filter(target => target.kind === 'app');
  return {
    apps,
    confirmed: apps.filter(target => target.status === 'confirmed').length,
    open: hold.targets.filter(target => target.status !== 'confirmed'),
  };
}
