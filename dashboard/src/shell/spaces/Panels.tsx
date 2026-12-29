// SPDX-License-Identifier: Apache-2.0
// A Space made of panels. Each panel has the buttons a window has, in the same corner, and every line between panels moves.
import { useEffect, useRef, type CSSProperties, type KeyboardEvent, type PointerEvent } from 'react';
import { useNavigate } from 'react-router';
import { getAppIdentity, Icon } from '@onemind/ui';
import { nativeCataloguePath } from '../../apps/catalogue';
import { useWindowNames } from '../windowIdentity';
import { beginDrag } from '../wm/geometry';
import { ScreenRoutes } from '../wm/ScreenRoutes';
import { clampSplit, focusPanelTab, LAYOUTS, layoutFor, panelScreen, removePanelTab, SPLIT_MAX, SPLIT_MIN, standalonePanelScreen, type Space } from './model';
import { clampRow, ROW_MAX, ROW_MIN, usePanelPlaces, withoutPanel } from './panelPlaces';

const AREAS = ['a', 'b', 'c', 'd'];

export function panelTitle(id: string) {
  if (id === 'cloudtak') return 'CloudTAK';
  if (id === 'tak-server') return 'TAK Server';
  return getAppIdentity(id)?.name ?? panelScreen(id)?.title ?? id.split('-').map(word => word.charAt(0).toUpperCase() + word.slice(1)).join(' ');
}

interface PanelFocus { slot: number; tab: number }

export function Panels({ space, update, pick, focus, focusHandled }: {
  space: Space; update: (space: Space) => void; pick: (index: number) => void;
  focus?: PanelFocus; focusHandled: () => void;
}) {
  const navigate = useNavigate();
  const { identify, builtins } = useWindowNames();
  const [places, setPlaces] = usePanelPlaces(space.id, space.slots.length);
  const { row, full, away } = places;
  const frame = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!focus) return;
    if ((full !== null && full !== focus.slot) || away.includes(focus.slot)) {
      setPlaces({ ...places, full: null, away: away.filter(index => index !== focus.slot) });
      return;
    }
    const tab = frame.current?.querySelector<HTMLElement>(`[data-panel-tab="${focus.slot}-${focus.tab}"]`);
    if (tab && !tab.closest('[inert]')) tab.focus();
    focusHandled();
  }, [away, focus, focusHandled, full, places, setPlaces]);
  const shown = full !== null ? [full] : space.slots.map((_, i) => i).filter(i => !away.includes(i));
  // With a panel put away the others share the whole Space.
  const layout = shown.length === space.slots.length ? space.layout : layoutFor(shown.length);
  const rows = (layout === 'main-two' || layout === 'grid') && shown.length > 2;
  const style = { gridTemplateAreas: LAYOUTS[layout].areas, '--space-split': `${space.split * 100}%`, '--space-row': `${row * 100}%` } as CSSProperties;

  function setTab(slotIndex: number, tabIndex: number) {
    update(focusPanelTab(space, slotIndex, tabIndex));
  }
  function closeTab(index: number) {
    const next = removePanelTab(space, index);
    if (next.slots.length < space.slots.length) setPlaces(withoutPanel(places, index));
    update(next);
  }
  const nameOf = (index: number) => {
    const slot = space.slots[index]!;
    const active = slot.tabs[slot.active_tab];
    return active ? panelTitle(active) : `Panel ${index + 1}`;
  };
  const toggleFull = (index: number) => setPlaces({ ...places, full: full === index ? null : index });
  const putAway = (index: number) => setPlaces({ ...places, full: full === index ? null : full, away: [...away, index] });
  const bringBack = (index: number) => setPlaces({ ...places, full: null, away: away.filter(n => n !== index) });

  return <div className="spaces-frame" ref={frame}>
    <div className="spaces-panels" data-layout={layout} data-rows={rows || undefined} style={style}>
      {space.slots.map((slot, index) => {
        const active = slot.tabs[slot.active_tab];
        const screen = active ? standalonePanelScreen(active) : undefined;
        const native = active && (!screen || active === 'library') ? nativeCataloguePath(active, builtins) : undefined;
        const path = screen?.id === 'map' && space.place_id ? `${screen.path}?site=${encodeURIComponent(space.place_id)}` : native ?? screen?.path;
        const name = nameOf(index);
        const at = shown.indexOf(index);
        return <section className="spaces-panel" style={{ gridArea: AREAS[at] }} hidden={at < 0} key={index} aria-label={`Panel ${index + 1}`}>
          <header className="spaces-panel-tabs" onDoubleClick={event => { if (!(event.target as Element).closest('button') && space.slots.length > 1) toggleFull(index); }}>
            <span className="spaces-panel-number" aria-hidden="true">{index + 1}</span>
            <div className="spaces-tab-list" role="group" aria-label={`Tabs in panel ${index + 1}`}>
              {slot.tabs.map((id, tabIndex) => <button key={`${id}-${tabIndex}`} type="button" data-panel-tab={`${index}-${tabIndex}`} aria-pressed={tabIndex === slot.active_tab} onClick={() => setTab(index, tabIndex)}>{panelTitle(id)}</button>)}
            </div>
            <button type="button" className="dsk-wbtn" aria-label={`Add tab to panel ${index + 1}`} title="Add a tab" onClick={() => pick(index)}><Icon name="plus" size={16} /></button>
            {path && <button type="button" className="dsk-wbtn" aria-label={`Pop out ${identify(path).title}`} title="Take it out as a window" onClick={() => {
              closeTab(index);
              void navigate(path);
            }}><Icon name="external" size={15} /></button>}
            <button type="button" className="dsk-wbtn" aria-label={`Minimise ${name}`} title="Minimise: it waits below" onClick={() => putAway(index)}><Icon name="window-minimise" size={16} /></button>
            {space.slots.length > 1 && <button type="button" className="dsk-wbtn" aria-label={`${full === index ? 'Restore' : 'Maximise'} ${name}`} title={full === index ? 'Back to its place' : 'Full size'}
              onClick={() => toggleFull(index)}><Icon name={full === index ? 'window-back' : 'window-full'} size={full === index ? 15 : 14} /></button>}
            <button type="button" className="dsk-wbtn dsk-close" aria-label={`Close ${active ? name : 'tab'} in panel ${index + 1}`} title="Close" onClick={() => closeTab(index)}><Icon name="x" size={18} /></button>
          </header>
          <div className="spaces-panel-body">{path ? <ScreenRoutes location={path} /> : <p>Panel is not connected yet.</p>}</div>
        </section>;
      })}
      {shown.length > 1 && <Line label="Resize panel columns" way="column" value={space.split} min={SPLIT_MIN} max={SPLIT_MAX} set={value => update({ ...space, split: clampSplit(value) })} />}
      {rows && <Line label="Resize panel rows" way="row" value={row} min={ROW_MIN} max={ROW_MAX} set={value => setPlaces({ ...places, row: clampRow(value) })} />}
    </div>
    {away.length > 0 && <div className="spaces-away" role="group" aria-label="Minimised panels">
      {away.map(index => <button key={index} type="button" onClick={() => bringBack(index)} aria-label={`Bring back ${nameOf(index)}`}>
        <Icon name={panelScreen(space.slots[index]!.tabs[space.slots[index]!.active_tab] ?? '')?.icon ?? 'window-full'} size={16} /> {nameOf(index)}
      </button>)}
    </div>}
  </div>;
}

