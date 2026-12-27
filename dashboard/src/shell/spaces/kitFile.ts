// SPDX-License-Identifier: Apache-2.0
import { uuid4 } from '@onemind/sdk';
import { routeFor } from '../wm/ScreenRoutes';
import { isSpaceWindowPath, LAYOUTS, MAX_SAVED_LAYOUTS, MAX_TABS, SPLIT_MAX, SPLIT_MIN,
  type Layout, type SavedSpaceLayout, type Space, type SpaceSlot, type SpaceWindow } from './model';

export const MAX_SPACE_KIT_BYTES = 128 * 1024;
/** The windows a layout in a file may hold: what every hub takes (SavedSpaceLayout in core/onemind_core/spaces.py). */
const MAX_WINDOWS = 8;
const FORMAT = 'onemind-space-kit';
const ID = /^[a-z0-9][a-z0-9-]{0,63}(?![\s\S])/;
const WALLPAPER = /^[a-z][a-z0-9-]{0,63}(?![\s\S])/;

function record(value: unknown, what: string): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error(`${what} must be an object.`);
  return value as Record<string, unknown>;
}

function bounded(value: unknown, low: number, high: number): value is number {
  return typeof value === 'number' && Number.isFinite(value) && value >= low && value <= high;
}

function slotOf(value: unknown): SpaceSlot {
  const { tabs, active_tab } = record(value, 'A panel in the kit');
  if (!Array.isArray(tabs) || !tabs.length || tabs.length > MAX_TABS
    || !tabs.every(tab => typeof tab === 'string' && ID.test(tab))
    || !bounded(active_tab, 0, tabs.length - 1) || !Number.isInteger(active_tab)) {
    throw new Error('A kit panel needs valid tabs and a selected tab.');
  }
  return { tabs, active_tab };
}

function layoutOf(value: unknown) {
  const { id, name, kind, layout, split, wallpaper, slots } = record(value, 'A layout in the kit');
  if (typeof id !== 'string' || !ID.test(id)) throw new Error('A kit layout has an invalid ID.');
  // eslint-disable-next-line no-control-regex
  if (typeof name !== 'string' || !name.trim() || [...name].length > 80 || /[\x00-\x1f\x7f]/.test(name)) {
    throw new Error('A kit layout needs a one-line name of at most 80 characters.');
  }
  if ((kind !== 'panels' && kind !== 'desktop') || typeof layout !== 'string' || !Object.hasOwn(LAYOUTS, layout)
    || !bounded(split, SPLIT_MIN, SPLIT_MAX) || typeof wallpaper !== 'string' || !WALLPAPER.test(wallpaper)) {
    throw new Error('A kit layout has an invalid kind, split, layout or wallpaper.');
  }
  const selected = layout as Layout;
  if (!Array.isArray(slots) || slots.length > LAYOUTS[selected].size) throw new Error('The kit has too many panels for its layout.');
  return { id, name: name.trim(), kind, layout: selected, split, wallpaper, slots: slots.map(slotOf) } satisfies Omit<Space, 'place_id'>;
}

function basePath(path: string): string | undefined {
  if (!isSpaceWindowPath(path)) return undefined;
  const base = routeFor(path)?.screen.path;
  return base && isSpaceWindowPath(base) ? base : undefined;
}

function windowOf(value: unknown): SpaceWindow {
  const { path, rect, minimised, maximised } = record(value, 'A saved window');
  if (typeof path !== 'string' || basePath(path) !== path) throw new Error('A saved window needs a portable dashboard screen path.');
  const { x, y, width, height } = record(rect, 'A saved window rectangle');
  if (!bounded(x, 0, 100) || !bounded(y, 0, 100) || !bounded(width, 25, 100) || !bounded(height, 20, 100)
    || x + width > 100.000001 || y + height > 100.000001 || typeof minimised !== 'boolean' || typeof maximised !== 'boolean') {
    throw new Error('A saved window has an invalid position, size or state.');
  }
  return { path, rect: { x, y, width, height }, minimised, maximised };
}

function portableWindows(windows: SpaceWindow[]): SpaceWindow[] {
  const unique = new Map<string, SpaceWindow>();
  for (const window of windows) {
    const path = basePath(window.path.split(/[?#]/, 1)[0]!);
    if (path) {
      unique.delete(path); // Keep the frontmost window when two details share one base screen.
      unique.set(path, windowOf({ ...window, path }));
    }
  }
  return [...unique.values()];
}

function withinSize(raw: string) {
  if (raw.length > MAX_SPACE_KIT_BYTES || new TextEncoder().encode(raw).length > MAX_SPACE_KIT_BYTES) {
    throw new Error('The Space kit is larger than 128 KiB.');
  }
}

export function encodeSpaceKit(space: Space): string {
  const portable: Space = {
    ...layoutOf(space),
    place_id: null,
    display_id: null,
    active_layout_id: space.active_layout_id ?? null,
    saved_layouts: (space.saved_layouts ?? []).map(layout => ({
      ...layoutOf(layout), display_id: null, windows: portableWindows(layout.windows ?? []),
    })),
  };
  const raw = JSON.stringify({ format: FORMAT, version: 1, space: portable }, null, 2) + '\n';
  withinSize(raw);
  return raw;
}

export function decodeSpaceKit(raw: string): Space {
  withinSize(raw);
  let parsed: unknown;
  try { parsed = JSON.parse(raw.trim()); }
  catch { throw new Error('The Space kit is not valid JSON.'); }
  const envelope = record(parsed, 'The Space kit');
  if (envelope.format !== FORMAT || envelope.version !== 1) throw new Error('This is not a supported OneMind Space kit.');
  const source = record(envelope.space, 'The Space in the kit');
  const layouts = source.saved_layouts === undefined ? [] : source.saved_layouts;
  if (!Array.isArray(layouts) || layouts.length > MAX_SAVED_LAYOUTS) throw new Error('A Space kit can hold up to nine saved layouts.');
  const ids = new Map<string, string>();
  const saved_layouts: SavedSpaceLayout[] = layouts.map(value => {
    const layout = layoutOf(value);
    if (ids.has(layout.id)) throw new Error('The Space kit repeats a saved layout ID.');
    const id = uuid4();
    ids.set(layout.id, id);
    const saved = record(value, 'A saved layout');
    const rawWindows = saved.windows === undefined ? [] : saved.windows;
    if (!Array.isArray(rawWindows) || rawWindows.length > MAX_WINDOWS) throw new Error('A saved layout can hold up to eight windows.');
    const windows = rawWindows.map(windowOf);
    if (new Set(windows.map(window => window.path)).size !== windows.length) throw new Error('A saved layout repeats a window.');
    return { ...layout, id, display_id: null, windows };
  });
  const active = source.active_layout_id ?? null;
  const active_layout_id = typeof active === 'string' ? ids.get(active) : null;
  if (active !== null && !active_layout_id) throw new Error('The Space kit selects a missing saved layout.');
  return { ...layoutOf(source), id: uuid4(), place_id: null, display_id: null, active_layout_id: active_layout_id ?? null, saved_layouts };
}
