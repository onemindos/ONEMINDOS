// SPDX-License-Identifier: Apache-2.0
import { uuid4 } from '@onemind/sdk';
import { Button, Dialog } from '@onemind/ui';
import { useCallback, useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router';
import { applySavedLayout, MAX_SAVED_LAYOUTS, type SavedSpaceLayout, type Space, type SpaceWindow } from './model';

export interface LayoutWindows {
  captureWindows: () => SpaceWindow[];
  restoreWindows: (windows: SpaceWindow[]) => boolean;
}

export function SavedLayouts({ space, change, captureWindows, restoreWindows }: LayoutWindows & {
  space: Space;
  change: (space: Space) => void;
}) {
  const [saving, setSaving] = useState(false);
  const [name, setName] = useState('');
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const layouts = space.saved_layouts;
  const selected = layouts?.find(layout => layout.id === space.active_layout_id);
  const applied = useRef<string | undefined>(undefined);
  const cleanName = name.trim();
  const existing = layouts?.find(layout => layout.name.toLowerCase() === cleanName.toLowerCase());
  const atLimit = (layouts?.length ?? 0) >= MAX_SAVED_LAYOUTS;

  useEffect(() => {
    if (selected && applied.current !== selected.id && (pathname === '/' || pathname === '/spaces') && restoreWindows(selected.windows)) {
      applied.current = selected.id;
    }
  }, [pathname, restoreWindows, selected]);

  const apply = useCallback((layout: SavedSpaceLayout) => {
    if (restoreWindows(layout.windows)) applied.current = layout.id;
    change(applySavedLayout(space, layout));
  }, [change, restoreWindows, space]);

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
      navigate('/');
    }
    window.addEventListener('keydown', onKey, true);
    return () => window.removeEventListener('keydown', onKey, true);
  }, [apply, layouts, navigate]);

  function save() {
    const { kind, layout, split, wallpaper, slots, display_id } = space;
    const snapshot: SavedSpaceLayout = {
      id: existing?.id ?? uuid4(), name: cleanName, kind, layout, split, wallpaper, slots,
      display_id: display_id ?? null, windows: captureWindows(),
    };
    applied.current = snapshot.id;
    change({ ...space, active_layout_id: snapshot.id, saved_layouts: existing
      ? layouts?.map(item => item.id === existing.id ? snapshot : item)
      : [...(layouts ?? []), snapshot] });
    setSaving(false);
  }

  return <div className="spaces-layout-controls">
    <select aria-label="Saved layout" value={selected?.id ?? ''} onChange={event => {
      const layout = layouts?.find(item => item.id === event.currentTarget.value);
      if (layout) apply(layout);
    }}>
      <option value="" disabled>Current layout</option>
      {layouts?.map((layout, index) => <option value={layout.id} key={layout.id}>{layout.name} (Ctrl+Alt+{index + 1})</option>)}
    </select>
    <Button variant="secondary" size="sm" onClick={() => { setName(''); setSaving(true); }}>Save current as layout</Button>
    {selected && <Button variant="secondary" size="sm" onClick={() => apply(selected)}>Reset to saved</Button>}
    <Dialog open={saving} title="Save current as layout" onClose={() => setSaving(false)}>
      <form onSubmit={event => { event.preventDefault(); if (cleanName && (!atLimit || existing)) save(); }}>
        <div className="spaces-form"><label>Layout name <input autoFocus required value={name} maxLength={80} onChange={event => setName(event.currentTarget.value)} /></label></div>
        {atLimit && <p>This space has nine layouts. Enter an existing name to update it.</p>}
        <div className="spaces-actions"><Button type="submit" disabled={!cleanName || (atLimit && !existing)}>{existing ? 'Update saved layout' : 'Save layout'}</Button></div>
      </form>
    </Dialog>
  </div>;
}
