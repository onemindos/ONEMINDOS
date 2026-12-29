// SPDX-License-Identifier: Apache-2.0
import { useEffect, useId, useLayoutEffect, useRef, useState, type CSSProperties, type KeyboardEvent, type PointerEvent } from 'react';
import { useNavigate } from 'react-router';
import { AppIcon, Icon } from '@onemind/ui';
import { Unseen } from '../../lib/hooks';
import { COMPACT_WINDOWS, parentPath } from '../DesktopShell';
import { WindowId } from './beforeClose';
import { ScreenRoutes } from './ScreenRoutes';
import { useWindowNames } from '../windowIdentity';
import { useKeymap } from '../keys/useKeymap';
import { SnapFlyout } from './SnapFlyout';
import { adjust, beginDrag, EDGES, smallest, smallestPercent, type Handle } from './geometry';
import { HOME_COLUMN, WORKSPACES, type DesktopWindow, type Rect } from './store';
import { SNAP_LAYOUTS, snapRect, step } from './tiling';
import './snap.css';

const INITIAL_WINDOW_SIZE: Readonly<Partial<Record<string, { width: number; height: number }>>> = {
  home: { width: 1040, height: 680 },
  files: { width: 960, height: 640 },
};

const HOVER_OPEN_MS = 350;
const HOVER_CLOSE_MS = 250;
const HALVES = SNAP_LAYOUTS[0]!.zones;
/** On the focused maximise button (a menu button, not a global shortcut), the down arrow opens snap layouts. */
const OPENS_SNAP: ReadonlySet<string> = new Set(['ArrowDown']);

/** A press is a drag only after this many pixels, so a double click on the title bar never moves the window. */
const DRAG_FROM = 4;

interface Drag { handle: Handle; rect: Rect; x: number; y: number; left: number; top: number; width: number; height: number; moved: boolean; end: () => void }

