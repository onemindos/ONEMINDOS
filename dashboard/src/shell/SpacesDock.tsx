// SPDX-License-Identifier: Apache-2.0
import { AppIcon, ContextMenu, Dialog, Icon, getAppIdentity, type AppIconProps, type NavItem } from '@onemind/ui';
import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type MouseEvent } from 'react';
import { appScreen } from '../lib/appScreens';
import { appIdFor } from '../screens/registry';
import { useSignedIn } from '../session';
import type { DockApp } from './DesktopShell';
import { useShell } from './Shell';
import { Badge, ScreenTile } from './tiles';
import { appDockId, useDockPrefs } from './useDockPins';
import { useWindowNames } from './windowIdentity';
import { routeFor } from './wm/ScreenRoutes';
import { useBoxScreen, type BoxProgram } from './boxScreen';
import { boxProgramIcon } from './boxProgramIcon';
import { DEFAULT_PINS, dockView, move, moveBefore, pin, touch, unpin } from './dockPrefs';

export const SPACES_DOCK_ORDER = [...DEFAULT_PINS];

export type DockLink = NavItem & {
  open?: boolean; app?: AppIconProps['app']; program?: BoxProgram; selfHosted?: boolean;
};

const FIXED = ['legacy', 'apps'];
const TERMINAL_PAGE = 'terminal-page';

function screenLink(id: string, href: string): DockLink | undefined {
  const screen = routeFor(href)?.screen;
  return screen && { id, label: screen.title, icon: screen.icon, href };
}

const identityFor = (item: DockLink) =>
  item.program || item.selfHosted ? undefined : getAppIdentity(item.app?.id ?? item.id);

function DockItem({ item, current, size, onUnavailable, onActivate, hints }: {
  item: DockLink; current: string; size: number; onUnavailable: (label: string) => void;
  onActivate?: (event: MouseEvent) => void; hints?: React.AriaAttributes;
}) {
  const box = useBoxScreen();
  const id = item.app?.id ?? item.id;
  const identity = identityFor(item);
  const label = identity?.name || item.label;
  const source = item.program ? 'computer' : item.selfHosted ? 'self-hosted' : identity ? 'onemind' : undefined;
  const icon = identity || item.app
    ? <AppIcon app={{ ...item.app, id, name: label }} size={size} source={source} />
    : <ScreenTile id={item.id} icon={item.icon} size={size} />;
  const contents = <>
    {icon}
    <span className="dsk-dock-label">{label || 'Open window'}</span>
    <span className="dsk-dock-tooltip" aria-hidden="true">{label || 'Open window'}</span>
    <Badge item={item} />
  </>;
  const { program } = item;
  const currentTile = item.id === TERMINAL_PAGE ? current === 'terminal'
    : !program && item.id === current;
  const attributes = {
    className: 'dsk-dock-item',
    'data-open': item.open || undefined,
    'aria-current': currentTile ? 'page' as const : undefined,
    'aria-description': item.open ? 'Open window' : undefined,
    ...hints,
  };
  if (program) return (
    <button type="button" {...attributes} data-program={program} aria-busy={box?.opening.includes(program) || undefined}
      onClick={event => { onActivate?.(event); box?.open(program); }}>{contents}</button>
  );
  return item.href ? (
    <a href={item.href} {...attributes} onClick={onActivate}>{contents}</a>
  ) : (
    <button type="button" {...attributes} aria-haspopup={hints?.['aria-haspopup'] ?? 'dialog'}
      onClick={event => { onActivate?.(event); onUnavailable(label); }}>{contents}</button>
  );
}

const TILE_MAX = 60;
const TILE_MIN = 44;
// The dock has 8px of padding and a 1px border on each side, and two 9px dividers.
const DOCK_CHROME = 36;

export function fitSpacesDock(width: number, pinnedCount: number, openCount: number) {
  const room = width - DOCK_CHROME;
  const count = pinnedCount + openCount + 1; // Trash
  const tile = Math.min(TILE_MAX, Math.floor(room / count));
  if (tile >= TILE_MIN) return { tile, pinned: pinnedCount, open: openCount };
  // Keep Trash and a single More tile in place, with at least one open tile if room permits.
  const remaining = Math.max(0, Math.floor(room / TILE_MIN) - 2);
  const open = Math.min(openCount, Math.max(remaining - pinnedCount, remaining >= 2 ? 1 : 0));
  return { tile: TILE_MIN, pinned: Math.min(pinnedCount, remaining - open), open };
}

