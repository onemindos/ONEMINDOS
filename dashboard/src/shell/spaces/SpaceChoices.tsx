// SPDX-License-Identifier: Apache-2.0
import { useState } from 'react';
import { LAYOUTS, SPACE_SHORTCUTS, type Space } from './model';

const areas = ['a', 'b', 'c', 'd'];

export function SpaceChoices({ spaces, active, choose }: { spaces: Space[]; active: string; choose: (id: string) => void }) {
  const [query, setQuery] = useState('');
  const needle = query.trim().toLocaleLowerCase();
  const groups = new Map<string, { space: Space; shortcut?: string }[]>();
  spaces.forEach((space, index) => {
    const label = space.group ?? 'Ungrouped';
    if (![space.name, label].some(text => text.toLocaleLowerCase().includes(needle))) return;
    const cards = groups.get(label) ?? [];
    cards.push({ space, shortcut: SPACE_SHORTCUTS[index] });
    groups.set(label, cards);
  });
  return <div className="spaces-chooser">
    <label>Find a Space <input type="search" value={query} onChange={event => setQuery(event.currentTarget.value)} /></label>
    {!groups.size && <p role="status">No matching Spaces.</p>}
    {[...groups].map(([label, cards]) => <section aria-label={label} key={label}>
      <h3>{label}</h3>
      <div className="spaces-thumbnails">
        {cards.map(({ space, shortcut }) => <button type="button" aria-pressed={space.id === active} key={space.id} onClick={() => choose(space.id)}>
          <span className="spaces-thumbnail" aria-hidden="true" style={{ gridTemplateAreas: LAYOUTS[space.layout].areas }}>
            {areas.slice(0, space.kind === 'desktop' ? 1 : LAYOUTS[space.layout].size).map(area => <i key={area} style={{ gridArea: area }} />)}
          </span><strong>{space.name}</strong>{shortcut && <kbd aria-hidden="true">⌥{shortcut}</kbd>}
        </button>)}
      </div>
    </section>)}
  </div>;
}
