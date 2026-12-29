// SPDX-License-Identifier: Apache-2.0
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { geometryKey, placeCard, positionCard, readGeometry, reconcileLayout, saveGeometry, tidyLayout } from './freeLayout';

const card = (id: string) => ({ id, size: 'regular' as const });
const box = (id: string, x: number, y: number) => ({ id, x, y, width: 4, height: 3 });

describe('free Home layouts', () => {
  beforeEach(() => {
    const values = new Map<string, string>();
    vi.stubGlobal('localStorage', {
      getItem: (key: string) => values.get(key) ?? null,
      setItem: (key: string, value: string) => { values.set(key, value); },
    });
  });
  afterEach(() => vi.unstubAllGlobals());

  it('fits three cards across and fills gaps only for a new card', () => {
    const cards = [card('a'), card('b'), card('c')];
    expect(reconcileLayout(cards)).toEqual([box('a', 0, 0), box('b', 4, 0), box('c', 8, 0)]);
    expect(reconcileLayout(cards, [box('a', 8, 7), box('b', 4, 7)]))
      .toEqual([box('c', 0, 0), box('b', 4, 7), box('a', 8, 7)]);
  });

  it('moves into a corner without closing gaps, then pushes only overlapping cards down', () => {
    const layout = [box('a', 0, 0), box('b', 4, 2), box('c', 4, 5), box('d', 8, 9)];
    expect(placeCard(layout, box('a', 8, 5))).toEqual([layout[1], layout[2], box('a', 8, 5), layout[3]]);
    expect(placeCard(layout, box('a', 4, 2))).toEqual([box('a', 4, 2), box('b', 4, 5), box('c', 4, 8), layout[3]]);
    expect(tidyLayout([box('a', 8, 7), box('b', 8, 12), box('c', 0, 30)]))
      .toEqual([box('a', 0, 0), box('b', 4, 0), box('c', 8, 0)]);
  });

  it('resizes every edge and corner with the opposite sides fixed', () => {
    const start = { ...box('a', 4, 4), height: 4 };
    expect(positionCard(start, 'n', 0, -2)).toMatchObject({ y: 2, height: 6, width: 4 });
    expect(positionCard(start, 's', 0, 2)).toMatchObject({ y: 4, height: 6 });
    expect(positionCard(start, 'w', -2, 0)).toMatchObject({ x: 2, width: 6, height: 4 });
    expect(positionCard(start, 'e', 2, 0)).toMatchObject({ x: 4, width: 6 });
    expect(positionCard(start, 'nw', -2, -2)).toMatchObject({ x: 2, y: 2, width: 6, height: 6 });
    expect(positionCard(start, 'ne', 2, -2)).toMatchObject({ x: 4, y: 2, width: 6, height: 6 });
    expect(positionCard(start, 'se', 2, 2)).toMatchObject({ x: 4, y: 4, width: 6, height: 6 });
    expect(positionCard(start, 'sw', -2, 2)).toMatchObject({ x: 2, y: 4, width: 6, height: 6 });
    expect(positionCard(start, 'move', 20, 20)).toMatchObject({ x: 8, y: 24 });
  });

  it('round trips 24 positions and fills gaps without moving existing cards', () => {
    const existing = Array.from({ length: 12 }, (_, i) => box(`existing-${i}`, 8, 20 + i * 4));
    const widgets = Array.from({ length: 12 }, (_, i) => card(`widget-${i}`));
    const key = geometryKey('box-a:person-a', 'complete');
    const layout = reconcileLayout([...widgets, ...existing.map(rect => card(rect.id))], existing);
    saveGeometry(key, layout);
    expect(readGeometry(key)).toEqual(layout);
    expect(layout).toHaveLength(24);
    expect(layout.slice(0, 12)).toEqual(widgets.map((widget, i) => box(widget.id, i % 3 * 4, Math.floor(i / 3) * 3)));
    expect(layout.slice(12)).toEqual(existing);
  });

  it('keeps exact coordinates scoped to the account, box and page', () => {
    const rect = box('a', 8, 12);
    const key = geometryKey('box-a:person-a', 'home');
    saveGeometry(key, [rect]);
    expect(readGeometry(key)).toEqual([rect]);
    expect(readGeometry(geometryKey('box-b:person-a', 'home'))).toEqual([]);
    expect(readGeometry(geometryKey('box-a:person-b', 'home'))).toEqual([]);
    expect(readGeometry(geometryKey('box-a:person-a', 'family'))).toEqual([]);
    expect(readGeometry(geometryKey(undefined, 'home'))).toEqual([]);
  });
});
