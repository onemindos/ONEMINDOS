// SPDX-License-Identifier: Apache-2.0
import { useRef, type PointerEvent } from 'react';
import { GESTURES, classify, type Edge, type GestureCommand } from './gestures';

/**
 * Thin strips along the touch edges that read Pointer Events and call `onCommand` with the gesture's command id.
 * The strips only exist on touch screens (CSS `pointer: coarse`) and set touch-action: none, so the browser does
 * not take the swipe for a scroll. A tap on a strip does nothing; a gesture never approves.
 */
export function EdgeSwipes({ onCommand }: { onCommand: (command: GestureCommand) => void }) {
  const start = useRef<{ id: number; x: number; y: number; at: number } | undefined>(undefined);
  const edges = [...new Set(GESTURES.map((g) => g.edge))] as Edge[];
  const down = (e: PointerEvent<HTMLElement>) => {
    if (e.pointerType === 'mouse' || start.current) return;
    start.current = { id: e.pointerId, x: e.clientX, y: e.clientY, at: e.timeStamp };
    e.currentTarget.setPointerCapture?.(e.pointerId);
  };
  const up = (e: PointerEvent<HTMLElement>) => {
    const s = start.current;
    if (!s || s.id !== e.pointerId) return;
    start.current = undefined;
    const size = { width: window.innerWidth, height: window.innerHeight };
    const hit = classify({ x: s.x, y: s.y }, { x: e.clientX, y: e.clientY }, e.timeStamp - s.at, size);
    if (hit) onCommand(hit.command);
  };
  const cancel = () => { start.current = undefined; };
  return (
    <>
      {edges.map((edge) => (
        <div key={edge} className={`dsk-edge dsk-edge-${edge}`} data-edge={edge} aria-hidden="true"
          onPointerDown={down} onPointerUp={up} onPointerCancel={cancel} />
      ))}
    </>
  );
}
