// SPDX-License-Identifier: Apache-2.0
import { uuid4 } from '@onemind/sdk';
import { Button, Dialog } from '@onemind/ui';
import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router';
import { applySavedLayout, MAX_SAVED_LAYOUTS, type SavedSpaceLayout, type Space, type SpaceWindow } from './model';
import { MenuItem, MenuSection, type RunFromMenu } from './SpaceMenu';

export interface LayoutWindows {
  captureWindows: () => SpaceWindow[];
  restoreWindows: (windows: SpaceWindow[]) => boolean;
}

/** The saved layouts in the Space menu. The shortcuts and the dialog also work while the menu is closed. */
export function SavedLayouts({ space, change, captureWindows, restoreWindows, open, run }: LayoutWindows & {
  space: Space;
  change: (space: Space) => void;
  open: boolean;
  run: RunFromMenu;
}) {
  const [saving, setSaving] = useState(false);
  const [name, setName] = useState('');
  const nameField = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();
  const layouts = space.saved_layouts;
  const selected = layouts?.find(layout => layout.id === space.active_layout_id);
  const cleanName = name.trim();
  const existing = layouts?.find(layout => layout.name.toLowerCase() === cleanName.toLowerCase());
  const atLimit = (layouts?.length ?? 0) >= MAX_SAVED_LAYOUTS;

  const apply = useCallback((layout: SavedSpaceLayout) => {
    restoreWindows(layout.windows);
    change(applySavedLayout(space, layout));
    // The layout brings its own windows: the desktop has the focus, whichever window had it before.
    navigate('/');
  }, [change, navigate, restoreWindows, space]);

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

  function save() {
    const { kind, layout, split, wallpaper, slots, display_id } = space;
    const snapshot: SavedSpaceLayout = {
      id: existing?.id ?? uuid4(), name: cleanName, kind, layout, split, wallpaper, slots,
      display_id: display_id ?? null, windows: captureWindows(),
    };
    change({ ...space, active_layout_id: snapshot.id, saved_layouts: existing
      ? layouts?.map(item => item.id === existing.id ? snapshot : item)
      : [...(layouts ?? []), snapshot] });
    setSaving(false);
  }

  return <>
    {open && !!layouts?.length && <MenuSection title="Saved layouts">
      {layouts.map((layout, index) => <MenuItem key={layout.id} chosen={layout === selected} shortcut={`Ctrl+Alt+${index + 1}`}
        onClick={() => run(() => apply(layout))}>{layout.name}</MenuItem>)}
    </MenuSection>}
    {open && <MenuItem onClick={() => run(() => { setName(''); setSaving(true); })}>Save this layout</MenuItem>}
    {open && selected && <MenuItem onClick={() => run(() => apply(selected))}>Go back to the saved layout</MenuItem>}
    <Dialog open={saving} title="Save this layout" initialFocus={nameField} onClose={() => setSaving(false)}>
      <form onSubmit={event => { event.preventDefault(); if (cleanName && (!atLimit || existing)) save(); }}>
        <div className="spaces-form"><label>Layout name <input ref={nameField} required value={name} maxLength={80} onChange={event => setName(event.currentTarget.value)} /></label></div>
        {atLimit && <p>This space has nine layouts. Enter an existing name to update it.</p>}
        <div className="spaces-actions"><Button type="submit" disabled={!cleanName || (atLimit && !existing)}>{existing ? 'Update saved layout' : 'Save layout'}</Button></div>
      </form>
    </Dialog>
  </>;
}
