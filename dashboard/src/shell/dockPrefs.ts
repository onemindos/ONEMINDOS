// SPDX-License-Identifier: Apache-2.0
// The dynamic dock's memory, one slot per person (data/prefs.ts personStorage): which places and apps the person
// pinned, in what order, and the few they opened last. Pure functions here; SpacesDock holds the state.
// Nothing is lost silently: a place that is not pinned is still in the launcher, and one you just opened or
// that is running shows in the dock until it falls off the recent list.
import { personStorage } from '../data/prefs';

/** The shipped pins (Atlas dock): Home, OneMap, Approvals, Files, Market, Backups, Machines, Fabric. */
export const DEFAULT_PINS: readonly string[] = ['home', 'map', 'approvals', 'files', 'market', 'backups', 'machines', 'fabric'];
/** The Home document accepts up to eight ordered dock pins. */
export const MAX_DOCK_PINS = 8;
/** How many recently opened places stay in the dock beside the running ones. */
export const RECENT_LIMIT = 4;
const KEY = 'dock.v1';

export interface DockPrefs {
  /** Pinned ids in dock order. Undefined until the person changes it: then the shipped pins apply. */
  pinned?: string[];
  /** Most recently opened first. */
  recent: string[];
}

export const EMPTY_PREFS: DockPrefs = { recent: [] };

const uniq = (ids: readonly string[]) => ids.filter((id, i) => ids.indexOf(id) === i);

export function pinnedIds(prefs: DockPrefs, defaults: readonly string[] = DEFAULT_PINS): string[] {
  return uniq(prefs.pinned ?? defaults);
}

export function pin(prefs: DockPrefs, id: string, defaults: readonly string[] = DEFAULT_PINS): DockPrefs {
  const now = pinnedIds(prefs, defaults);
  return now.includes(id) ? prefs : { ...prefs, pinned: [...now, id], recent: prefs.recent.filter((r) => r !== id) };
}

export function unpin(prefs: DockPrefs, id: string, defaults: readonly string[] = DEFAULT_PINS): DockPrefs {
  const now = pinnedIds(prefs, defaults);
  return now.includes(id) ? { ...prefs, pinned: now.filter((p) => p !== id) } : prefs;
}

/** Move a pinned id one place earlier (-1) or later (1); the ends stay put. */
export function move(prefs: DockPrefs, id: string, by: -1 | 1, defaults: readonly string[] = DEFAULT_PINS): DockPrefs {
  const now = pinnedIds(prefs, defaults);
  const from = now.indexOf(id);
  const to = from + by;
  if (from < 0 || to < 0 || to >= now.length) return prefs;
  const next = [...now];
  [next[from], next[to]] = [next[to]!, next[from]!];
  return { ...prefs, pinned: next };
}

/** Put `id` just before `before` (drag and drop); `before` undefined puts it last. */
export function moveBefore(prefs: DockPrefs, id: string, before: string | undefined, defaults: readonly string[] = DEFAULT_PINS): DockPrefs {
  const now = pinnedIds(prefs, defaults);
  if (!now.includes(id) || id === before) return prefs;
  const rest = now.filter((p) => p !== id);
  const at = before === undefined ? rest.length : rest.indexOf(before);
  if (at < 0) return prefs;
  rest.splice(at, 0, id);
  return { ...prefs, pinned: rest };
}

/** Note that the person opened `id`. Pinned places are not repeated in the recent list. */
export function touch(prefs: DockPrefs, id: string, defaults: readonly string[] = DEFAULT_PINS): DockPrefs {
  if (pinnedIds(prefs, defaults).includes(id) || prefs.recent[0] === id) return prefs;
  return { ...prefs, recent: [id, ...prefs.recent.filter((r) => r !== id)].slice(0, RECENT_LIMIT) };
}

export interface DockView {
  /** Pinned ids that exist for this person, in the saved order. */
  pinned: string[];
  /** Running (not pinned) first, then recent (not pinned, not running): the dynamic part. */
  dynamic: { id: string; running: boolean }[];
}

/** What the dock draws, given what exists for this person and what is open now. */
export function dockView(prefs: DockPrefs, available: readonly string[], running: readonly string[], defaults: readonly string[] = DEFAULT_PINS): DockView {
  const pinned = pinnedIds(prefs, defaults).filter((id) => available.includes(id));
  const open = uniq(running).filter((id) => available.includes(id) && !pinned.includes(id));
  const recent = prefs.recent.filter((id) => available.includes(id) && !pinned.includes(id) && !open.includes(id));
  return { pinned, dynamic: [...open.map((id) => ({ id, running: true })), ...recent.map((id) => ({ id, running: false }))] };
}

function valid(value: unknown): DockPrefs | undefined {
  if (!value || typeof value !== 'object') return undefined;
  const { pinned, recent } = value as Record<string, unknown>;
  const ids = (v: unknown) => Array.isArray(v) && v.every((x) => typeof x === 'string' && x.length < 80);
  if (pinned !== undefined && !ids(pinned)) return undefined;
  if (!ids(recent)) return undefined;
  return { ...(pinned ? { pinned: uniq(pinned as string[]) } : {}), recent: uniq(recent as string[]).slice(0, RECENT_LIMIT) };
}

export function loadDockPrefs(person: string | undefined): DockPrefs {
  if (!person) return EMPTY_PREFS;
  try {
    const raw = personStorage(person)?.getItem(KEY);
    return (raw ? valid(JSON.parse(raw)) : undefined) ?? EMPTY_PREFS;
  } catch {
    return EMPTY_PREFS;
  }
}

export function saveDockPrefs(person: string | undefined, prefs: DockPrefs): void {
  if (!person) return;
  try {
    personStorage(person)?.setItem(KEY, JSON.stringify(prefs));
  } catch {
    // The dock still works for this visit; it just is not remembered.
  }
}
