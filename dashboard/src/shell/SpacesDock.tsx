// SPDX-License-Identifier: Apache-2.0
import { AppIcon, Dialog, LegacyMark, type AppIconProps, type NavItem } from '@onemind/ui';
import { useEffect, useMemo, useState } from 'react';
import { appScreen } from '../lib/appScreens';
import { appIdFor } from '../screens/registry';
import { useSignedIn } from '../session';
import type { DockApp } from './DesktopShell';
import { useShell } from './Shell';
import { Badge, ScreenTile } from './tiles';
import { useWindowNames } from './windowIdentity';
import { routeFor } from './wm/ScreenRoutes';
import { OneMindDisc } from './disc/OneMindDisc';
import { useDisc } from './disc/DiscProvider';
import { PROGRAM_LABELS, useBoxScreen, type BoxProgram } from './boxScreen';
import { DEFAULT_PINS, dockView, loadDockPrefs, move, moveBefore, pin, pinnedIds, saveDockPrefs, touch, unpin, type DockPrefs } from './dockPrefs';

export const SPACES_DOCK_ORDER = [...DEFAULT_PINS];

export type DockLink = NavItem & { open?: boolean; app?: AppIconProps['app']; /** A program of the box itself, opened on the box's own screen. */ program?: BoxProgram };

function DockItem({ item, current, onUnavailable, children }: {
  item: DockLink; current: string; onUnavailable: (label: string) => void; children?: React.ReactNode;
}) {
  const box = useBoxScreen();
  const contents = <>
    {children ?? (item.app ? <AppIcon app={item.app} source="self-hosted" size={44} /> : <ScreenTile id={item.id} icon={item.icon} />)}
    <span className="dsk-dock-label">{item.label}</span>
    <Badge item={item} />
  </>;
  const { program } = item;
  if (program) return (
    <button type="button" className="dsk-dock-item" data-program={program} aria-busy={box?.opening.includes(program) || undefined} title={item.label}
      onClick={() => box?.open(program)}>{contents}</button>
  );
  return item.href ? (
    <a href={item.href} className="dsk-dock-item" data-open={item.open || undefined} aria-current={item.id === current ? 'page' : undefined} aria-label={item.label ? undefined : 'Open window'} title={item.label || undefined}>{contents}</a>
  ) : (
    <button type="button" className="dsk-dock-item" aria-haspopup="dialog" onClick={() => onUnavailable(item.label)}>{contents}</button>
  );
}

function spacesLink(id: string, label: string, icon: NavItem['icon']): DockLink {
  const href = `/${id}`;
  // TODO(spaces): The overview, Legacy and Fabric routes arrive in D3, D7 and D6.
  return { id, label, icon, href: routeFor(href) ? href : '' };
}

/** Fixed tiles beside the pins: the OneMind disc, Legacy, Apps and the Trash. They are not pinnable or movable. */
const FIXED = ['overview', 'legacy', 'apps', 'trash'];

/** An app is `app:<id>` in the dock. Notes keeps the short id that the shipped and the saved pins already use. */
const appDockId = (id: string) => (id === 'notes' ? id : `app:${id}`);
/** The dock id of an item: an app has its own, a screen is its own id. */
const dockId = (item: DockLink) => (item.app ? appDockId(item.app.id) : item.id);
/** Where the box's own programs sit in the dock. OneMind's `browser` screen is another thing: a Market browser's window. */
const PROGRAM_TILES: Partial<Record<BoxProgram, string>> = { browser: 'box-browser', terminal: 'terminal' };
/** OneMind's own Terminal page, while it is open where the tile `terminal` is the box's program. No place to remember. */
const TERMINAL_PAGE = 'terminal-page';
/** The window of an app whose name is not known (yet, or because the box does not have it). That is no place to remember. */
const isUnnamedApp = (id: string, item?: DockLink) => id.startsWith('app:') && !item?.app;

interface MenuState { id: string; x: number; y: number }

function DockMenu({ menu, label, pinned, first, last, onClose, onPin, onMove }: {
  menu: MenuState; label: string; pinned: boolean; first: boolean; last: boolean;
  onClose: () => void; onPin: () => void; onMove: (by: -1 | 1) => void;
}) {
  useEffect(() => {
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    const away = (e: PointerEvent) => { if (!(e.target as HTMLElement).closest('.dsk-dock-menu')) onClose(); };
    window.addEventListener('keydown', key);
    document.addEventListener('pointerdown', away);
    return () => { window.removeEventListener('keydown', key); document.removeEventListener('pointerdown', away); };
  }, [onClose]);
  const run = (action: () => void) => () => { action(); onClose(); };
  return <div className="dsk-dock-menu" role="menu" aria-label={`Dock options for ${label}`} style={{ left: menu.x, bottom: `calc(100vh - ${menu.y}px + 8px)` }}>
    <button type="button" role="menuitem" autoFocus onClick={run(onPin)}>{pinned ? 'Remove from dock' : 'Keep in dock'}</button>
    {pinned && <button type="button" role="menuitem" disabled={first} onClick={run(() => onMove(-1))}>Move earlier</button>}
    {pinned && <button type="button" role="menuitem" disabled={last} onClick={run(() => onMove(1))}>Move later</button>}
  </div>;
}

