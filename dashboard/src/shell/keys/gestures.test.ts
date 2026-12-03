// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it } from 'vitest';
import { EDGE_PX, GESTURES, GESTURE_TARGETS, MAX_MS, MIN_PX, classify, edgeAt } from './gestures';
import { BROWSER_RESERVED, KEYMAP } from './keymap';

const SIZE = { width: 1366, height: 768 };

describe('the gesture table', () => {
  it('lists each gesture once: no two share an id, or an edge and direction', () => {
    expect(new Set(GESTURES.map((g) => g.id)).size).toBe(GESTURES.length);
    const bound = GESTURES.map((g) => `${g.edge}:${g.swipe}`);
    expect(bound.filter((b, i) => bound.indexOf(b) !== i)).toEqual([]);
  });

  it('only maps to commands that have a target, and every target is reachable by a gesture', () => {
    expect(GESTURES.map((g) => g.command).filter((c) => !(c in GESTURE_TARGETS))).toEqual([]);
    expect(new Set(GESTURES.map((g) => g.command))).toEqual(new Set(Object.keys(GESTURE_TARGETS)));
  });

  it('every gesture swipes away from the edge it starts on', () => {
    const away = { left: 'right', right: 'left', bottom: 'up' } as const;
    expect(GESTURES.filter((g) => away[g.edge] !== g.swipe)).toEqual([]);
  });

  it('opens screens and the launcher, never an approval', () => {
    expect(Object.entries(GESTURE_TARGETS).filter(([, t]) => /approve|deny/i.test(`${t.path ?? ''}${t.description}`))).toEqual([]);
    expect(GESTURE_TARGETS.approvals.path).toBe('/approvals');
  });

  it('uses no keyboard binding, so keymap.ts and gestures.ts never collide', () => {
    expect(KEYMAP.filter((e) => GESTURES.some((g) => g.id === e.id))).toEqual([]);
    expect(BROWSER_RESERVED.length).toBeGreaterThan(0);
  });
});

describe('classifying a touch', () => {
  it('finds the edge a touch started on', () => {
    expect(edgeAt({ x: 3, y: 300 }, SIZE)).toBe('left');
    expect(edgeAt({ x: SIZE.width - 3, y: 300 }, SIZE)).toBe('right');
    expect(edgeAt({ x: 600, y: SIZE.height - 3 }, SIZE)).toBe('bottom');
    expect(edgeAt({ x: EDGE_PX + 1, y: 300 }, SIZE)).toBeUndefined();
  });

  it('opens Launchpad, Approvals and Spaces from the three edges', () => {
    expect(classify({ x: 600, y: 760 }, { x: 610, y: 600 }, 200, SIZE)?.command).toBe('launchpad');
    expect(classify({ x: 1360, y: 300 }, { x: 1200, y: 310 }, 200, SIZE)?.command).toBe('approvals');
    expect(classify({ x: 4, y: 300 }, { x: 160, y: 290 }, 200, SIZE)?.command).toBe('spaces');
  });

  it('ignores a tap, a short or slow drag, a diagonal, the wrong way and a start away from the edge', () => {
    expect(classify({ x: 4, y: 300 }, { x: 4, y: 300 }, 50, SIZE)).toBeUndefined();
    expect(classify({ x: 4, y: 300 }, { x: 4 + MIN_PX - 1, y: 300 }, 100, SIZE)).toBeUndefined();
    expect(classify({ x: 4, y: 300 }, { x: 300, y: 300 }, MAX_MS + 1, SIZE)).toBeUndefined();
    expect(classify({ x: 4, y: 300 }, { x: 200, y: 500 }, 200, SIZE)).toBeUndefined();
    expect(classify({ x: 4, y: 300 }, { x: -50, y: 300 }, 200, SIZE)).toBeUndefined();
    expect(classify({ x: 600, y: 760 }, { x: 600, y: 900 }, 200, SIZE)).toBeUndefined();
    expect(classify({ x: 200, y: 300 }, { x: 400, y: 300 }, 200, SIZE)).toBeUndefined();
  });
});
