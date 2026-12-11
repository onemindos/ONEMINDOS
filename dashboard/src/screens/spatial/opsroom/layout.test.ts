// SPDX-License-Identifier: Apache-2.0
import { afterEach, expect, it } from 'vitest';
import { DEFAULT_LAYOUT, LIMITS, STORAGE_KEY, WINDOWS, loadLayout, moveBy, parseLayout, resizeBy, saveLayout } from './layout';

afterEach(() => window.localStorage.clear());

it('places the three windows on an arc: left, ahead and right', () => {
  expect(WINDOWS).toEqual(['status', 'assets', 'events']);
  const angles = WINDOWS.map(id => DEFAULT_LAYOUT[id].angle);
  expect(angles[0]).toBeLessThan(0);
  expect(angles[1]).toBe(0);
  expect(angles[2]).toBeGreaterThan(0);
});

it('moves and resizes one window within its limits and leaves the others alone', () => {
  const moved = moveBy(DEFAULT_LAYOUT, 'events', 10, -20);
  expect(moved.events).toMatchObject({ angle: 45, lift: -20 });
  expect(moved.status).toEqual(DEFAULT_LAYOUT.status);
  expect(moveBy(DEFAULT_LAYOUT, 'events', 500, 0).events.angle).toBe(LIMITS.angle[1]);
  expect(resizeBy(DEFAULT_LAYOUT, 'assets', -10_000, 40).assets).toMatchObject({ width: LIMITS.width[0], height: 360 });
  expect(DEFAULT_LAYOUT.events.angle).toBe(35); // never mutated
});

it('saves on this device and restores the same layout', () => {
  const layout = resizeBy(moveBy(DEFAULT_LAYOUT, 'status', -15, 40), 'status', 80, 0);
  expect(loadLayout()).toBeNull();
  expect(saveLayout(layout)).toBe(true);
  expect(JSON.parse(window.localStorage.getItem(STORAGE_KEY)!)).toEqual(layout);
  expect(loadLayout()).toEqual(layout);
});

it('ignores a damaged or foreign saved layout and clamps out-of-range numbers', () => {
  window.localStorage.setItem(STORAGE_KEY, '{not json');
  expect(loadLayout()).toBeNull();
  expect(parseLayout({ status: DEFAULT_LAYOUT.status })).toBeNull();
  expect(parseLayout({ ...DEFAULT_LAYOUT, assets: { ...DEFAULT_LAYOUT.assets, width: 'wide' } })).toBeNull();
  expect(parseLayout({ ...DEFAULT_LAYOUT, assets: { ...DEFAULT_LAYOUT.assets, width: Number.NaN } })).toBeNull();
  expect(parseLayout({ ...DEFAULT_LAYOUT, events: { angle: 900, lift: -900, width: 1, height: 1e6 } })?.events)
    .toEqual({ angle: LIMITS.angle[1], lift: LIMITS.lift[0], width: LIMITS.width[0], height: LIMITS.height[1] });
});

it('works without browser storage', () => {
  expect(saveLayout(DEFAULT_LAYOUT, null)).toBe(false);
  expect(loadLayout(null)).toBeNull();
  const throwing = { getItem: () => { throw new Error('blocked'); }, setItem: () => { throw new Error('blocked'); } } as unknown as Storage;
  expect(saveLayout(DEFAULT_LAYOUT, throwing)).toBe(false);
  expect(loadLayout(throwing)).toBeNull();
});