export function SpacesDock({ dock, running, current, canUseTrash, more = [], apps = [], personId }: {
  dock: DockLink[]; running: DockLink[]; current: string; waiting?: number; canUseTrash: boolean;
  /** Screens that are not in the shipped dock: they can be pinned too. */
  more?: DockLink[];
  /** Installed apps: they can be pinned too. */
  apps?: DockApp[];
  /** Whose dock this is; the pins and recents are remembered per person. */
  personId?: string;
}) {
  const [unavailable, setUnavailable] = useState('');
  const spacesAvailable = !!routeFor('/spaces');
  const disc = useDisc();
  const { role } = useShell();
  const { mock } = useSignedIn();
  const { builtins } = useWindowNames();
  const box = useBoxScreen();
  const programs = box?.programs;
  const terminal = !mock && role === 'owner' ? routeFor('/terminal')?.screen : undefined;
  // No number on the OneMind tile: the ring says what kind of moment it is (Approvals keeps the count).
  const overview = spacesLink('overview', 'OneMind', 'home');
  if (spacesAvailable) overview.href = '/spaces?show=overview';
  const legacy = { ...spacesLink('legacy', 'Legacy', 'agent'), open: running.some(item => item.id === 'legacy') };
  // The Apps tile (Alt A) sits right after Legacy: browse every app, the other door beside the OneMind bar.
  const appsTile = { ...spacesLink('apps', 'Apps', 'apps'), href: routeFor('/spaces-apps') ? '/spaces-apps' : '', open: running.some(item => item.id === 'apps') };

  // Everything that can sit in the dock, by dock id.
  const candidates = useMemo(() => {
    const out = new Map<string, DockLink>();
    const add = (item: DockLink) => {
      if (FIXED.includes(item.id) && !item.app) return;
      let next = item;
      if (item.id === 'home' && spacesAvailable) next = { ...item, href: '/spaces?show=home' };
      else if (item.id === 'map') next = { ...item, label: 'OneMap' };
      const id = dockId(next);
      // Library uses one tile for both tabs. While closed, prefer the native books when the hub offers them.
      if (appIdFor(id) === 'library') {
        const previous = out.get('library');
        if (!previous || next.open || (next.app && !previous.open)) out.set('library', { ...next, id: 'library' });
        return;
      }
      // Two windows on one app (its page and its manage page): the second keeps its window's id, so both have a tile.
      const key = out.has(id) ? next.id : id;
      if (!out.has(key)) out.set(key, next);
    };
    // First, so on the box's own screen Terminal is the box's terminal; everywhere else it is the page below.
    for (const program of programs ?? []) {
      const id = PROGRAM_TILES[program];
      if (id) add({ id, label: PROGRAM_LABELS[program], icon: 'apps', href: '', program });
    }
    for (const id of SPACES_DOCK_ORDER) {
      if (id === 'fabric') add(dock.find(item => item.id === id) ?? spacesLink('fabric', 'Fabric', 'hub'));
      else { const item = dock.find(entry => entry.id === id); if (item) add(item); }
    }
    dock.forEach(add);
    more.forEach(add);
    if (terminal && !out.has('terminal')) {
      add({ id: terminal.id, label: terminal.title, icon: terminal.icon, href: terminal.path,
        open: running.some(item => item.id === terminal.id) });
    }
    running.filter(item => !['legacy', 'overview', 'fabric', 'apps', 'terminal'].includes(item.id))
      .forEach(item => add({ ...item, open: true }));
    // At the box Terminal is the box's program, so an open Terminal page (a shell may run in it) needs its own tile.
    const page = out.get('terminal')?.program ? running.find(item => item.id === 'terminal') : undefined;
    if (page) out.set(TERMINAL_PAGE, { ...page, label: 'Terminal page', open: true });
    // The apps OneMind draws itself, so a pin or a recent place outlives the window. Those with a screen of their own are above.
    for (const app of builtins) {
      if (app.state === 'unavailable' || app.route !== `/apps/${app.id}` || appScreen(app.id, '')?.always) continue;
      add({ id: appDockId(app.id), label: app.name, icon: 'apps', href: app.route, app });
    }
    for (const app of apps) add({ id: appDockId(app.id), label: app.name, icon: 'apps', href: app.href, app });
    return out;
  }, [dock, more, running, apps, spacesAvailable, builtins, terminal, programs]);

  const [prefs, setPrefs] = useState<DockPrefs>(() => loadDockPrefs(personId));
  const [loadedFor, setLoadedFor] = useState(personId);
  if (loadedFor !== personId) { setLoadedFor(personId); setPrefs(loadDockPrefs(personId)); }
  const change = (next: (p: DockPrefs) => DockPrefs) => setPrefs(p => { const n = next(p); if (n !== p) saveDockPrefs(personId, n); return n; });

  const available = [...candidates.keys()];
  const openNow = [...candidates].filter(([, item]) => item.open).map(([id]) => id);
  // What the person opened shows up as recent (screens by route, apps and windows by running state).
  const seen = `${current}|${openNow.join(',')}`;
  useEffect(() => {
    change(p => [current, ...openNow].reduce((acc, id) => (!isUnnamedApp(id, candidates.get(id)) && id !== TERMINAL_PAGE && candidates.has(id) ? touch(acc, id) : acc), p));
    // eslint-disable-next-line react-hooks/exhaustive-deps -- runs when the route or the set of open windows changes
  }, [seen]);

  // A program opened from the Apps list shows up as recent too: that is how a removed Browser gets back into the dock.
  const opened = box?.opened;
  useEffect(() => {
    const id = opened && PROGRAM_TILES[opened.program];
    if (id) change(p => touch(p, id));
    // eslint-disable-next-line react-hooks/exhaustive-deps -- runs once per opened program
  }, [opened]);

  const view = dockView(prefs, available, openNow);
  const pinnedNow = pinnedIds(prefs).filter(id => candidates.has(id));
  const [menu, setMenu] = useState<MenuState | undefined>();
  const [dragging, setDragging] = useState<string | undefined>();
  const menuLabel = menu ? candidates.get(menu.id)?.label ?? '' : '';

  const entry = (id: string, dynamic: boolean) => {
    const item = candidates.get(id)!;
    return <li key={id} data-dynamic={dynamic || undefined} draggable onContextMenu={e => { e.preventDefault(); setMenu({ id, x: e.clientX, y: e.clientY }); }}
      onDragStart={e => { setDragging(id); e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', id); }}
      onDragEnd={() => setDragging(undefined)}
      onDragOver={e => { if (dragging && dragging !== id) e.preventDefault(); }}
      onDrop={e => {
        e.preventDefault();
        if (!dragging || dragging === id || dynamic) return;
        const from = dragging;
        setDragging(undefined);
        change(p => moveBefore(pin(p, from), from, id));
      }}>
      <DockItem item={item} current={current} onUnavailable={setUnavailable} />
    </li>;
  };

  return <>
    <nav className="dsk-dock dsk-dock-spaces" aria-label="Main" data-box-screen={box ? '' : undefined}>
      <DockItem item={overview} current={current} onUnavailable={setUnavailable}>
        {disc
          ? <OneMindDisc state={disc} size={52}><img src="/brand/favicon-64.png" alt="" width={28} height={28} /></OneMindDisc>
          : <span className="dsk-tile dsk-tile-mark" aria-hidden="true"><img src="/brand/favicon-64.png" alt="" width={30} height={30} /></span>}
      </DockItem>
      <DockItem item={legacy} current={current} onUnavailable={setUnavailable}>
        <span className="dsk-tile dsk-tile-mark" aria-hidden="true"><LegacyMark size={42} /></span>
      </DockItem>
      <DockItem item={appsTile} current={current} onUnavailable={setUnavailable} />
      <span className="dsk-dock-sep" aria-hidden="true" />
      <ul className="dsk-dock-group" aria-label="Pinned screens">
        {view.pinned.map(id => entry(id, false))}
      </ul>
      <span className="dsk-dock-sep" aria-hidden="true" />
      {view.dynamic.length > 0 && <>
        <ul className="dsk-dock-group" aria-label="Running and recent">
          {view.dynamic.map(({ id }) => entry(id, true))}
        </ul>
        <span className="dsk-dock-sep" aria-hidden="true" />
      </>}
      <DockItem item={{ id: 'trash', label: 'Trash', href: canUseTrash ? '/files/trash' : '', icon: 'trash' }} current={current} onUnavailable={setUnavailable} />
    </nav>
    {menu && <DockMenu menu={menu} label={menuLabel} pinned={pinnedNow.includes(menu.id)}
      first={pinnedNow[0] === menu.id} last={pinnedNow.at(-1) === menu.id} onClose={() => setMenu(undefined)}
      onPin={() => change(p => (pinnedNow.includes(menu.id) ? unpin(p, menu.id) : pin(p, menu.id)))}
      onMove={by => change(p => move(p, menu.id, by, available))} />}
    <Dialog open={!!unavailable} onClose={() => setUnavailable('')} title={unavailable}>
      <p>{unavailable === 'Trash' ? 'This account has no personal trash.' : `${unavailable} is not connected yet.`}</p>
    </Dialog>
  </>;
}
