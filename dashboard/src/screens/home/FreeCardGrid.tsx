// SPDX-License-Identifier: Apache-2.0
import { useEffect, useRef, useState, type CSSProperties, type KeyboardEvent, type PointerEvent, type ReactNode } from 'react';
import { Button, Icon } from '@onemind/ui';
import { beginDrag, EDGES, type Handle } from '../../shell/wm/geometry';
import { COLUMNS, positionCard, type CardRect } from './freeLayout';

interface CardTile { id: string; name: string; body: ReactNode; edit?: () => void }
interface Drag {
  rect: CardRect;
  handle: Handle;
  pointer: number;
  startX: number;
  startY: number;
  startTop: number;
  col: number;
  row: number;
  holdUntil: number;
  x: number;
  y: number;
  scroller: HTMLElement | null;
  end?: () => void;
  target?: CardRect;
}

const ROW_HEIGHT = 44;
const SCROLL_EDGE = 40;
const SCROLL_STEP = 12;
const ARROWS: Record<string, readonly [number, number]> = {
  ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1],
};
const edges: Record<(typeof EDGES)[number], string> = {
  n: 'top', ne: 'top right', e: 'right', se: 'bottom right', s: 'bottom', sw: 'bottom left', w: 'left', nw: 'top left',
};
const boxStyle = (rect: CardRect): CSSProperties => ({
  gridColumn: `${rect.x + 1} / span ${rect.width}`, gridRow: `${rect.y + 1} / span ${rect.height}`,
});