/** The line between two columns or two rows: pulled with a mouse or a finger, moved with the arrow keys. */
function Line({ label, way, value, min, max, set }: { label: string; way: 'column' | 'row'; value: number; min: number; max: number; set: (value: number) => void }) {
  const end = useRef<(() => void) | undefined>(undefined);
  const put = (event: PointerEvent<HTMLInputElement>) => {
    const rect = event.currentTarget.parentElement?.getBoundingClientRect();
    if (rect?.width && rect.height) set(way === 'row' ? (event.clientY - rect.top) / rect.height : (event.clientX - rect.left) / rect.width);
  };
  const over = () => { end.current?.(); end.current = undefined; };
  return <input type="range" aria-label={label} aria-orientation={way === 'row' ? 'vertical' : 'horizontal'} className="spaces-divider" data-way={way} min={min} max={max} step={0.01} value={value}
    onChange={event => set(event.currentTarget.valueAsNumber)}
    onKeyDown={(event: KeyboardEvent) => {
      // A slider counts up with the up arrow; a line between rows moves up with it.
      const by = way === 'row' ? { ArrowUp: -0.02, ArrowDown: 0.02 }[event.key] : undefined;
      if (by) { event.preventDefault(); set(value + by); }
    }}
    onPointerDown={event => {
      if (event.button !== 0) return;
      event.preventDefault();
      event.currentTarget.focus();
      event.currentTarget.setPointerCapture(event.pointerId);
      over();
      end.current = beginDrag(way === 'row' ? 'row-resize' : 'col-resize');
    }}
    onPointerMove={event => { if (event.currentTarget.hasPointerCapture(event.pointerId)) put(event); }}
    onLostPointerCapture={over} />;
}
