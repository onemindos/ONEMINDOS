// SPDX-License-Identifier: Apache-2.0
// One notification centre (UI sprint P1): the hub's own notifications (GET /v1/notifications)
// come first, then open alerts (GET /v1/alerts) that have no notification yet, then the facts
// the browser can derive from actions and nodes (adapters.notificationsFrom). A fact the hub
// already reports is never listed twice. Text from the hub is data: the bell renders it as text.
import type { ShellNotification } from '@onemind/ui';
import type { Action } from '../api/types';
import type { AlertInfo, NotificationItem } from '../api/wiring';
import { readableTimes } from '../lib/time';
import { href } from '../shell/routes';

/** Ids carry their origin so a click knows whether to tell the hub or only this browser. */
export const SERVER_PREFIX = 'ntf:';
export const ALERT_PREFIX = 'alr:';
export const isServerId = (id: string) => id.startsWith(SERVER_PREFIX);

function kindFor(topic: string, severity: ShellNotification['severity'], actionId: string | null): ShellNotification['kind'] {
  if (topic === 'approvals' && actionId) return 'approval_waiting';
  if (topic === 'backups' && severity !== 'info') return 'backup_failed';
  if (topic === 'updates') return 'update_applied';
  if (topic === 'nodes' || topic === 'fabric') return 'node_offline';
  return 'info';
}

function topicHref(topic: string, actionId: string | null): string {
  if (actionId) return href.approval(actionId);
  switch (topic) {
    case 'approvals': return href.approvals;
    case 'backups': return href.setting('backups');
    case 'updates': return href.setting('updates');
    case 'nodes':
    case 'fabric': return href.nodes;
    case 'alerts':
    case 'storage':
    case 'monitoring': return href.alerts;
    default: return href.setting('notifications');
  }
}

// The gateway mirrors pending approvals as alerts. The approvals list already counts those.
export function countOpenAlerts(alerts: readonly AlertInfo[]): number {
  return alerts.filter(alert => alert.state === 'open' && alert.type !== 'approval.requested').length;
}

export function fromServer(items: readonly NotificationItem[]): ShellNotification[] {
  return items.map((n) => ({
    id: SERVER_PREFIX + n.id,
    kind: kindFor(n.topic, n.severity, n.action_id),
    severity: n.severity,
    source: n.topic,
    title: n.title,
    body: readableTimes(n.body) || undefined,
    created: n.created_at,
    read: n.read_at !== null,
    href: n.link || topicHref(n.topic, n.action_id),
    ...(n.action_id ? { actionId: n.action_id } : {}),
  }));
}

/** Open alerts the hub has not turned into a notification (yet), so a critical one is never missing. */
export function fromAlerts(alerts: readonly AlertInfo[], covered: ReadonlySet<string>, read: ReadonlySet<string>): ShellNotification[] {
  return alerts
    .filter((a) => a.state === 'open' && !covered.has(a.id))
    .map((a) => {
      const id = ALERT_PREFIX + a.id;
      return { id, kind: kindFor(a.topic ?? 'alerts', a.severity, null), severity: a.severity, source: a.topic ?? 'alerts', title: a.title, body: readableTimes(a.body) || undefined, created: a.opened_at, read: read.has(id), href: a.link || href.alerts };
    });
}

/**
 * Hub notifications and alerts, then the derived ones, newest first. A derived approval is
 * dropped when the hub has a notification for the same action.
 */
export function mergeNotifications(server: readonly NotificationItem[] | undefined, alerts: readonly AlertInfo[] | undefined, derived: readonly ShellNotification[], read: ReadonlySet<string>): ShellNotification[] {
  const hub = fromServer(server ?? []).map((n) => (read.has(n.id) ? { ...n, read: true } : n));
  const actionIds = new Set((server ?? []).map((n) => n.action_id).filter((x): x is string => !!x));
  const alertIds = new Set((server ?? []).map((n) => n.alert_id).filter((x): x is string => !!x));
  const out = [...hub, ...fromAlerts(alerts ?? [], alertIds, read), ...derived.filter((d) => !(d.actionId && actionIds.has(d.actionId)))];
  return out.sort((x, y) => Date.parse(y.created) - Date.parse(x.created));
}

const ASKS = /^Needs your approval:\s*/;
function answer(action: Action | undefined): string {
  switch (action?.state) {
    case undefined: return 'no longer waiting';
    case 'cancelled': return action.decided_by ? 'denied' : 'withdrawn';
    case 'expired': return 'ended without an answer';
    case 'succeeded': return 'approved and done';
    case 'failed': return 'approved, but it did not work';
    case 'outcome_unknown': return 'approved, how it ended is not known';
    default: return 'approved';
  }
}

/**
 * A message "Needs your approval" stays in the list after the request was answered. Then it must not ask again: it says
 * what came of the request. `asOf` is when the list of requests was read; a message newer than that is left alone.
 */
export function answered(items: readonly ShellNotification[], actions: readonly Action[] | undefined, asOf: number | undefined): ShellNotification[] {
  if (!actions || asOf === undefined) return [...items];
  const byId = new Map(actions.map((a) => [a.id, a]));
  return items.map((n) => {
    if (n.kind !== 'approval_waiting' || !n.actionId || Date.parse(n.created) > asOf - 60_000) return n;
    const action = byId.get(n.actionId);
    if (action?.state === 'awaiting_approval' || action?.state === 'requested') return n;
    const what = n.title.replace(ASKS, '');
    return { ...n, kind: 'info', severity: 'info', title: `${what[0]?.toUpperCase() ?? ''}${what.slice(1)}: ${answer(action)}`, body: undefined };
  });
}
