// SPDX-License-Identifier: Apache-2.0
// Back to front is also least to most recently focused; geometry is a percentage of the usable stage.
export interface Rect { x: number; y: number; width: number; height: number }
/** `ws` is the workspace (0 to WORKSPACES - 1) the window lives on. `own` is the size and place it goes back to while it stands on a half or a quarter. */
export interface DesktopWindow { id: string; path: string; rect: Rect; minimised: boolean; maximised: boolean; ws: number; own?: Rect; needsInitialSize?: true }
export type Windows = DesktopWindow[];
/** Windows open at once in one Space. At the limit a new one does not open: opening a window never closes another. */
export const LIMIT = 40;
export const isFull = (windows: Windows, id: string) => windows.length >= LIMIT && !windows.some(w => w.id === id);
/** Share of the stage width Home's tile column keeps free on the left when a window opens. */
export const HOME_COLUMN = 36;
export const WORKSPACES = 4;
export const validWorkspace = (n: unknown): n is number => Number.isInteger(n) && (n as number) >= 0 && (n as number) < WORKSPACES;

const clamp = (n: number, min: number, max: number) => Math.max(min, Math.min(max, n));
/** The smallest size kept, in percent. What an app needs is counted in pixels (geometry.ts), so this only stops a window from vanishing. */
export const FLOOR = 5;
export function fit(rect: Rect, minWidth = FLOOR, minHeight = FLOOR): Rect {
  const width = clamp(rect.width, Math.min(100, minWidth), 100), height = clamp(rect.height, Math.min(100, minHeight), 100);
  return { width, height, x: clamp(rect.x, 0, 100 - width), y: clamp(rect.y, 0, 100 - height) };
}

export const close = (windows: Windows, id: string) => windows.filter(w => w.id !== id);
export const minimise = (windows: Windows, id: string) => windows.map(w => w.id === id ? { ...w, minimised: true } : w);
export const toggleMax = (windows: Windows, id: string) => windows.map(w => w.id === id ? { ...w, maximised: !w.maximised } : w);
/** Placing a window (drag, keys, a snap layout) gives it that rectangle; a maximised window comes back down into it. */
export const position = (windows: Windows, id: string, rect: Rect) => windows.map(w => w.id === id ? { ...w, rect: fit(rect), maximised: false, own: undefined, needsInitialSize: undefined } : w);
/** Onto a ready-made place: a half, a quarter, or the whole stage, which is full size. It goes back to `from` (where a drag began) or to where it stands. */
export const snap = (windows: Windows, id: string, rect: Rect, from?: Rect) => windows.map(w => {
  if (w.id !== id) return w;
  if (rect.width === 100 && rect.height === 100) return { ...w, rect: from ?? w.rect, maximised: true, needsInitialSize: undefined };
  return { ...w, own: from ?? w.own ?? w.rect, rect: fit(rect), maximised: false, needsInitialSize: undefined };
});
/** The most recently focused open window, on one workspace when `ws` is given. */
export const top = (windows: Windows, ws?: number) => windows.filter(w => !w.minimised && (ws === undefined || w.ws === ws)).at(-1);
export const onWorkspace = (windows: Windows, ws: number) => windows.filter(w => w.ws === ws);
/** The windows nobody can see now: put away, on another workspace, or wholly behind one other window. `placed` is where each one is drawn. */
export function unseen(windows: Windows, ws: number, placed: (w: DesktopWindow) => Rect): ReadonlySet<string> {
  const shown = windows.filter(w => !w.minimised && w.ws === ws);
  const behind = (a: Rect, b: Rect) => a.x >= b.x && a.y >= b.y && a.x + a.width <= b.x + b.width && a.y + a.height <= b.y + b.height;
  return new Set(windows.filter(w => {
    const at = shown.indexOf(w);
    return at < 0 || shown.slice(at + 1).some(front => behind(placed(w), placed(front)));
  }).map(w => w.id));
}
/** Send a window to another workspace; it stays minimised or open as it was. */
export const sendTo = (windows: Windows, id: string, ws: number) => validWorkspace(ws) ? windows.map(w => w.id === id ? { ...w, ws } : w) : windows;

/** Opening a screen puts it on `ws` (default: where it already is, else the first workspace). */
export function open(windows: Windows, id: string, path: string, ws?: number): Windows {
  const existing = windows.find(w => w.id === id);
  // New windows open right of Home's tile column (Atlas screen 01), cascading a little each time.
  const step = (windows.length % 5) * 2;
  const rect = { x: HOME_COLUMN + step, y: 2 + step, width: ['storage', 'backups'].includes(id) ? 40 : 100 - HOME_COLUMN - 10, height: 84 };
  return [...close(windows, id), { rect, maximised: false, ws: 0, ...existing, ...(!existing && id === 'files' ? { needsInitialSize: true as const } : {}), id, path, minimised: false, ...(ws === undefined ? {} : { ws }) }];
}
export function focus(windows: Windows, id: string): Windows {
  const existing = windows.find(w => w.id === id);
  return existing ? open(windows, id, existing.path) : windows;
}

export function save(windows: Windows): string {
  return JSON.stringify(windows.map(({ path, rect, minimised, maximised, ws, own }) => ({ path: path.split(/[?#]/)[0], rect, minimised, maximised, ws, ...(own && { own }) })));
}
const isRect = (r?: Partial<Rect> | null): r is Rect => !!r && [r.x, r.y, r.width, r.height].every(Number.isFinite);
export function restore(raw: string | null, screenFor: (path: string) => string | undefined): Windows {
  let windows: Windows = [];
  try {
    const items: unknown = JSON.parse(raw ?? '[]');
    if (!Array.isArray(items)) return [];
    for (const item of items) {
      if (typeof item?.path !== 'string' || !/^\/(?!\/)/.test(item.path) || /[?#\\\s]/.test(item.path)) continue;
      const id = screenFor(item.path);
      const rect = item.rect;
      if (!id || !isRect(rect)) continue;
      windows = [...close(windows, id), { id, path: item.path, rect: fit(rect), minimised: item.minimised === true, maximised: item.maximised === true, ws: validWorkspace(item.ws) ? item.ws : 0, ...(isRect(item.own) && { own: fit(item.own) }) }];
    }
  } catch { /* Invalid or unavailable preferences start a fresh desktop. */ }
  return windows;
}
