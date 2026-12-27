// SPDX-License-Identifier: Apache-2.0
// "Edit this Space": the one place for everything a person can change about a Space.
import { useId, useState } from 'react';
import { Link } from 'react-router';
import { Button, Dialog } from '@onemind/ui';
import type { components } from '@onemind/sdk';
import { displayLabel, displayOption, kioskHref, type DisplayTargets } from './displayTargets';
import type { SavedSpaceLayout, Layout, Space } from './model';
import { SavedLayouts, type LayoutWindows } from './SavedLayouts';
import { LayoutChoice, SpaceWallpaperPicker } from './SpaceAppearance';
import { downloadSpaceKit } from './SpaceKits';

type Site = components['schemas']['GeoSite'];

export function EditSpace({ space, sites, displays, pinnedTo, close, update, changeLayout, addPanel, captureWindows, apply, duplicate, remove }: {
  space: Space;
  /** Undefined while the hub is still being asked. */
  sites?: Site[];
  displays: DisplayTargets;
  /** The displays that show this Space. */
  pinnedTo: string[];
  close: () => void;
  update: (space: Space) => void;
  /** False when the panels do not fit the layout. */
  changeLayout: (layout: Layout) => boolean;
  addPanel: () => void;
  captureWindows: LayoutWindows['captureWindows'];
  apply: (layout: SavedSpaceLayout) => void;
  duplicate?: () => void;
  /** Not there for the Desktop: it stays, and it stays a desktop. */
  remove?: () => void;
}) {
  const [name, setName] = useState(space.name);
  const [removing, setRemoving] = useState(false);
  const [warning, setWarning] = useState('');
  const displayHelp = useId();
  const available = displays.monitors.filter(monitor => monitor.enabled);
  return <Dialog open title="Edit this Space" onClose={close}><div className="spaces-edit">
    <div className="spaces-form">
      <label>Name <input value={name} maxLength={80} onChange={event => setName(event.currentTarget.value)} onBlur={() => {
        if (name.trim()) update({ ...space, name: name.trim() });
        else setName(space.name);
      }} /></label>
    </div>
    <SpaceWallpaperPicker wallpaper={space.wallpaper} select={wallpaper => update({ ...space, wallpaper })} />
    <fieldset className="om-cz-group">
      <legend>Layout</legend>
      {space.kind === 'panels' && <>
        <LayoutChoice active={space.layout} select={changeLayout} />
        <div className="spaces-actions"><Button size="sm" variant="secondary" onClick={addPanel}>Add a panel</Button></div>
      </>}
      <SavedLayouts space={space} change={update} captureWindows={captureWindows} apply={apply} />
    </fieldset>
    <fieldset className="om-cz-group">
      <legend>Place and screen</legend>
      <div className="spaces-form">
        <label>Place <select value={space.place_id ?? ''} onChange={event => update({ ...space, place_id: event.currentTarget.value || null })}>
          <option value="">All places</option>
          {space.place_id && sites && !sites.some(site => site.id === space.place_id) && <option value={space.place_id}>Unknown place</option>}
          {space.place_id && !sites && <option value={space.place_id}>Checking…</option>}
          {sites?.map(site => <option value={site.id} key={site.id}>{site.name}</option>)}
        </select></label>
        {remove && <label>Kind <select value={space.kind} onChange={event => update({ ...space, kind: event.currentTarget.value as Space['kind'] })}>
          <option value="panels">Panels</option><option value="desktop">Full desktop</option>
        </select></label>}
        <label>Layout display <select value={space.display_id ?? ''} aria-describedby={displayHelp} onChange={event => {
          const value = event.currentTarget.value;
          if (!value || available.some(monitor => monitor.connector === value)) update({ ...space, display_id: value || null });
        }}>
          <option value="">Default display</option>
          {space.display_id && !available.some(monitor => monitor.connector === space.display_id)
            && <option value={space.display_id} disabled>{displayLabel(displays, space.display_id)}</option>}
          {available.map(monitor => <option value={monitor.connector} key={monitor.connector}>{displayOption(monitor)}</option>)}
        </select></label>
        <p className="om-hint" id={displayHelp}>This hint is saved with the layout. <Link to="/settings/desktop" onClick={close}>Pin a Space in Desktop settings</Link> to show it in the display viewer.</p>
        {pinnedTo.map(id => <p key={id}>Pinned to <a href={kioskHref(id)} target="_blank" rel="noopener">{displayLabel(displays, id)}</a></p>)}
      </div>
    </fieldset>
    <fieldset className="om-cz-group">
      <legend>Kit</legend>
      <p className="om-hint">A file with this Space, for another person or another box. New Space opens such a file.</p>
      <Button size="sm" variant="secondary" onClick={() => {
        try { downloadSpaceKit(space); setWarning(''); }
        catch (cause) { setWarning(cause instanceof Error ? cause.message : 'Could not download the Space kit.'); }
      }}>Save as kit</Button>
      {warning && <p role="alert">{warning}</p>}
    </fieldset>
    <div className="spaces-actions">
      <Button variant="secondary" onClick={duplicate} disabled={!duplicate}>Duplicate</Button>
      {remove && <Button variant="danger" onClick={() => removing ? remove() : setRemoving(true)}>{removing ? `Remove ${space.name} for good` : 'Remove this Space'}</Button>}
    </div>
  </div></Dialog>;
}
