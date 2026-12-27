// SPDX-License-Identifier: Apache-2.0
import { afterEach, expect, it } from 'vitest';
import { adjust, beginDrag, EDGES, smallest, smallestPercent } from './geometry';
import { open, position, restore, save, snap, toggleMax } from './store';
import { snapRect, step } from './tiling';

const rect = { x: 20, y: 20, width: 50, height: 50 };
const min = { width: 20, height: 30 };

it.each([
  ['n', { x: 20, y: 25, width: 50, height: 45 }], ['ne', { x: 20, y: 25, width: 55, height: 45 }],
  ['e', { x: 20, y: 20, width: 55, height: 50 }], ['se', { x: 20, y: 20, width: 55, height: 55 }],
  ['s', { x: 20, y: 20, width: 50, height: 55 }], ['sw', { x: 25, y: 20, width: 45, height: 55 }],
  ['w', { x: 25, y: 20, width: 45, height: 50 }], ['nw', { x: 25, y: 25, width: 45, height: 45 }],
] as const)('%s changes only its own sides', (edge, want) => expect(adjust(rect, edge, 5, 5, min)).toEqual(want));

it.each(EDGES)('%s stops at the smallest size and at the stage, and the other side never moves', edge => {
  const towards = (sign: 1 | -1) => adjust(rect, edge, 200 * sign * (edge.includes('w') ? 1 : -1), 200 * sign * (edge.includes('n') ? 1 : -1), min);
  for (const [result, small] of [[towards(1), true], [towards(-1), false]] as const) {
    expect(result.x).toBeGreaterThanOrEqual(0);
    expect(result.y).toBeGreaterThanOrEqual(0);
    expect(result.x + result.width).toBeLessThanOrEqual(100);
    expect(result.y + result.height).toBeLessThanOrEqual(100);
    if (/[ew]/.test(edge)) {
      expect(result.width).toBe(small ? min.width : edge.includes('w') ? 70 : 80);
      if (edge.includes('w')) expect(result.x + result.width).toBe(70); else expect(result.x).toBe(20);
    }
    if (/[ns]/.test(edge)) {
      expect(result.height).toBe(small ? min.height : edge.includes('n') ? 70 : 80);
      if (edge.includes('n')) expect(result.y + result.height).toBe(70); else expect(result.y).toBe(20);
    }
  }
});

it('counts the smallest size in pixels: a smaller share of a larger screen, never more than all of it', () => {
  const { width, height } = smallest('market');
  expect(smallestPercent('market', { width: width * 2, height: height * 4 })).toEqual({ width: 50, height: 25 });
  expect(smallestPercent('market', { width: width * 5, height: height * 5 }).width).toBe(20);
  expect(smallestPercent('market', { width: 100, height: 100 })).toEqual({ width: 100, height: 100 });
});

afterEach(() => { delete document.documentElement.dataset.wmDrag; });
it('nothing can be selected while something is dragged, and everything again after it', () => {
  const end = beginDrag('nwse-resize');
  expect(document.documentElement).toHaveAttribute('data-wm-drag');
  end();
  expect(document.documentElement).not.toHaveAttribute('data-wm-drag');
});

it('the edges give halves, the corners quarters, above full size, below the lower half', () => {
  expect(snapRect(0, 50)).toEqual({ x: 0, y: 0, width: 50, height: 100 });
  expect(snapRect(100, 3)).toEqual({ x: 50, y: 0, width: 50, height: 50 });
  expect(snapRect(5, 0)).toEqual({ x: 0, y: 0, width: 50, height: 50 });
  expect(snapRect(0, 95)).toEqual({ x: 0, y: 50, width: 50, height: 50 });
  expect(snapRect(50, 0)).toEqual({ x: 0, y: 0, width: 100, height: 100 });
  expect(snapRect(50, 100)).toEqual({ x: 0, y: 50, width: 100, height: 50 });
  // Near the upper or lower edge a window is still placed freely.
  expect(snapRect(50, 2)).toBeNull();
  expect(snapRect(50, 98)).toBeNull();
});

it('a window on a half goes back to its own size and place, also after a reload and out of full size', () => {
  const free = position(open([], 'market', '/market'), 'market', rect);
  let windows = snap(free, 'market', snapRect(0)!);
  windows = snap(windows, 'market', snapRect(100)!);
  expect(windows[0]).toMatchObject({ rect: { x: 50, width: 50 }, own: rect });
  expect(restore(save(windows), () => 'market')[0]).toMatchObject({ rect: { x: 50, width: 50 }, own: rect });
  expect(step(windows[0]!, 'up')).toEqual({ x: 50, y: 0, width: 50, height: 50 });
  expect(step(windows[0]!, 'down')).toEqual({ x: 50, y: 50, width: 50, height: 50 });
  windows = snap(windows, 'market', { x: 50, y: 50, width: 50, height: 50 });
  expect(step(windows[0]!, 'down')).toEqual(rect);
  expect(step(windows[0]!, 'up')).toBe('full');
  windows = toggleMax(windows, 'market');
  expect(step(windows[0]!, 'down')).toBe('back');
  expect(step(free[0]!, 'down')).toBe('away');
  // Dragged up to full size it comes back to where the drag began, not to the upper edge.
  const full = snap(position(free, 'market', { ...rect, y: 0 }), 'market', snapRect(50, 0)!, rect);
  expect(full[0]).toMatchObject({ maximised: true, rect });
});