export function SpacesDock({ dock, running, current, canUseTrash, trashOpen, more = [], apps = [], personId }: {
  dock: DockLink[]; running: DockLink[]; current: string; canUseTrash: boolean; trashOpen: boolean;
  more?: DockLink[]; apps?: DockApp[]; personId?: string;
}) {
  const [unavailable, setUnavailable] = useState('');
  const [overflow, setOverflow] = useState(false);
  const [dragging, setDragging] = useState<string>();
  const [width, setWidth] = useState(Infinity);
  const space = useRef<HTMLDivElement>(null);
  const restoreAfterPinEdit = useRef(false);
  const { role } = useShell();
  const { mock } = useSignedIn();
  const { builtins } = useWindowNames();
  const box = useBoxScreen();
  const { prefs, update } = useDockPrefs(personId);
  const launched = box?.opened;
  useEffect(() => {
    const id = launched && boxProgramIcon(launched.program).id;
    if (id) update(current => touch(current, id));
  }, [launched, update]);

  useLayoutEffect(() => {
    const element = space.current;
    if (!element || typeof ResizeObserver === 'undefined') return;
    const measure = () => setWidth(element.getBoundingClientRect().width);
    const observer = new ResizeObserver(measure);
    measure();
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const candidates = new Map<string, DockLink>();
  function add(item: DockLink) {
    if (item.id === 'overview' || item.id === 'trash') return;
    // A part of Fabric keeps its own page and check, and the dock reflects the Fabric window.
    if (!item.app && appIdFor(item.id) !== item.id) return;
    const key = item.app && !item.program && !FIXED.includes(item.id) ? appDockId(item.app.id) : item.id;
    const previous = candidates.get(key);
    const nativeLibrary = key === 'library' && !!item.app && !item.selfHosted;
    if (!previous || (!previous.open && (item.open || nativeLibrary))) candidates.set(key, item);
    else if (key !== 'library' && item.open && item.id !== previous.id) candidates.set(item.id, item);
  }
  for (const program of box?.programs ?? []) {
    const app = boxProgramIcon(program);
    add({ id: app.id, label: app.name, icon: 'apps', href: '', program, app });
  }
  for (const item of [...dock, ...more]) {
    if (item.id === 'terminal' && candidates.has('terminal')) continue;
    if (item.id === 'home' && !item.open) {
      const home = routeFor('/home')?.screen.id === 'home' ? '/home' : item.href;
      add({ ...item, href: home });
    } else add(item);
  }
  for (const item of running) {
    if (item.id === 'terminal' && (mock || role !== 'owner')) continue;
    if (item.id === 'terminal' && candidates.get('terminal')?.program) {
      add({ ...item, id: TERMINAL_PAGE, label: 'Terminal page' });
    } else add({ ...item, selfHosted: !!item.app && !builtins.some(app => app.id === item.app?.id) });
  }
  if (!mock && role === 'owner' && !candidates.has('terminal')) {
    const terminal = screenLink('terminal', '/terminal');
    if (terminal) add(terminal);
  }
  for (const item of [screenLink('legacy', '/legacy'), screenLink('apps', '/spaces-apps')]) {
    if (item) add(item);
  }
  for (const app of builtins) {
    if (app.state === 'unavailable' || app.route !== `/apps/${app.id}` || appScreen(app.id, '')?.always) continue;
    add({ id: appDockId(app.id), label: app.name, icon: 'apps', href: app.route, app });
  }
  for (const app of apps) add({ id: appDockId(app.id), label: app.name, icon: 'apps', href: app.href, app, selfHosted: true });

  const available = [...candidates.keys()].filter(id => !FIXED.includes(id));
  const openNow = available.filter(id => candidates.get(id)?.open);
  const view = dockView(prefs, available, openNow);
  const pinned = [...FIXED.filter(id => candidates.has(id)), ...view.pinned];
  // The box only reports a successful launch. Keep the way to re-pin that program without claiming its window is open.
  const open = view.dynamic.filter(({ id, running }) => running || candidates.get(id)?.program).map(item => item.id);
  const fit = fitSpacesDock(width, pinned.length, open.length);
  const hiddenPinned = pinned.slice(fit.pinned);
  const hiddenOpen = open.slice(fit.open);
  const hiddenCount = hiddenPinned.length + hiddenOpen.length;
  const trash = { id: 'trash', label: 'Trash', href: canUseTrash ? '/files/trash' : '', icon: 'trash' as const, open: trashOpen };
  useLayoutEffect(() => {
    if (overflow && hiddenCount === 0) setOverflow(false);
  }, [overflow, hiddenCount]);
  useLayoutEffect(() => {
    if (!restoreAfterPinEdit.current) return;
    restoreAfterPinEdit.current = false;
    // The shared menu returns focus to its tile. If pinning moved or removed it, pick a surviving control.
    if (document.activeElement !== document.body) return;
    const fallback = (overflow && hiddenCount > 0 ? document.querySelector<HTMLElement>('.dsk-dock-overflow .dsk-dock-item') : null)
      ?? space.current?.querySelector<HTMLElement>('button[aria-haspopup="dialog"], .dsk-dock-item');
    fallback?.focus({ preventScroll: true });
  });

  const finishActivation = (event: MouseEvent) => {
    // Not a shortcut: a click with one of these keys held opens a new tab, so the list stays open.
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    setOverflow(false);
  };

  function entry(id: string, inOverflow = false) {
    const item = candidates.get(id)!;
    const isPinned = view.pinned.includes(id);
    const activator = inOverflow ? finishActivation : undefined;
    const pinId = item.app && !item.program ? appDockId(item.app.id) : id;
    const size = inOverflow ? 32 : fit.tile - 12;
    const unnamedApp = !item.app && /^(?:app|browser)(?::|$)/.test(item.id);
    if (FIXED.includes(id) || id === TERMINAL_PAGE || unnamedApp || id !== pinId) return (
      <li key={id}><DockItem item={item} current={current} size={size} onUnavailable={setUnavailable} onActivate={activator} /></li>
    );
    const earlier = view.pinned[0] === id;
    const later = view.pinned.at(-1) === id;
    return <ContextMenu key={id} label={`Dock options for ${identityFor(item)?.name || item.label}`} kiosk={!!box}
      actions={[
        {
          label: isPinned ? 'Remove from dock' : 'Keep in dock',
          run: () => {
            restoreAfterPinEdit.current = true;
            update(prefs => isPinned ? unpin(prefs, id) : pin(prefs, pinId));
          },
        },
        ...(isPinned ? [
          { label: 'Move earlier', unavailable: earlier ? 'Already first' : undefined, run: () => update(prefs => move(prefs, id, -1, available)) },
          { label: 'Move later', unavailable: later ? 'Already last' : undefined, run: () => update(prefs => move(prefs, id, 1, available)) },
        ] : []),
      ]}>
      {(trigger, hints) => <li {...trigger} draggable
        onDragStart={event => {
          setDragging(pinId);
          event.dataTransfer.effectAllowed = 'move';
          event.dataTransfer.setData('text/plain', pinId);
        }}
        onDragEnd={() => setDragging(undefined)}
        onDragOver={event => { if (isPinned && dragging && dragging !== id) event.preventDefault(); }}
        onDrop={event => {
          if (!isPinned || !dragging || dragging === id) return;
          event.preventDefault();
          const { left, top, width, height } = event.currentTarget.getBoundingClientRect();
          const after = inOverflow ? event.clientY > top + height / 2 : event.clientX > left + width / 2;
          const next = view.pinned.filter(pin => pin !== dragging);
          const at = next.indexOf(id);
          update(prefs => moveBefore(pin(prefs, dragging), dragging, next[at + Number(after)]));
          setDragging(undefined);
        }}>
        <DockItem item={item} current={current} size={size} onUnavailable={setUnavailable} onActivate={activator} hints={hints} />
      </li>}
    </ContextMenu>;
  }

  return <>
    <div ref={space} className="dsk-dock-space" data-box-screen={box ? '' : undefined}>
      <nav className="dsk-dock dsk-dock-spaces" aria-label="Main" style={{ '--spaces-dock-tile': `${fit.tile}px` } as CSSProperties}>
        <ul className="dsk-dock-group" aria-label="Pinned screens">
          {pinned.slice(0, fit.pinned).map(id => entry(id))}
        </ul>
        <span className="dsk-dock-sep" aria-hidden="true" />
        <ul className="dsk-dock-group" aria-label="Open apps">
          {open.slice(0, fit.open).map(id => entry(id))}
          {hiddenCount > 0 && <li>
            <button type="button" className="dsk-dock-item" aria-haspopup="dialog" aria-expanded={overflow}
              aria-label="More dock items" aria-description={`${hiddenCount} more dock items`}
              onClick={() => setOverflow(true)}>
              <span className="dsk-tile dsk-tile-more" aria-hidden="true"><Icon name="menu" size={20} /></span>
              <span className="dsk-dock-label">More</span>
              <span className="dsk-dock-tooltip" aria-hidden="true">More</span>
            </button>
          </li>}
        </ul>
        <span className="dsk-dock-sep" aria-hidden="true" />
        <DockItem item={trash} current={current} size={fit.tile - 12} onUnavailable={setUnavailable} />
      </nav>
    </div>
    <Dialog open={overflow && hiddenCount > 0} onClose={() => setOverflow(false)} title="More dock items" size="sm">
      <div className="dsk-dock-overflow">
        {hiddenPinned.length > 0 && <ul aria-label="More pinned screens">{hiddenPinned.map(id => entry(id, true))}</ul>}
        {hiddenOpen.length > 0 && <ul aria-label="More open apps">{hiddenOpen.map(id => entry(id, true))}</ul>}
      </div>
    </Dialog>
    <Dialog open={!!unavailable} onClose={() => setUnavailable('')} title={unavailable}>
      <p>{unavailable === 'Trash' ? 'This account has no personal trash.' : `${unavailable} is not connected yet.`}</p>
    </Dialog>
  </>;
}
