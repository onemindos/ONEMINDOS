// SPDX-License-Identifier: Apache-2.0
// What each live panel says, worked out from what the box actually returned. No sample values: when the box
// has nothing (or could not be read) the card says so and names the next step.
import type { Action, AlertRecord, BackupStatus, CatalogApp, FileRoot, GeoSite, NodeRecord, OsUpdateStatus, StatusView } from '../api/types';
import type { BuiltinApp } from '../api/client';
import { HEALTH_WORD, healthState } from '../lib/health';
import { formatAgo, secondsSince } from '../lib/time';
import type { Tone } from '../ui/bits';

export interface Summary { headline: string; detail?: string; tone: Tone }
const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

export function healthSummary(status: StatusView | undefined): Summary {
  if (!status) return { headline: 'Not read yet', detail: 'The box has not answered for health.', tone: 'neutral' };
  const state = healthState(status.state);
  const sources = ['alerts', 'approvals', 'apps', 'storage', 'backups', 'updates', 'mesh'] as const;
  const off = sources.filter(k => healthState(status[k]?.state) !== 'ok').length;
  return {
    headline: HEALTH_WORD[state],
    detail: off === 0 ? 'Every source reports OK' : `${plural(off, 'source')} to look at`,
    tone: state === 'ok' ? 'ok' : state === 'attention' ? 'warn' : state === 'critical' ? 'bad' : 'neutral',
  };
}

export function approvalsSummary(actions: Action[] | undefined, pending: number): Summary {
  if (actions === undefined) return { headline: 'Unavailable', detail: 'Approvals are unavailable.', tone: 'neutral' };
  return { headline: `${pending} awaiting a decision`, detail: pending ? 'Open to review' : 'Nothing is waiting for you', tone: pending ? 'warn' : 'ok' };
}

export function inboxSummary(unread: number, alerts: AlertRecord[] | undefined): Summary {
  if (alerts === undefined) return { headline: `${plural(unread, 'unread notice')}`, tone: unread ? 'info' : 'neutral' };
  const open = alerts.filter(a => a.state === 'open').length;
  return {
    headline: open ? plural(open, 'open alert') : 'No open alerts',
    detail: unread ? plural(unread, 'unread notice') : 'Nothing unread',
    tone: open ? 'warn' : 'ok',
  };
}

export function nodesSummary(nodes: NodeRecord[] | undefined): Summary {
  if (nodes === undefined) return { headline: 'Unavailable', detail: 'Your role cannot list machines.', tone: 'neutral' };
  if (!nodes.length) return { headline: 'No machines yet', detail: 'Add a machine from Nodes.', tone: 'neutral' };
  const online = nodes.filter(n => n.status === 'online').length;
  return { headline: `${online} of ${nodes.length} online`, detail: plural(nodes.length, 'machine'), tone: online === nodes.length ? 'ok' : 'warn' };
}

export function appsSummary(apps: CatalogApp[] | undefined, builtin: BuiltinApp[] | undefined): Summary {
  const installed = (apps ?? []).filter(a => a.installed).length;
  const total = installed + (builtin?.length ?? 0);
  if (apps === undefined && builtin === undefined) return { headline: 'Unavailable', detail: 'The box has not listed its apps.', tone: 'neutral' };
  if (!total) return { headline: 'No apps yet', detail: 'Install one from the Market.', tone: 'neutral' };
  return { headline: plural(total, 'app'), detail: `${installed} installed, ${builtin?.length ?? 0} built in`, tone: 'neutral' };
}

export function sitesSummary(sites: GeoSite[]): Summary {
  return sites.length
    ? { headline: plural(sites.length, 'site'), detail: 'Open the map', tone: 'neutral' }
    : { headline: 'No sites yet', detail: 'Place your box on the map from the dashboard.', tone: 'neutral' };
}

export function backupsSummary(b: BackupStatus, now: number): Summary {
  if (b.health === 'not_configured') return { headline: 'Not set up', detail: 'No backup destination yet.', tone: 'warn' };
  const last = b.last_success_at ? formatAgo(secondsSince(b.last_success_at, now)) : undefined;
  const word = b.health === 'ok' ? 'Backed up' : b.health === 'stale' ? 'Backup is stale' : b.health === 'failing' ? 'Backup failing' : 'Unknown';
  return {
    headline: word,
    detail: last ? `Last good copy ${last}` : 'No successful copy yet',
    tone: b.health === 'ok' ? 'ok' : b.health === 'failing' ? 'bad' : 'warn',
  };
}

export function filesSummary(roots: FileRoot[]): Summary {
  if (!roots.length) return { headline: 'No places yet', detail: 'Your box has no file places for you.', tone: 'neutral' };
  const used = roots.reduce((n, r) => n + (r.used_bytes ?? 0), 0);
  const gb = used / 1e9;
  return { headline: plural(roots.length, 'place'), detail: used ? `${gb >= 10 ? Math.round(gb) : gb.toFixed(1)} GB used` : undefined, tone: 'neutral' };
}

export function updatesSummary(u: OsUpdateStatus): Summary {
  const waiting = u.nodes.filter(n => n.available_version && n.available_version !== n.current_version).length;
  if (!u.nodes.length) return { headline: 'No machines reporting', tone: 'neutral' };
  return waiting
    ? { headline: plural(waiting, 'update') + ' waiting', detail: 'Open to review', tone: 'warn' }
    : { headline: 'Up to date', detail: plural(u.nodes.length, 'machine') + ' checked', tone: 'ok' };
}

export function activitySummary(actions: Action[] | undefined): Summary {
  if (actions === undefined) return { headline: 'Unavailable', detail: 'Your role cannot read requests.', tone: 'neutral' };
  return actions.length
    ? { headline: plural(actions.length, 'recent request'), detail: 'Open the activity list', tone: 'neutral' }
    : { headline: 'Nothing yet', detail: 'Requests show here as they happen.', tone: 'neutral' };
}
