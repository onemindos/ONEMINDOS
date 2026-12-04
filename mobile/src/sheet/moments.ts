// SPDX-License-Identifier: Apache-2.0
// P2: the moments rail and Pick up rows (research/ONEMIND-EXPERIENCE.md sections 2.8 and 3.3). The box has no route for
// either yet (the moments registry and the continuity record are later box work, X-tasks), so the sheet draws these
// layers only when it is handed real items and hides them otherwise. The rules are already enforced here: a rail
// holds at most five moments, ordered by class (attention, then timely, then info) and then by time, and a moment
// without an expiry, or one that has expired, is never shown.

export type MomentClass = 'attention' | 'timely' | 'info';

export interface Moment {
  id: string;
  app: string;
  title: string;
  class: MomentClass;
  /** ISO time the moment stops being true. Required. */
  expires_at: string;
  created_at: string;
  /** The deep link it opens. */
  link?: string;
}

const ORDER: Record<MomentClass, number> = { attention: 0, timely: 1, info: 2 };
export const RAIL_MAX = 5;

export function moments(items: Moment[] | undefined, nowMs: number): Moment[] {
  return (items ?? [])
    .filter((m) => Number.isFinite(Date.parse(m.expires_at)) && Date.parse(m.expires_at) > nowMs)
    .sort((a, b) => ORDER[a.class] - ORDER[b.class] || Date.parse(b.created_at) - Date.parse(a.created_at))
    .slice(0, RAIL_MAX);
}

/** The newest item open on another of the person's own devices, within 12 hours. One row per device. */
export interface PickUp {
  device: string;
  title: string;
  opened_at: string;
  link?: string;
}

export const PICKUP_WINDOW_MS = 12 * 3600_000;

export function pickUps(items: PickUp[] | undefined, nowMs: number): PickUp[] {
  const newest = new Map<string, PickUp>();
  for (const p of items ?? []) {
    const at = Date.parse(p.opened_at);
    if (!Number.isFinite(at) || nowMs - at > PICKUP_WINDOW_MS || at > nowMs + 60_000) continue;
    const cur = newest.get(p.device);
    if (!cur || at > Date.parse(cur.opened_at)) newest.set(p.device, p);
  }
  return [...newest.values()].sort((a, b) => Date.parse(b.opened_at) - Date.parse(a.opened_at));
}
