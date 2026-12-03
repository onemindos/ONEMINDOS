// SPDX-License-Identifier: Apache-2.0
// P2: the "Now" layer's rows, from the real action list (pure). What needs you is review only: a row opens the
// Inbox item, and approving happens there with the hold and the biometric check, never in the sheet.
import type { Action, NodeRecord } from '../api/types';
import { actionTitle, isPending, sortByRecent } from '../lib/approvals';
import { agentTasks } from '../disc/signals';

export const NEEDS_MAX = 3;

export interface NeedsRow {
  id: string;
  title: string;
  /** Who asked, in words ("Agent helper"). */
  who: string;
  /** The machine it concerns, when the request names one. */
  place?: string;
  risk?: Action['risk'];
}

function who(a: Action): string {
  const r = a.requested_by;
  if (!r) return 'Someone';
  const kind = r.kind === 'agent' ? 'Agent' : r.kind === 'person' ? 'Person' : r.kind === 'automation' ? 'Automation' : r.kind === 'plugin' ? 'Plugin' : 'Machine';
  return `${kind} ${r.id}`;
}

function placeOf(a: Action, nodes: NodeRecord[] | undefined): string | undefined {
  const id = a.target?.node_id;
  return id ? (nodes ?? []).find((n) => n.node_id === id)?.hostname ?? id : undefined;
}

/** At most three rows, then a count of the rest for "All in Inbox". */
export function needsYou(actions: Action[] | undefined, nodes: NodeRecord[] | undefined): { rows: NeedsRow[]; more: number } {
  const pending = sortByRecent((actions ?? []).filter(isPending));
  const rows = pending.slice(0, NEEDS_MAX).map((a) => ({ id: a.id, title: actionTitle(a), who: who(a), place: placeOf(a, nodes), risk: a.risk }));
  return { rows, more: Math.max(0, pending.length - NEEDS_MAX) };
}

export interface AiRow {
  id: string;
  agent: string;
  task: string;
  place?: string;
  /** Seconds since the box last moved this task (its `updated_at`, else `created_at`). */
  seconds?: number;
}

/** What agents have in flight now, in the box's own words for the task (the action's title). */
export function aiRows(actions: Action[] | undefined, nodes: NodeRecord[] | undefined, nowMs: number): AiRow[] {
  return sortByRecent(agentTasks(actions)).map((a) => {
    const at = Date.parse(a.created_at ?? a.updated_at ?? '');
    return { id: a.id, agent: a.requested_by?.id ?? 'agent', task: actionTitle(a), place: placeOf(a, nodes), seconds: Number.isFinite(at) ? Math.max(0, Math.floor((nowMs - at) / 1000)) : undefined };
  });
}

/** Whether any agent has ever asked anything: only then does the sheet say "No AI tasks running"; otherwise the row is not drawn. */
export function agentsSetUp(actions: Action[] | undefined): boolean {
  return (actions ?? []).some((a) => a.requested_by?.kind === 'agent');
}
