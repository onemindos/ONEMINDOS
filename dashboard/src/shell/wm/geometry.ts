// SPDX-License-Identifier: Apache-2.0
// Moving and resizing as pure functions. A window is kept in percent of the stage, so it follows the screen; the smallest
// size is what an app needs in pixels, so a large screen can hold many small windows and a small one never a useless one.
import { fit, type Rect } from './store';

export interface Size { width: number; height: number }

/** Every page fits a phone, so a window can become about that narrow. Apps that need more say so here. */
const SMALLEST: Size = { width: 360, height: 260 };
const NEEDS: Record<string, Size> = {
  map: { width: 420, height: 340 },
  world: { width: 420, height: 340 },
  files: { width: 420, height: 320 },
  approvals: { width: 430, height: 320 },
  ask: { width: 360, height: 340 },
};
export const smallest = (id: string): Size => NEEDS[id] ?? SMALLEST;

/** The same in percent of a stage of this size; nothing when the stage has not been laid out. */
export const smallestPercent = (id: string, stage: Size): Size => {
  const { width, height } = smallest(id);
  return { width: stage.width ? Math.min(100, width * 100 / stage.width) : 5, height: stage.height ? Math.min(100, height * 100 / stage.height) : 5 };
};

export const EDGES = ['n', 'ne', 'e', 'se', 's', 'sw', 'w', 'nw'] as const;
export type Handle = 'move' | typeof EDGES[number];

/** The rectangle after a handle moved by `dx`, `dy` (percent). The opposite side never moves. */
export function adjust(rect: Rect, handle: Handle, dx: number, dy: number, min: Size): Rect {
  if (handle === 'move') return fit({ ...rect, x: rect.x + dx, y: rect.y + dy }, min.width, min.height);
  let { x, y, width, height } = fit(rect, min.width, min.height);
  const right = x + width, bottom = y + height;
  const between = (n: number, low: number, high: number) => Math.max(low, Math.min(high, n));
  if (handle.includes('w')) { x = between(x + dx, 0, right - min.width); width = right - x; }
  if (handle.includes('e')) width = between(width + dx, min.width, 100 - x);
  if (handle.includes('n')) { y = between(y + dy, 0, bottom - min.height); height = bottom - y; }
  if (/^s/.test(handle)) height = between(height + dy, min.height, 100 - y);
  return { x, y, width, height };
}

/** A drag begins: nothing on the page can be selected, and the pointer keeps its shape, until the returned function is called. */
export function beginDrag(cursor: string): () => void {
  const root = document.documentElement;
  root.dataset.wmDrag = '';
  root.style.setProperty('--wm-cursor', cursor);
  document.getSelection()?.removeAllRanges();
  return () => {
    delete root.dataset.wmDrag;
    root.style.removeProperty('--wm-cursor');
  };
}
