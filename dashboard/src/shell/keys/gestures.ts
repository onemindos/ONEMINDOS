// SPDX-License-Identifier: Apache-2.0
// The one table of touch gestures, the twin of keymap.ts. An edge swipe on the box's touchscreen is a
// command id here, and nowhere else. The dashboard reads it with Pointer Events (EdgeSwipes), and `lisgd`
// reads the same three rows for swipes outside the browser (os/.../onemind-lisgd); test/unit/test_touch_gestures.py
// fails when the two drift. gestures.test.ts fails on two gestures that share an edge and direction, and on a
// command nobody handles. A gesture only opens a screen: it never approves anything.
export type Edge = 'left' | 'right' | 'bottom';
/** The direction the finger moves, away from the edge it started on. */
export type Swipe = 'right' | 'left' | 'up';
export type GestureCommand = 'launchpad' | 'approvals' | 'spaces';
export interface GestureEntry { id: string; edge: Edge; swipe: Swipe; command: GestureCommand; description: string }

export const GESTURES: readonly GestureEntry[] = [
  { id: 'edge-bottom-up', edge: 'bottom', swipe: 'up', command: 'launchpad', description: 'Swipe up from the bottom edge: Launchpad' },
  { id: 'edge-right-in', edge: 'right', swipe: 'left', command: 'approvals', description: 'Swipe in from the right edge: Approvals' },
  { id: 'edge-left-in', edge: 'left', swipe: 'right', command: 'spaces', description: 'Swipe in from the left edge: Spaces' },
];

/** Where each command goes. `launchpad` toggles the launcher; the others open a screen. */
export const GESTURE_TARGETS: Record<GestureCommand, { path?: string; description: string }> = {
  launchpad: { description: 'Open or close the Launchpad' },
  approvals: { path: '/approvals', description: 'Open Approvals' },
  spaces: { path: '/spaces', description: 'Open Spaces' },
};

/** A swipe counts when it starts within EDGE_PX of the edge, moves MIN_PX the right way, and stays mostly straight. */
export const EDGE_PX = 24;
export const MIN_PX = 80;
export const MAX_MS = 900;
const STRAIGHT = 0.6;

export interface Point { x: number; y: number }
export interface Size { width: number; height: number }

export function edgeAt(p: Point, size: Size): Edge | undefined {
  if (p.x <= EDGE_PX) return 'left';
  if (p.x >= size.width - EDGE_PX) return 'right';
  if (p.y >= size.height - EDGE_PX) return 'bottom';
  return undefined;
}

/** The gesture a finished touch makes, or undefined (a tap, a slow drag, a diagonal, the wrong way). */
export function classify(start: Point, end: Point, ms: number, size: Size): GestureEntry | undefined {
  const edge = edgeAt(start, size);
  if (!edge || ms > MAX_MS) return undefined;
  const dx = end.x - start.x;
  const dy = end.y - start.y;
  const swipe: Swipe | undefined = edge === 'left' ? (dx >= MIN_PX && Math.abs(dy) <= dx * STRAIGHT ? 'right' : undefined)
    : edge === 'right' ? (-dx >= MIN_PX && Math.abs(dy) <= -dx * STRAIGHT ? 'left' : undefined)
    : (-dy >= MIN_PX && Math.abs(dx) <= -dy * STRAIGHT ? 'up' : undefined);
  return swipe ? GESTURES.find((g) => g.edge === edge && g.swipe === swipe) : undefined;
}
