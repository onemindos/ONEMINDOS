// SPDX-License-Identifier: Apache-2.0
// G3b: what the phone keeps of the box's read-only screens so they still open when the box is out of reach.
// These are copies for reading. Nothing here is ever sent back, and an approval is never decided from a copy.
import type { Action, AlertRecord, InboxItem } from '../api/types';
import { isPending } from '../lib/approvals';

export type SnapshotKind = 'inbox' | 'approvals' | 'spaces' | 'map';

export const SNAPSHOT_WORD: Record<SnapshotKind, string> = { inbox: 'Inbox', approvals: 'Needs you', spaces: 'Spaces', map: 'Map' };

export interface Saved<T> {
  value: T;
  /** Phone time (ms) the copy was taken. */
  savedAt: number;
}

export interface InboxCopy {
  inbox?: InboxItem[];
  alerts?: AlertRecord[];
}

/** How many already-decided requests are kept for the Decided tab. Everything still waiting is kept. */
export const KEEP_DECIDED = 30;

/** Every request still waiting, plus the newest few decided ones. */
export function trimApprovals(actions: Action[]): Action[] {
  const recent = (a: Action) => Date.parse(a.updated_at ?? a.decided_at ?? a.created_at ?? '') || 0;
  const waiting = actions.filter(isPending);
  const decided = actions.filter((a) => !isPending(a)).sort((x, y) => recent(y) - recent(x)).slice(0, KEEP_DECIDED);
  return [...waiting, ...decided];
}

/** Alerts that are not resolved: a resolved alert is not shown in the Inbox anyway. */
export const openAlerts = (alerts: AlertRecord[] | undefined): AlertRecord[] | undefined => alerts?.filter((a) => a.state !== 'resolved');
