// SPDX-License-Identifier: Apache-2.0
import { uuid4 } from '@onemind/sdk';
import { Button } from '@onemind/ui';
import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router';
import { applySavedLayout, MAX_SAVED_LAYOUTS, type SavedSpaceLayout, type Space, type SpaceWindow } from './model';

export interface LayoutWindows {
  /** The windows for the hub, and how many this browser keeps for this layout. */
  captureWindows: (layoutId: string) => { windows: SpaceWindow[]; all: number };
  restoreWindows: (layout: SavedSpaceLayout) => boolean;
}

/** Puts a saved layout back. Its shortcuts, Ctrl+Alt+1 to 9, work wherever the person is. */
export function useSavedLayouts(space: Space | undefined, change: (space: Space) => void, restoreWindows: LayoutWindows['restoreWindows']) {
  const navigate = useNavigate();
  const apply = useCallback((layout: SavedSpaceLayout) => {
    if (!space) return;
    restoreWindows(layout);
    change(applySavedLayout(space, layout));
    // The layout brings its own windows: the desktop has the focus, whichever window had it before.
    void navigate('/');
  }, [change, navigate, restoreWindows, space]);

  const layouts = space?.saved_layouts;
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (!event.altKey || !event.ctrlKey || event.metaKey || event.shiftKey || event.defaultPrevented || document.querySelector('[aria-modal=true]')) return;
      if ((event.target as HTMLElement | null)?.closest('input, textarea, select, [contenteditable]')) return;
      const index = /^Digit([1-9])$/.exec(event.code)?.[1];
      const layout = index ? layouts?.[Number(index) - 1] : undefined;
      if (!layout) return;
      event.preventDefault();
      event.stopPropagation();
      apply(layout);
    }
    window.addEventListener('keydown', onKey, true);
    return () => window.removeEventListener('keydown', onKey, true);
  }, [apply, layouts]);
  return apply;
}

/** The saved layouts in "Edit this Space": go back to one, or keep how the Space is now under a name. */
export function SavedLayouts({ space, change, captureWindows, apply }: {
  space: Space;
  change: (space: Space) => void;
  captureWindows: LayoutWindows['captureWindows'];
  apply: (layout: SavedSpaceLayout) => void;
}) {
  const [name, setName] = useState('');
  const [saved, setSaved] = useState('');
  const layouts = space.saved_layouts ?? [];
  const cleanName = name.trim();
  const existing = layouts.find(layout => layout.name.toLowerCase() === cleanName.toLowerCase());
  const atLimit = layouts.length >= MAX_SAVED_LAYOUTS;

  function save() {
    const { kind, layout, split, wallpaper, slots, display_id } = space;
    const id = existing?.id ?? uuid4();
    const { windows, all } = captureWindows(id);
    const snapshot: SavedSpaceLayout = {
      id, name: cleanName, kind, layout, split, wallpaper, slots,
      display_id: display_id ?? null, windows,
    };
    change({ ...space, active_layout_id: snapshot.id, saved_layouts: existing
      ? layouts.map(item => item.id === existing.id ? snapshot : item)
      : [...layouts, snapshot] });
    setSaved(`Saved as ${cleanName}.${all > windows.length ? ` Here it opens all ${all} windows, on another device the ${windows.length} used last.` : ''}`);
    setName('');
  }

  return <>
    {layouts.length > 0 && <div className="spaces-actions" role="group" aria-label="Saved layouts">
      {layouts.map((layout, index) => <Button key={layout.id} size="sm" variant="secondary" aria-pressed={layout.id === space.active_layout_id} title={`Ctrl+Alt+${index + 1}`}
        onClick={() => apply(layout)}>{layout.name}</Button>)}
    </div>}
    <form className="spaces-save-layout" onSubmit={event => { event.preventDefault(); if (cleanName && (!atLimit || existing)) save(); }}>
      <label>Keep this layout as <input aria-label="Layout name" value={name} maxLength={80} onChange={event => { setName(event.currentTarget.value); setSaved(''); }} /></label>
      <Button type="submit" size="sm" variant="secondary" disabled={!cleanName || (atLimit && !existing)}>{existing ? 'Update saved layout' : 'Save layout'}</Button>
    </form>
    <p className="om-hint" role="status">{saved || (atLimit ? 'This Space has nine layouts. Enter an existing name to update it.' : 'Panels, windows and wallpaper as they are now.')}</p>
  </>;
}
