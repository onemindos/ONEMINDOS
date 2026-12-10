// SPDX-License-Identifier: Apache-2.0
import { APPEARANCE_WALLPAPERS, APPEARANCE_WALLPAPER_IDS, Dialog, Icon, useOptionalCustomize, WallpaperSurface, wallpaperLayers } from '@onemind/ui';
import { useId, useState } from 'react';
import { LAYOUTS, layoutSpace, type Layout, type Space } from './model';

const paneAreas = ['a', 'b', 'c', 'd'];

export function LayoutPreview({ layout }: { layout: Layout }) {
  const { areas, size } = LAYOUTS[layout];
  return <span className="spaces-thumbnail" aria-hidden="true" style={{
    gridTemplateAreas: areas,
    gridTemplateColumns: layout.startsWith('main-') ? '2fr 1fr' : undefined,
  }}>
    {paneAreas.slice(0, size).map(area => <i key={area} style={{ gridArea: area }} />)}
  </span>;
}

export function SpaceLayoutPicker({ space, update, close }: { space: Space; update: (next: Space) => void; close: () => void }) {
  const [warning, setWarning] = useState('');
  function choose(layout: Layout) {
    if (layout === space.layout) { close(); return; }
    const changed = layoutSpace(space, layout);
    if (!changed) {
      setWarning('Close a few tabs before reducing the number of panels.');
      return;
    }
    update(changed);
    close();
  }
  return <Dialog open title="Space layout" onClose={close}>
    <div className="spaces-thumbnails">
      {(Object.keys(LAYOUTS) as Layout[]).map(layout => <button type="button" key={layout}
        aria-pressed={space.layout === layout} onClick={() => choose(layout)}>
        <LayoutPreview layout={layout} />
        <strong>{LAYOUTS[layout].label}</strong>
      </button>)}
    </div>
    {warning && <p role="alert">{warning}</p>}
  </Dialog>;
}

export function SpaceWallpaperPicker({ wallpaper, select }: { wallpaper: string; select: (id: string) => void }) {
  const group = useId();
  const appearance = useOptionalCustomize();
  const inherited = appearance ? wallpaperLayers(appearance.prefs.wallpaper, appearance.wallpaperImage) : null;
  const options = [
    { id: 'default', label: 'Use desktop wallpaper', layers: inherited },
    ...APPEARANCE_WALLPAPER_IDS.map(id => ({ id, label: APPEARANCE_WALLPAPERS[id].name, layers: wallpaperLayers(id, null) })),
  ];
  return <fieldset className="om-cz-group">
    <legend>Wallpaper</legend>
    <div className="om-cz-wallpapers">
      {options.map(({ id, label, layers }) => <label key={id} className={`om-cz-wptile${wallpaper === id ? ' om-cz-on' : ''}`}>
        <input type="radio" name={group} checked={wallpaper === id} onChange={() => select(id)} />
        {layers ? <WallpaperSurface layers={layers} className="om-cz-wptile-art" />
          : <span className="om-cz-wptile-art om-cz-wptile-none" aria-hidden="true"><Icon name="x" size={20} /></span>}
        <span className="om-cz-wptile-label">{label}</span>
      </label>)}
    </div>
  </fieldset>;
}
