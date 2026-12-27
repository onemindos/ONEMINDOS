// SPDX-License-Identifier: Apache-2.0
// Snap layouts (Atlas 01b): a small flyout on a window's maximise button. Each thumbnail is a layout,
// each part of it a button that puts the window there. Opens on hover or with the down arrow on the
// maximise button. Esc is handled by the window frame (it closes the flyout, never the window).
import { useState } from 'react';
import type { Rect } from './store';
import { QUARTERS, SNAP_LAYOUTS, type SnapZone } from './tiling';

interface Props {
  id: string;
  title: string;
  /** Focus the first zone when it opens (opened from the keyboard). */
  focusFirst: boolean;
  onSnap(rect: Rect): void;
}

export function SnapFlyout({ id, title, focusFirst, onSnap }: Props) {
  const [hint, setHint] = useState<string>();
  const zone = (place: SnapZone, first = false) => {
    const label = `${title} ${place.where}`;
    return <button key={place.where} type="button" className="wm-snap-zone" style={{ flexGrow: place.rect.width }} aria-label={label} data-on={hint === label || undefined}
      autoFocus={first} onPointerEnter={() => setHint(label)} onFocus={() => setHint(label)} onClick={() => onSnap(place.rect)} />;
  };
  return (
    <div id={id} className="wm-snap" role="group" aria-label={`Snap ${title}`}>
      <div className="wm-snap-layouts">
        {SNAP_LAYOUTS.map((layout, l) => (
          <div key={layout.id} className="wm-snap-layout" data-layout={layout.id}>
            {layout.zones.map((place, z) => zone(place, focusFirst && l === 0 && z === 0))}
          </div>
        ))}
        <div className="wm-snap-layout" data-layout="quarters">{QUARTERS.map(place => zone(place))}</div>
      </div>
      <p className="wm-snap-hint" aria-hidden="true">
        <span>{hint ?? 'Pick a place'}</span>
        <kbd>Alt Shift ← → ↑ ↓</kbd>
      </p>
    </div>
  );
}