interface Props {
  item: DesktopWindow;
  z: number;
  active: boolean;
  narrow: boolean;
  /** False when the window lives on another workspace. */
  here: boolean;
  /** Nobody can see it now. */
  unseen: boolean;
  /** Where tiling puts this window, when tiling is on. */
  tile?: Rect;
  /** Absent where the window's menu in the bar has it. */
  onSend?(workspace: number): void;
  /** `byItself`: the first size of a new window, not a person's choice. */
  onPosition(rect: Rect, byItself?: boolean): void;
  /** A half, a quarter or, for all of the stage, full size. `from` is where a drag began. */
  onSnap(rect: Rect, from?: Rect): void;
  onMax(): void;
  onClose(): void;
  onMinimise(): void;
  onMakePanel?(): void;
}
export function WindowFrame({ item, z, active, narrow, here, unseen, tile, onSend, onPosition, onSnap, onMax, onClose, onMinimise, onMakePanel }: Props) {
  const navigate = useNavigate();
  const label = useId();
  const frame = useRef<HTMLElement>(null);
  const drag = useRef<Drag | null>(null);
  const { id, path, rect, maximised, ws } = item;
  /** Where the window would go if it were let go now. */
  const [landing, setLanding] = useState<Rect | null>(null);
  const { title, icon, app, screenApp, source } = useWindowNames().identify(path);
  const tileApp = app ?? screenApp;
  // Buttons still say what they do while the title is empty.
  const called = title || 'window';
  // Snap layouts (Atlas 01b): only for a free window on a wide screen (tiling and phones place windows themselves).
  const canSnap = !narrow && !tile;
  const snapId = useId();
  const maxButton = useRef<HTMLButtonElement>(null);
  const [snap, setSnap] = useState<{ keyboard: boolean } | null>(null);
  const hover = useRef<number | undefined>(undefined);
  useEffect(() => () => { window.clearTimeout(hover.current); drag.current?.end(); }, []);
  const later = (fn: () => void, ms: number) => { window.clearTimeout(hover.current); hover.current = window.setTimeout(fn, ms); };
  function snapTo(r: Rect) {
    setSnap(null);
    onSnap(r);
  }
  function place(way: 'up' | 'down') {
    const next = step(item, way);
    if (next === 'full') { if (!maximised) onMax(); }
    else if (next === 'back') onMax();
    else if (next === 'away') onMinimise();
    else if (next === item.own) onPosition(next);
    else onSnap(next);
  }
  // Esc closes an open flyout (hover- or keyboard-opened), never the window: taken first, in the capture phase.
  useEffect(() => {
    if (!snap) return;
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      e.preventDefault();
      e.stopPropagation();
      setSnap(null);
      if (snap.keyboard || maxButton.current?.parentElement?.contains(document.activeElement)) maxButton.current?.focus();
    };
    window.addEventListener('keydown', onKey, true);
    return () => window.removeEventListener('keydown', onKey, true);
  }, [snap]);
  useKeymap({
    'snap-left': () => (active && here && canSnap ? snapTo(HALVES[0]!.rect) : false),
    'snap-right': () => (active && here && canSnap ? snapTo(HALVES[1]!.rect) : false),
    'snap-up': () => (active && here && canSnap ? place('up') : false),
    'snap-down': () => (active && here && canSnap ? place('down') : false),
  });
  const up = parentPath(path.split(/[?#]/)[0]!);
  const sizedWindow = useRef(false);
  useLayoutEffect(() => {
    const initial = INITIAL_WINDOW_SIZE[id];
    if (!initial || narrow || maximised || tile || sizedWindow.current) return;
    const stage = frame.current?.parentElement?.getBoundingClientRect();
    if (!stage?.width || !stage.height) return;
    sizedWindow.current = true;
    // Files can tell a fresh window from a saved rectangle, even when the rectangles match.
    if (id === 'files' && !item.needsInitialSize) return;
    if (id === 'home' && (rect.x < HOME_COLUMN || rect.width !== 100 - HOME_COLUMN - 10 || rect.height !== 84)) return;
    const width = Math.min(100, initial.width * 100 / stage.width);
    const height = Math.min(100, initial.height * 100 / stage.height);
    onPosition({ x: (100 - width) / 2, y: (100 - height) / 2, width, height }, true);
  }, [id, item.needsInitialSize, maximised, narrow, onPosition, rect, tile]);
  const stageOf = () => frame.current?.parentElement?.getBoundingClientRect();
  function pointerDown(e: PointerEvent<HTMLButtonElement>, handle: Handle) {
    if (e.button !== 0 || narrow || tile || (maximised && handle !== 'move')) return;
    const stage = stageOf();
    if (!stage?.width || !stage.height) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    drag.current?.end();
    drag.current = { handle, rect, x: e.clientX, y: e.clientY, left: stage.left, top: stage.top, width: stage.width, height: stage.height, moved: false,
      end: beginDrag(getComputedStyle(e.currentTarget).cursor) };
  }
  function pointerMove(e: PointerEvent<HTMLButtonElement>) {
    const d = drag.current;
    if (!d || !e.currentTarget.hasPointerCapture(e.pointerId)) return;
    if (!d.moved) {
      if (Math.hypot(e.clientX - d.x, e.clientY - d.y) < DRAG_FROM) return;
      d.moved = true;
      // Pulled off full size, a half or a quarter it has its own size again, under the pointer.
      const own = item.own ?? (maximised ? rect : undefined);
      if (d.handle === 'move' && own) {
        const at = (d.x - d.left) * 100 / d.width, now = maximised ? { x: 0, y: 0, width: 100 } : rect;
        d.rect = { ...own, x: at - own.width * (at - now.x) / now.width, y: now.y };
      }
    }
    onPosition(adjust(d.rect, d.handle, (e.clientX - d.x) * 100 / d.width, (e.clientY - d.y) * 100 / d.height, smallestPercent(id, d)));
    if (d.handle === 'move') setLanding(landingAt(d, e));
  }
  const landingAt = (d: Drag, e: PointerEvent) => snapRect((e.clientX - d.left) * 100 / d.width, (e.clientY - d.top) * 100 / d.height);
  function arrow(e: KeyboardEvent<HTMLButtonElement>, handle: Handle) {
    const movement: Record<string, [number, number]> = { ArrowLeft: [-2, 0], ArrowRight: [2, 0], ArrowUp: [0, -2], ArrowDown: [0, 2] };
    const delta = e.altKey || e.ctrlKey || e.metaKey ? undefined : movement[e.key];
    if (delta && !maximised && !tile) { e.preventDefault(); onPosition(adjust(rect, handle, ...delta, smallestPercent(id, stageOf() ?? { width: 0, height: 0 }))); }
  }
  // Let go at an edge or a corner of the stage, the window takes that half, quarter or all of it.
  function pointerUp(e: PointerEvent<HTMLButtonElement>) {
    const d = drag.current;
    const place = d?.moved && d.handle === 'move' ? landingAt(d, e) : null;
    if (place) onSnap(place, d!.rect);
  }
  function dragOver() {
    drag.current?.end();
    drag.current = null;
    setLanding(null);
  }
  const interaction = (handle: Handle) => ({
    onPointerDown: (e: PointerEvent<HTMLButtonElement>) => pointerDown(e, handle),
    onPointerMove: pointerMove,
    onPointerUp: pointerUp,
    onLostPointerCapture: dragOver,
    onKeyDown: (e: KeyboardEvent<HTMLButtonElement>) => arrow(e, handle),
  });
  const full = maximised || narrow;
  const at = !full && tile ? tile : rect;
  const need = smallest(id);
  const style = { '--wm-min-w': `${need.width}px`, '--wm-min-h': `${need.height}px`, '--wm-x': `${at.x}%`, '--wm-y': `${at.y}%`, zIndex: z, left: full ? '0%' : at.x + '%', top: full ? '0%' : at.y + '%', width: full ? '100%' : at.width + '%', height: full ? '100%' : at.height + '%' } as CSSProperties;
  const activate = () => { if (!active) navigate(path); };
  return <>
  {landing && <div className="wm-landing" aria-hidden="true" style={{ zIndex: z, left: `${landing.x}%`, top: `${landing.y}%`, width: `${landing.width}%`, height: `${landing.height}%` }} />}
  <section ref={frame} data-window-id={id} className="dsk-window wm-frame" hidden={item.minimised || !here} data-tiled={!full && tile ? '' : undefined} data-full={full || undefined} data-unseen={unseen || undefined} style={style} aria-labelledby={label}
    data-size={COMPACT_WINDOWS.has(id) ? 'compact' : undefined} onPointerDownCapture={activate} onFocusCapture={activate}>
    <span id={label} className="om-visually-hidden">{title}</span>
    <div className="dsk-window-bar wm-titlebar">
      {up && <button className="dsk-wbtn" aria-label="Back" onClick={() => navigate(up)}><Icon name="chevron" className="dsk-flip" size={18} /></button>}
      {/* The title bar names the window for the eye; assistive tech hears the name once, from the region's label. */}
      <span className="wm-title" aria-hidden="true">{tileApp ? <AppIcon app={tileApp} source={source ?? "onemind"} size={18} /> : <Icon name={icon} size={16} />}<span className="wm-title-text">{title}</span></span>
      {!narrow && <button className="wm-move" aria-label={`Move ${called}`} title="Drag or use arrow keys to move. Double-click for full size and back." {...interaction('move')} onDoubleClick={onMax} />}
            {!narrow && onSend && <button className="dsk-wbtn wm-send" aria-label={`Workspace ${ws + 1}: Send ${called} to workspace ${(ws + 1) % WORKSPACES + 1}`} title={`On workspace ${ws + 1}. Send to the next one (Alt Shift 1 to 4 picks directly)`} onClick={() => onSend((ws + 1) % WORKSPACES)}>{ws + 1}</button>}
      {onMakePanel && <button type="button" className="om-btn om-btn-sm om-btn-secondary" onClick={onMakePanel}>Make panel</button>}
      {/* Always these three, in this order, in this corner. */}
      <button className="dsk-wbtn" aria-label={`Minimise ${called}`} title="Minimise to the dock" onClick={onMinimise}><Icon name="window-minimise" size={16} /></button>
      {!narrow && (
        <span className="wm-maxwrap" onPointerEnter={() => canSnap && later(() => setSnap((s) => s ?? { keyboard: false }), HOVER_OPEN_MS)} onPointerLeave={() => later(() => setSnap((s) => (s?.keyboard ? s : null)), HOVER_CLOSE_MS)}
          onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setSnap(null); }}>
          <button ref={maxButton} className="dsk-wbtn" aria-label={`${maximised ? 'Restore' : 'Maximise'} ${called}`} onClick={onMax}
            title={canSnap ? 'Maximise. Hover or press the down arrow for halves and quarters.' : undefined}
            aria-expanded={canSnap ? !!snap : undefined} aria-controls={canSnap && snap ? snapId : undefined}
            onKeyDown={(e) => { if (OPENS_SNAP.has(e.key) && canSnap) { e.preventDefault(); setSnap({ keyboard: true }); } }}><Icon name={maximised ? 'window-back' : 'window-full'} size={maximised ? 15 : 14} /></button>
          {canSnap && snap && <SnapFlyout id={snapId} title={called} focusFirst={snap.keyboard} onSnap={snapTo} />}
        </span>
      )}
      <button className="dsk-wbtn dsk-close" aria-label={`Close ${called}`} onClick={onClose}><Icon name="x" size={18} /></button>
    </div>
    <div inert={!active} aria-hidden={!active || undefined} tabIndex={0} className="dsk-window-body">
      <WindowId.Provider value={id}><Unseen.Provider value={unseen}><ScreenRoutes location={path} /></Unseen.Provider></WindowId.Provider>
    </div>
    {!full && !tile && EDGES.map(edge => <button key={edge} className="wm-edge" data-edge={edge} aria-label={`Resize ${called} (${edge.toUpperCase()})`} {...interaction(edge)} />)}
  </section>
  </>;
}