export function FreeCardGrid({ cards, layout, editing, place, remove }: {
  cards: CardTile[]; layout: CardRect[]; editing: boolean; place(rect: CardRect): void; remove(id: string): void;
}) {
  const grid = useRef<HTMLUListElement>(null);
  const drag = useRef<Drag | undefined>(undefined);
  const [landing, setLanding] = useState<CardRect>();
  const scrollFrame = useRef<number | undefined>(undefined);
  useEffect(() => () => {
    drag.current?.end?.();
    drag.current = undefined;
    if (scrollFrame.current !== undefined) cancelAnimationFrame(scrollFrame.current);
    scrollFrame.current = undefined;
  }, [editing]);

  function finish() {
    drag.current?.end?.();
    drag.current = undefined;
    if (scrollFrame.current !== undefined) cancelAnimationFrame(scrollFrame.current);
    scrollFrame.current = undefined;
    setLanding(undefined);
  }

  function pointerDown(event: PointerEvent<HTMLElement>, rect: CardRect, handle: Handle) {
    if (event.button !== 0 || !grid.current || drag.current) return;
    const bounds = grid.current.getBoundingClientRect();
    if (!bounds.width || getComputedStyle(grid.current).display !== 'grid') return;
    const gap = Number.parseFloat(getComputedStyle(grid.current).columnGap) || 0;
    const grip = event.currentTarget.closest('.home-free-cell')?.querySelector<HTMLButtonElement>('.home-free-move');
    (event.currentTarget instanceof HTMLButtonElement ? event.currentTarget : grip)?.focus({ preventScroll: true });
    event.currentTarget.setPointerCapture(event.pointerId);
    drag.current = { rect, handle, pointer: event.pointerId, startX: event.clientX, startY: event.clientY,
      startTop: bounds.top, col: (bounds.width + gap) / COLUMNS, row: ROW_HEIGHT + gap,
      holdUntil: event.pointerType === 'touch' ? performance.now() + 350 : 0,
      x: event.clientX, y: event.clientY, scroller: grid.current.closest<HTMLElement>('.dsk-window-body') };
  }

  function preview(held: Drag) {
    if (!grid.current) return;
    const dx = held.x - held.startX;
    const dy = held.y - held.startY + held.startTop - grid.current.getBoundingClientRect().top;
    held.target = positionCard(held.rect, held.handle, Math.round(dx / held.col), Math.round(dy / held.row));
    setLanding(held.target);
  }

  function edgeStep(held: Drag) {
    if (!held.scroller || held.handle !== 'move') return 0;
    const { top, bottom, left, right } = held.scroller.getBoundingClientRect();
    if (held.x < left || held.x > right || held.y < top || held.y > bottom) return 0;
    if (held.y - top < SCROLL_EDGE) return -SCROLL_STEP;
    return bottom - held.y < SCROLL_EDGE ? SCROLL_STEP : 0;
  }

  function scroll() {
    scrollFrame.current = undefined;
    const held = drag.current;
    if (!held?.end || !held.scroller) return;
    const step = edgeStep(held);
    if (!step) return;
    const previous = held.scroller.scrollTop;
    held.scroller.scrollTop += step;
    if (held.scroller.scrollTop === previous) return;
    preview(held);
    scrollFrame.current = requestAnimationFrame(scroll);
  }

  function pointerMove(event: PointerEvent<HTMLElement>) {
    const held = drag.current;
    if (!held || held.pointer !== event.pointerId) return;
    held.x = event.clientX;
    held.y = event.clientY;
    const distance = Math.hypot(held.x - held.startX, held.y - held.startY);
    if (!held.end) {
      if (performance.now() < held.holdUntil) {
        if (distance > 8) finish();
        return;
      }
      if (distance < 4) return;
      held.end = beginDrag(held.handle === 'move' ? 'grabbing' : getComputedStyle(event.currentTarget).cursor);
    }
    preview(held);
    if (scrollFrame.current === undefined && edgeStep(held)) {
      scrollFrame.current = requestAnimationFrame(scroll);
    }
  }

  function pointerUp(event: PointerEvent<HTMLElement>) {
    if (drag.current?.pointer !== event.pointerId) return;
    if (drag.current.target) place(drag.current.target);
    finish();
  }

  function key(event: KeyboardEvent<HTMLElement>, rect: CardRect, handle: Handle) {
    if (event.key === 'Escape' && drag.current) {
      event.preventDefault();
      event.stopPropagation();
      finish();
      return;
    }
    const delta = ARROWS[event.key];
    if (!delta || event.altKey || event.ctrlKey || event.metaKey) return;
    event.preventDefault();
    place(positionCard(rect, event.shiftKey && handle === 'move' ? 'se' : handle, ...delta));
  }

  function controls(rect: CardRect, handle: Handle) {
    return {
      onPointerDown: (event: PointerEvent<HTMLElement>) => pointerDown(event, rect, handle),
      onPointerMove: pointerMove, onPointerUp: pointerUp, onPointerCancel: finish,
      onLostPointerCapture: finish,
      onKeyDown: (event: KeyboardEvent<HTMLElement>) => key(event, rect, handle),
    };
  }

  const endRow = Math.max(0, ...layout.map(rect => rect.y + rect.height));
  return <ul ref={grid} className="home-free-grid" aria-label="Widgets" data-editing={editing || undefined}
    style={{ '--home-grid-rooms': endRow + 6, '--home-grid-row': `${ROW_HEIGHT}px` } as CSSProperties}>
    {layout.map(rect => {
      const card = cards.find(item => item.id === rect.id);
      if (!card) return null;
      return <li className="home-free-cell" key={rect.id} data-card={rect.id}
        data-compact={rect.height <= 3 || undefined} style={boxStyle(rect)}>
        {editing && <div className="home-free-tools">
          <Button size="sm" variant="ghost" className="home-free-move" aria-label={`Move ${card.name}`}
            title="Drag or use arrows to move. Shift+arrows resize." {...controls(rect, 'move')}><Icon name="menu" size={16} /></Button>
          {card.edit && <Button size="sm" variant="ghost" icon="settings" aria-label={`Edit ${card.name} details`} onClick={card.edit} />}
          <Button size="sm" variant="ghost" aria-label={`Remove ${card.name} from Home`} onClick={() => remove(card.id)}><Icon name="x" size={16} /></Button>
        </div>}
        <div className="home-free-body" {...(editing ? controls(rect, 'move') : {})}>
          <div className="home-free-content" inert={editing}>{card.body}</div>
        </div>
        {editing && EDGES.map(edge => <button type="button" tabIndex={-1} key={edge} className="home-free-resize"
          data-edge={edge} aria-label={`Resize ${card.name}, ${edges[edge]}`} {...controls(rect, edge)} />)}
      </li>;
    })}
    {editing && <li aria-hidden="true" className="home-free-end" style={{ gridRow: 'var(--home-grid-rooms)' }} />}
    {landing && editing && drag.current?.target === landing && <li aria-hidden="true" className="home-free-landing" style={boxStyle(landing)} />}
  </ul>;
}
