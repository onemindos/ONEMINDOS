// SPDX-License-Identifier: Apache-2.0
// The widget grid. In edit mode each widget can be dragged, moved with buttons or arrow
// keys, resized (S/M/L) and removed. Every change goes through layout.ts and is announced
// in a polite live region, so it works without a mouse and with a screen reader.
import { useId, useState, type DragEvent, type KeyboardEvent, type ReactNode } from 'react';
import { Icon } from '../components/Icon';
import { cx } from '../lib/cx';
import { SIZE_LABEL, WIDGET_SIZES, isLocked, moveWidget, removeWidget, resizeWidget, type HomeLayout, type WidgetSize } from './layout';
import { renderWidget, widgetName, type WidgetContext } from './widgets';

export interface WidgetGridProps {
  layout: HomeLayout;
  onChange: (next: HomeLayout, announce: string) => void;
  editing: boolean;
  ctx: WidgetContext;
}

export interface WidgetGridItem {
  id: string;
  name: string;
  size: WidgetSize;
  locked?: boolean;
  body: ReactNode;
}

interface GridItemsProps {
  items: readonly WidgetGridItem[];
  editing: boolean;
  sizes?: readonly WidgetSize[];
  onMove: (id: string, to: number) => void;
  onResize: (id: string, size: WidgetSize) => void;
  onRemove: (id: string) => void;
}

function EditBar({ item, index, count, firstMovable, sizes, onMove, onResize, onRemove }: {
  item: WidgetGridItem;
  index: number;
  count: number;
  firstMovable: number;
  sizes: readonly WidgetSize[];
} & Pick<GridItemsProps, 'onMove' | 'onResize' | 'onRemove'>) {
  const { id, locked, name, size } = item;
  const move = (to: number) => onMove(id, Math.max(firstMovable, Math.min(count - 1, to)));
  const onKey = (e: KeyboardEvent<HTMLButtonElement>) => {
    if (locked) return;
    if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') {
      e.preventDefault();
      move(index - 1);
    } else if (e.key === 'ArrowRight' || e.key === 'ArrowDown') {
      e.preventDefault();
      move(index + 1);
    }
  };
  const sizeGroup = useId();
  return (
    <div className="omh-editbar">
      {locked ? (
        <span className="omh-locked">
          <Icon name="lock" size={14} /> Always first
        </span>
      ) : (
        <>
          <button type="button" className="omh-handle" aria-label={`Move ${name}. Use arrow keys, or drag.`} onKeyDown={onKey}>
            <span aria-hidden="true" className="omh-grip" />
          </button>
          <button type="button" className="omh-ibtn" aria-label={`Move ${name} earlier`} disabled={index <= firstMovable} onClick={() => move(index - 1)}>
            <Icon name="chevron" size={16} className="omh-flip" />
          </button>
          <button type="button" className="omh-ibtn" aria-label={`Move ${name} later`} disabled={index >= count - 1} onClick={() => move(index + 1)}>
            <Icon name="chevron" size={16} />
          </button>
        </>
      )}
      <fieldset className="omh-sizes">
        <legend className="om-visually-hidden">Size of {name}</legend>
        {sizes.map((s) => (
          <label key={s} className={cx(size === s && 'omh-size-on')} title={SIZE_LABEL[s]}>
            <input type="radio" name={sizeGroup} value={s} checked={size === s} onChange={() => onResize(id, s)} />
            <span aria-hidden="true">{s}</span>
            <span className="om-visually-hidden">{SIZE_LABEL[s]}</span>
          </label>
        ))}
      </fieldset>
      {!locked && (
        <button type="button" className="omh-ibtn omh-remove" aria-label={`Remove ${name} from Home`} onClick={() => onRemove(id)}>
          <Icon name="x" size={16} />
        </button>
      )}
    </div>
  );
}

export function WidgetGrid({ layout, onChange, editing, ctx }: WidgetGridProps) {
  const items = layout.widgets.map(w => ({
    id: w.id, name: widgetName(w, ctx.data), size: w.size, locked: isLocked(w), body: renderWidget(w, ctx),
  }));
  const name = (id: string) => items.find(item => item.id === id)?.name;
  return <WidgetGridItems items={items} editing={editing}
    onMove={(id, to) => {
      const next = moveWidget(layout, id, to);
      if (next !== layout) onChange(next, `${name(id)} moved to position ${next.widgets.findIndex(w => w.id === id) + 1} of ${items.length}.`);
    }}
    onResize={(id, size) => onChange(resizeWidget(layout, id, size), `${name(id)} is now ${SIZE_LABEL[size].toLowerCase()}.`)}
    onRemove={id => onChange(removeWidget(layout, id), `${name(id)} removed from Home.`)}
  />;
}

/** Shared widget editing for stores that use a different card document. */
export function WidgetGridItems({ items, editing, sizes = WIDGET_SIZES, onMove, onResize, onRemove }: GridItemsProps) {
  const [dragId, setDragId] = useState<string | null>(null);
  const [overId, setOverId] = useState<string | null>(null);
  const firstMovable = items[0]?.locked ? 1 : 0;
  const endDrag = () => { setDragId(null); setOverId(null); };
  const dropOn = (index: number, e: DragEvent) => {
    e.preventDefault();
    if (dragId) onMove(dragId, index);
    endDrag();
  };

  return (
    <ul className={cx('omh-grid', editing && 'omh-grid-editing')} aria-label="Widgets">
      {items.map((item, i) => {
        const canDrag = editing && !item.locked;
        return (
          <li
            key={item.id}
            className={cx('omh-cell', `omh-cell-${item.size}`, dragId === item.id && 'omh-dragging', overId === item.id && dragId !== item.id && 'omh-drop')}
            draggable={canDrag}
            onDragStart={(e) => {
              if (!canDrag) return;
              setDragId(item.id);
              e.dataTransfer.effectAllowed = 'move';
              e.dataTransfer.setData('text/plain', item.id);
            }}
            onDragEnd={endDrag}
            onDragOver={(e) => {
              if (!canDrag || !dragId) return;
              e.preventDefault();
              if (overId !== item.id) setOverId(item.id);
            }}
            onDrop={(e) => canDrag && dragId && dropOn(i, e)}
          >
            {editing && <EditBar item={item} index={i} count={items.length} firstMovable={firstMovable} sizes={sizes}
              onMove={onMove} onResize={onResize} onRemove={onRemove} />}
            {item.body}
          </li>
        );
      })}
    </ul>
  );
}
