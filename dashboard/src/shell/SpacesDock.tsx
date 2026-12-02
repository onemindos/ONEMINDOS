// SPDX-License-Identifier: Apache-2.0
import { AppIcon, Dialog, LegacyMark, type NavItem } from '@onemind/ui';
import { useState } from 'react';
import type { DockApp } from './DesktopShell';
import { Badge, ScreenTile } from './tiles';
import { routeFor } from './wm/ScreenRoutes';
import { OneMindDisc } from './disc/OneMindDisc';
import { useDisc } from './disc/DiscProvider';

export const SPACES_DOCK_ORDER = ['home', 'map', 'approvals', 'files', 'market', 'backups', 'machines', 'fabric'];

type DockLink = NavItem & { open?: boolean; app?: DockApp };

function DockItem({ item, current, onUnavailable, children }: {
  item: DockLink; current: string; onUnavailable: (label: string) => void; children?: React.ReactNode;
}) {
  const contents = <>
    {children ?? (item.app ? <AppIcon app={item.app} size={44} /> : <ScreenTile id={item.id} icon={item.icon} />)}
    <span className="dsk-dock-label">{item.label}</span>
    <Badge item={item} />
  </>;
  return item.href ? (
    <a href={item.href} className="dsk-dock-item" data-open={item.open || undefined} aria-current={item.id === current ? 'page' : undefined} title={item.label}>{contents}</a>
  ) : (
    <button type="button" className="dsk-dock-item" aria-haspopup="dialog" onClick={() => onUnavailable(item.label)}>{contents}</button>
  );
}

function previewLink(id: string, label: string, icon: NavItem['icon']): DockLink {
  const href = `/${id}`;
  // TODO(spaces): The overview, Legacy and Fabric routes arrive in D3, D7 and D6.
  return { id, label, icon, href: routeFor(href) ? href : '' };
}

export function SpacesDock({ dock, running, current, canUseTrash }: {
  dock: DockLink[]; running: DockLink[]; current: string; waiting?: number; canUseTrash: boolean;
}) {
  const [unavailable, setUnavailable] = useState('');
  const spacesAvailable = !!routeFor('/spaces');
  const disc = useDisc();
  // No number on the OneMind tile: the ring says what kind of moment it is (Approvals keeps the count).
  const overview = previewLink('overview', 'OneMind', 'home');
  if (spacesAvailable) overview.href = '/spaces?show=overview';
  const legacy = { ...previewLink('legacy', 'Legacy', 'agent'), open: running.some(item => item.id === 'legacy') };
  // The Apps tile (Alt A) sits right after Legacy: browse every app, the other door beside the OneMind bar.
  const apps = { ...previewLink('apps', 'Apps', 'apps'), href: routeFor('/spaces-apps') ? '/spaces-apps' : '', open: running.some(item => item.id === 'apps') };
  const extras = running.filter(item => !['legacy', 'overview', 'fabric', 'apps'].includes(item.id));
  const places = SPACES_DOCK_ORDER.flatMap(id => {
    if (id === 'fabric') return [dock.find(item => item.id === id) ?? previewLink('fabric', 'Fabric', 'hub')];
    const item = dock.find(entry => entry.id === id);
    if (!item) return [];
    if (id === 'home' && spacesAvailable) return [{ ...item, href: '/spaces?show=home' }];
    return [{ ...item, label: id === 'map' ? 'OneMap' : item.label }];
  });
  return <>
    <nav className="dsk-dock dsk-dock-spaces" aria-label="Main">
      <DockItem item={overview} current={current} onUnavailable={setUnavailable}>
        {disc
          ? <OneMindDisc state={disc} size={52}><img src="/brand/favicon-64.png" alt="" width={28} height={28} /></OneMindDisc>
          : <span className="dsk-tile dsk-tile-mark" aria-hidden="true"><img src="/brand/favicon-64.png" alt="" width={30} height={30} /></span>}
      </DockItem>
      <DockItem item={legacy} current={current} onUnavailable={setUnavailable}>
        <span className="dsk-tile dsk-tile-mark" aria-hidden="true"><LegacyMark size={42} /></span>
      </DockItem>
      <DockItem item={apps} current={current} onUnavailable={setUnavailable} />
      <span className="dsk-dock-sep" aria-hidden="true" />
      <ul className="dsk-dock-group" aria-label="Pinned screens">
        {places.map(item => <li key={item.id}><DockItem item={item} current={current} onUnavailable={setUnavailable} /></li>)}
      </ul>
      <span className="dsk-dock-sep" aria-hidden="true" />
      {extras.length > 0 && <>
        <ul className="dsk-dock-group" aria-label="Running apps">
          {extras.map(item => <li key={item.id}><DockItem item={item} current={current} onUnavailable={setUnavailable} /></li>)}
        </ul>
        <span className="dsk-dock-sep" aria-hidden="true" />
      </>}
      <DockItem item={{ id: 'trash', label: 'Trash', href: canUseTrash ? '/files/trash' : '', icon: 'trash' }} current={current} onUnavailable={setUnavailable} />
    </nav>
    <Dialog open={!!unavailable} onClose={() => setUnavailable('')} title={unavailable}>
      <p>{unavailable === 'Trash' ? 'This account has no personal trash.' : `${unavailable} is not connected yet.`}</p>
    </Dialog>
  </>;
}
