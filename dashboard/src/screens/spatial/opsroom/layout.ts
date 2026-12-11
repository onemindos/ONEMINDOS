// SPDX-License-Identifier: Apache-2.0
/**
 * Where the operations room's windows sit (issue #817). Each window is placed on an arc around the
 * viewer: `angle` turns it left (negative) or right (positive) of straight ahead, `lift` raises
 * (negative) or lowers it, and `width` and `height` size it. The layout is saved only on this device
 * (browser storage), never on the hub: it is a per-headset preference, not shared state.
 */

export type WindowId = 'status' | 'assets' | 'events';
export interface WindowPlace { angle: number; lift: number; width: number; height: number }
export type Layout = Record<WindowId, WindowPlace>;

export const WINDOWS: readonly WindowId[] = ['status', 'assets', 'events'];
export const TITLES: Record<WindowId, string> = { status: 'System status', assets: 'Assets', events: 'Live events' };

/** Inclusive bounds for each field: a window never turns behind the viewer or shrinks to nothing. */
export const LIMITS: Record<keyof WindowPlace, readonly [number, number]> = {
  angle: [-75, 75], lift: [-240, 240], width: [240, 720], height: [180, 600],
};
/** One press of a move or size control. */
export const STEP = { angle: 5, lift: 20, size: 40 } as const;

export const DEFAULT_LAYOUT: Layout = {
  status: { angle: -35, lift: 0, width: 360, height: 320 },
  assets: { angle: 0, lift: 0, width: 360, height: 320 },
  events: { angle: 35, lift: 0, width: 360, height: 320 },
};

/** Versioned so an older saved shape is ignored instead of misread. */
export const STORAGE_KEY = 'onemind.spatial.opsroom.layout.v1';

const clamp = (v: number, [lo, hi]: readonly [number, number]) => Math.min(hi, Math.max(lo, Math.round(v)));

export function clampPlace(p: WindowPlace): WindowPlace {
  return {
    angle: clamp(p.angle, LIMITS.angle), lift: clamp(p.lift, LIMITS.lift),
    width: clamp(p.width, LIMITS.width), height: clamp(p.height, LIMITS.height),
  };
}

export function moveBy(layout: Layout, id: WindowId, dAngle: number, dLift: number): Layout {
  const p = layout[id];
  return { ...layout, [id]: clampPlace({ ...p, angle: p.angle + dAngle, lift: p.lift + dLift }) };
}

export function resizeBy(layout: Layout, id: WindowId, dWidth: number, dHeight: number): Layout {
  const p = layout[id];
  return { ...layout, [id]: clampPlace({ ...p, width: p.width + dWidth, height: p.height + dHeight }) };
}

/** A layout from untrusted storage: every window with four finite numbers, clamped; otherwise null. */
export function parseLayout(raw: unknown): Layout | null {
  if (!raw || typeof raw !== 'object') return null;
  const out = {} as Layout;
  for (const id of WINDOWS) {
    const p = (raw as Record<string, unknown>)[id] as Record<string, unknown> | undefined;
    if (!p || typeof p !== 'object') return null;
    const nums = [p.angle, p.lift, p.width, p.height];
    if (!nums.every(n => typeof n === 'number' && Number.isFinite(n))) return null;
    out[id] = clampPlace(p as unknown as WindowPlace);
  }
  return out;
}

/** Browser storage, or null where it is blocked (private windows, previews): the room still works. */
function storage(): Storage | null {
  try { return window.localStorage; } catch { return null; }
}

export function loadLayout(store: Storage | null = storage()): Layout | null {
  try {
    const text = store?.getItem(STORAGE_KEY);
    return text ? parseLayout(JSON.parse(text)) : null;
  } catch { return null; }
}

/** True when the layout was written; false when this browser keeps nothing. */
export function saveLayout(layout: Layout, store: Storage | null = storage()): boolean {
  try {
    if (!store) return false;
    store.setItem(STORAGE_KEY, JSON.stringify(layout));
    return true;
  } catch { return false; }
}
