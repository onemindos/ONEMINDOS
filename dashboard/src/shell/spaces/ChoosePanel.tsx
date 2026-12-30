// SPDX-License-Identifier: Apache-2.0
import { useRef, useState, type KeyboardEvent } from 'react';
import { AppIcon, Dialog, getAppIdentity } from '@onemind/ui';
import { useBuiltinApps } from '../../apps/registry';
import { readSystemApps } from '../../data/systemApps';
import { catalogueFamilies, catalogueMatches, oneMindApps, type OneMindApp } from '../../apps/catalogue';
import { useGateway } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { useRecentAppPaths } from '../bar/recentApps';
import { useShell } from '../Shell';
import { panelPlacement, type Space } from './model';
import './choosePanel.css';

const ROW_MOVE: Readonly<Record<string, number>> = { ArrowUp: -1, ArrowDown: 1 };
const COLUMN_MOVE: Readonly<Record<string, number>> = { ArrowLeft: -1, ArrowRight: 1 };

export function ChoosePanel({ space, pick, close }: { space: Space; pick: (id: string) => void; close: () => void }) {
  const { token } = useSignedIn();
  const { view, role } = useShell();
  const gateway = useGateway(token);
  const builtins = useBuiltinApps();
  const signed = usePoll(() => readSystemApps(gateway), 0);
  const recent = useRecentAppPaths();
  const [query, setQuery] = useState('');
  const search = useRef<HTMLInputElement>(null);
  const content = useRef<HTMLDivElement>(null);
  const shownFamilies = new Set(space.slots.flatMap(slot => slot.tabs.flatMap(id => {
    const app = getAppIdentity(id);
    return app ? [app.family] : [];
  })));
  const preferred = space.place_id ? 'Family and home' : shownFamilies.size ? undefined : 'Everyday';
  const rank = new Map(recent.map((path, index) => [path, index]));
  const options = oneMindApps({
    inventory: builtins.error ? [] : builtins.data ?? [],
    systemApps: signed.error ? [] : signed.data ?? [], view, role, forPanels: true,
  })
    .filter((app): app is OneMindApp & { panelId: string } => !!app.panelId && catalogueMatches(app, query))
    .sort((a, b) => (rank.get(a.to) ?? recent.length) - (rank.get(b.to) ?? recent.length) || a.name.localeCompare(b.name));
  const suggested = query.trim() ? [] : options.filter(app => !panelPlacement(space, app.panelId) &&
    (app.family === preferred || shownFamilies.has(app.family) || rank.has(app.to))).slice(0, 6);

  const grouped = options.filter(app => !suggested.includes(app));

  function keys(event: KeyboardEvent<HTMLDivElement>) {
    const items = Array.from(content.current?.querySelectorAll<HTMLButtonElement>('[data-choose-panel]') ?? []);
    if (!items.length) return;
    const at = items.indexOf(event.target as HTMLButtonElement);
    switch (event.key) {
      case 'Enter':
        if (event.target === search.current) {
          event.preventDefault();
          items[0]?.click();
        }
        return;
    }
    const direction = ROW_MOVE[event.key] ?? (at >= 0 ? COLUMN_MOVE[event.key] : undefined);
    if (!direction) return;
    event.preventDefault();
    if (at < 0) {
      items[direction < 0 ? items.length - 1 : 0]?.focus();
    } else {
      const next = at + direction;
      if (next < 0) search.current?.focus();
      else items[Math.min(next, items.length - 1)]?.focus();
    }
  }

  const tiles = (apps: typeof options, label: string) => <ul className="choose-panel-grid" aria-label={label}>{apps.map(app => {
    const exists = !!panelPlacement(space, app.panelId);
    return <li key={app.id}>
      <button type="button" data-choose-panel onClick={() => pick(app.panelId)} aria-label={app.name}
        aria-description={exists ? 'Already in this Space. Bring the panel forward.' : undefined}>
        <AppIcon app={app} source="onemind" size={46} />
        <strong>{app.name}</strong>
        {exists && <small aria-hidden="true">In this Space</small>}
      </button>
    </li>;
  })}</ul>;
  return <Dialog open size="lg" title="Choose a panel" initialFocus={search} onClose={close}>
    <div className="choose-panel" ref={content} onKeyDown={keys}>
      <input ref={search} type="search" aria-label="Search panels" placeholder="Search panels" value={query} onChange={event => setQuery(event.currentTarget.value)} />
      {(builtins.error || signed.error) && <p role="status">Some OneMind apps could not be loaded.</p>}
      {suggested.length > 0 && <section><h3>Good for this Space</h3>{tiles(suggested, 'Good for this Space')}</section>}
      {catalogueFamilies(grouped).map(family => <section key={family.name}><h3>{family.name}</h3>{tiles(family.items, family.name)}</section>)}
      {options.length === 0 && <p role="status">{builtins.loading || signed.loading ? 'Checking available panels…' : 'No panels match your search.'}</p>}
    </div>
  </Dialog>;
}
