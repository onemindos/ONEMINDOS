// SPDX-License-Identifier: Apache-2.0
// P2: the quick actions of the OneMind sheet (research/ONEMIND-EXPERIENCE.md section 2.3, layer 3). Up to eight chips
// that change by WRITTEN rules, no learning model, and every chip can say why it is shown ("hold to see why").
// Rules, in order: role, what the box offers, time of day, this phone's own habits (counted on this phone only).
// Mode and STOP are always the last two chips, so one hand never reaches for the top bar. Chips only open things;
// none approves, stops or changes the world by itself.

export type Window = 'morning' | 'day' | 'evening';

export interface WindowHours {
  /** First hour (0-23) of each window; the evening runs until the morning starts. */
  morning: number;
  day: number;
  evening: number;
}

export const DEFAULT_WINDOWS: WindowHours = { morning: 5, day: 11, evening: 18 };

export function windowOf(hour: number, w: WindowHours = DEFAULT_WINDOWS): Window {
  if (hour >= w.evening || hour < w.morning) return 'evening';
  return hour >= w.day ? 'day' : 'morning';
}

export type ChipId = 'brief' | 'talk' | 'photos' | 'files' | 'backups' | 'map' | 'spaces' | 'inbox' | 'night' | 'mode' | 'stop';

export interface ChipDef {
  id: ChipId;
  label: string;
  /** Roles that may use it; omitted means every signed-in role. */
  roles?: string[];
  /** The box route (or phone capability) it needs; a chip whose app is not set up is not drawn. */
  needs?: (c: QuickContext) => boolean;
  /** Windows in which it is moved to the front. */
  first?: Window;
}

export interface QuickContext {
  role: string | undefined;
  hour: number;
  windows?: WindowHours;
  /** The routes this box serves (`Features.has`). */
  has: (op: string) => boolean;
  /** Whether the owner's mode sheet and STOP sheet exist on this phone (the Stop and mode PR). */
  canMode: boolean;
  canStop: boolean;
  /** How often this phone opened each chip in each window: counted on this phone, never sent anywhere. */
  habits?: Partial<Record<Window, Partial<Record<ChipId, number>>>>;
  pinned?: ChipId[];
  hidden?: ChipId[];
  /** "Keep my quick actions fixed": adapting is off. */
  fixed?: boolean;
}

const BRIEFING = 'GET /v1/legacy/briefing';
const TURNS = 'POST /v1/legacy/turns';

export const CHIPS: ChipDef[] = [
  { id: 'brief', label: 'Brief me', needs: (c) => c.has(BRIEFING), first: 'morning' },
  { id: 'talk', label: 'Talk to Legacy', needs: (c) => c.has(TURNS) },
  { id: 'spaces', label: 'Spaces' },
  { id: 'map', label: 'Map' },
  { id: 'inbox', label: 'Inbox', needs: (c) => c.has('GET /v1/notifications') },
  { id: 'photos', label: 'Photo backup', roles: ['owner', 'adult', 'teen'] },
  { id: 'files', label: 'Files', needs: (c) => c.has('GET /v1/files/roots') },
  { id: 'backups', label: 'Backups', roles: ['owner'], needs: (c) => c.has('GET /v1/backups/status') },
  { id: 'night', label: 'Night mode', roles: ['owner'], needs: (c) => c.canMode, first: 'evening' },
];

/** Fixed, always last: the mode chip (anyone signed in sees it; only the owner may change it) and STOP (owner). */
const FIXED: ChipDef[] = [
  { id: 'mode', label: 'Mode', needs: (c) => c.canMode },
  { id: 'stop', label: 'Stop', roles: ['owner'], needs: (c) => c.canStop },
];

export interface Chip {
  id: ChipId;
  label: string;
  pinned: boolean;
  /** The written rule that put it here, in plain words. */
  reason: string;
}

const WINDOW_WORD: Record<Window, string> = { morning: 'morning', day: 'daytime', evening: 'evening' };

function allowed(d: ChipDef, c: QuickContext): boolean {
  if (d.roles && (!c.role || !d.roles.includes(c.role))) return false;
  return d.needs ? d.needs(c) : true;
}

/** At most eight chips (including the two fixed ones), with the reason each is shown. */
export function quickActions(c: QuickContext, max = 8): Chip[] {
  const hidden = new Set(c.hidden ?? []);
  const fixed = FIXED.filter((d) => allowed(d, c));
  const win = windowOf(c.hour, c.windows);
  const pool = CHIPS.filter((d) => allowed(d, c) && !hidden.has(d.id));
  const pinned = (c.pinned ?? []).filter((id) => pool.some((d) => d.id === id));

  const habit = (id: ChipId) => c.habits?.[win]?.[id] ?? 0;
  const topHabits = c.fixed ? [] : [...pool].filter((d) => habit(d.id) > 0).sort((a, b) => habit(b.id) - habit(a.id)).slice(0, 2).map((d) => d.id);
  const reasonFor = (d: ChipDef): string => {
    if (pinned.includes(d.id)) return 'Shown because you pinned it.';
    if (c.fixed) return 'Shown because you keep your quick actions fixed.';
    if (d.first === win) return `Shown first because it is ${win === 'day' ? 'daytime' : WINDOW_WORD[win]}.`;
    if (topHabits.includes(d.id)) return `Shown because you use it most in the ${WINDOW_WORD[win]} on this phone.`;
    return d.roles ? `Shown because your role (${c.role}) may use it.` : 'Shown because your box offers it.';
  };

  const rank = (d: ChipDef): number => {
    if (pinned.includes(d.id)) return pinned.indexOf(d.id);
    if (c.fixed) return 100 + pool.indexOf(d);
    if (d.first === win) return 20;
    if (topHabits.includes(d.id)) return 30 + topHabits.indexOf(d.id);
    return 100 + pool.indexOf(d);
  };
  const room = Math.max(0, max - fixed.length);
  const body = [...pool].sort((a, b) => rank(a) - rank(b)).slice(0, room);
  const out: Chip[] = body.map((d) => ({ id: d.id, label: d.label, pinned: pinned.includes(d.id), reason: reasonFor(d) }));
  for (const d of fixed) out.push({ id: d.id, label: d.label, pinned: false, reason: 'Always shown last, so one hand reaches it.' });
  return out;
}

/** Count one use of a chip in the current window (this phone only). */
export function bumpHabit(h: QuickContext['habits'], win: Window, id: ChipId): NonNullable<QuickContext['habits']> {
  const cur = h ?? {};
  return { ...cur, [win]: { ...cur[win], [id]: (cur[win]?.[id] ?? 0) + 1 } };
}
