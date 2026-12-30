// SPDX-License-Identifier: Apache-2.0
// The desktop frame (D-016): no sidebar. "/" is the wallpaper desktop (Home); every other screen
// opens as a window over the wallpaper, with a back button for nested pages, a close button and
// Esc back to the desktop. A slim menu bar carries the OneMind mark, the hub clock and state,
// search, the bell and the person menu, plus the Atlas status strip: fresh/stale/offline machine counts and the
// needs-you chip (StatusStrip.tsx). The dock (dock.ts) starts with the OneMind logo tile, which opens the launcher
// (Launchpad.tsx, or Ctrl/⌘ + /), then the pinned places, running windows, pinned apps and the optional run bar.
// Pattern studied in umbrelOS 2.0.1 (PolyForm NC: no code, asset or text copied;
// docs/learning/umbrelos-2-teardown.md). OneMind's own look (founder picks 2026-11-21): today's logo, Atlas's
// muted tiles, status first, approvals one click away.
// Links are plain anchors: Shell's click handler routes them without a page reload.
import { lazy, Suspense, useEffect, useId, useMemo, useRef, useState, type ReactNode } from 'react';
import { useLocation, useNavigate } from 'react-router';
import { flushSync } from 'react-dom';
import { asksBeforeClose } from './wm/beforeClose';
import { WindowFrame } from './wm/WindowFrame';
import { useWindows } from './wm/useWindows';
import { WORKSPACES, onWorkspace, position, snap, toggleMax } from './wm/store';
import { LAYOUT_LABELS, nextLayout } from './wm/tiling';
import { useKeymap } from './keys/useKeymap';
import { ShortcutSheet } from './keys/ShortcutSheet';
import { routeFor, ScreenRoutes } from './wm/ScreenRoutes';
import './wm/wm.css';
import { APPEARANCE_WALLPAPERS, APPEARANCE_WALLPAPER_IDS, AppIcon, BrandMark, Button, Dialog, Icon, WallpaperSurface, useOptionalCustomize, wallpaperBackground, wallpaperMinDim, type NavItem, type PaletteCommand } from '@onemind/ui';
import { Launchpad } from './Launchpad';
import { EdgeSwipes } from './keys/EdgeSwipes';
import { GESTURE_TARGETS, type GestureCommand } from './keys/gestures';
import type { LauncherMachine } from './launcher';
import { dockOrder, dockSplit } from './dock';
import { orderDock } from './dockOrder';
import { DockApps } from './DockApps';
import { SpacesDock, SPACES_DOCK_ORDER, type DockLink } from './SpacesDock';
import { useSpacesDesktop } from './spacesDesktop';
import { DiscProvider } from './disc/DiscProvider';
import { Ambient } from './ambient/Ambient';
import { ambientEnabled } from './ambient/ambientRules';
import { csrfToken } from '../lib/browserSession';
import { askSeatBeforeSignOut, inKiosk, isWaybarSignOut, onManagedDesktop } from './lock/state';
import { RunBar, type WaitingRequest } from './RunBar';
import { FleetCountsView, NeedsYouChip, type FleetCounts } from './StatusStrip';
import { overlayOpen } from './overlay';
import { Badge, ScreenTile } from './tiles';
export { dockSplit } from './dock';
import { formatDate } from '../i18n';
import './desktop.css';
import './spacesDock.css';
import './space-panel-style.css';
import { useWindowNames, WindowNamesProvider } from './windowIdentity';
import { trackBarHeight } from './trackBarHeight';
import { SpacesController, useSpacesController } from './spaces/SpacesController';
import { addPanel, editSpace, standalonePanelScreen } from './spaces/model';
import { ModeChip, ModeEffects } from './modes/ModeControls';
import { NeedsYouProvider } from './NeedsYou';
import { PreviewMenuBar, type BarFacts } from './PreviewMenuBar';
import { BarProvider } from './bar/barItem';
import { useRecentApps } from './bar/recentApps';
import { BoxScreenProvider, useBoxScreen, useScreenProgramCount } from './boxScreen';
import { AskBar } from './ask/AskBar';
import { StopNotice } from './stop/StopControls';

const SpacesWorkspace = lazy(() => import('./spaces/SpacesWorkspace').then(module => ({ default: module.SpacesWorkspace })));

export interface DockApp {
  id: string;
  name: string;
  icon?: string | null;
  category?: string | null;
  href: string;
}

export interface DesktopPerson {
  id: string;
  role: string;
}

export interface DesktopShellProps {
  boxName: string;
  /** Hub connection state (a FreshnessPill). */
  status?: ReactNode;
  /** The notification bell. */
  bell?: ReactNode;
  /** Given on the Spaces desktop: its menu bar, and what the bar shows. */
  menuBar?: BarFacts;
  controlCentre?: ReactNode;
  canStop?: boolean;
  nav: NavItem[];
  /** Nav id of the current route ('home' = the desktop). */
  current: string;
  /** Apps pinned on Home, in the dock after the screens. */
  pinned?: DockApp[];
  /** Installed apps, listed in the launcher. */
  apps?: DockApp[];
  /** Machine counts by state for the strip; undefined until GET /v1/nodes answers (nothing is drawn). */
  fleet?: FleetCounts;
  /** Requests awaiting a decision, for the needs-you chip; undefined until GET /v1/actions answers. */
  waiting?: number;
  canUseTrash?: boolean;
  /** Machines for the launcher (empty when this person cannot see Nodes). */
  machines?: LauncherMachine[];
  /** The palette's commands, for the launcher's command lines and the run bar. */
  commands?: PaletteCommand[];
  /** Run a palette command: open its screen or file its reviewed request. */
  onRunCommand?: (c: PaletteCommand, heard?: string) => void;
  /** Open an in-app link (the run bar's "already waiting" request). */
  onOpen?: (href: string) => void;
  /** The run bar in the dock (Settings > Appearance; off by default). */
  runBar?: boolean;
  /** Requests already waiting, so the run bar opens one instead of filing it twice. */
  waitingRequests?: WaitingRequest[];
  /** Hub clock (ms) and time zone, for the menu-bar clock. */
  now: number;
  timeZone: string;
  /** The menu-bar weather item; it reads its own data, so it must be mounted only here. */
  weatherItem?: ReactNode;
  person?: DesktopPerson;
  /** The greeted first name, when known: its initial fills the avatar while the account is still loading. */
  displayName?: string;
  demo?: boolean;
  onSearch: () => void;
  askOpen?: boolean;
  onAskClose?: () => void;
  onConsoleView: () => void;
  onSignOut: () => void;
  onLock?: () => void;
  /** Locks and starts at the sign-in for somebody else. */
  onSwitchPerson?: () => void;
  children: ReactNode;
}

/** Short screens (a few facts and one action) open in a narrow window instead of a wide, mostly empty one. */
export const COMPACT_WINDOWS: ReadonlySet<string> = new Set(['storage', 'backups']);

/** A path one level up inside the same screen ("/market/x" → "/market"), or null at the top. */
export function parentPath(pathname: string): string | null {
  const parts = pathname.split('/').filter(Boolean);
  return parts.length > 1 ? `/${parts.slice(0, -1).join('/')}` : null;
}

function Clock({ now, timeZone }: { now: number; timeZone: string }) {
  const d = new Date(now);
  const day = formatDate(d, { weekday: 'short', month: 'short', day: 'numeric', timeZone });
  const time = formatDate(d, { hour: 'numeric', minute: '2-digit', timeZone });
  return (
    <time className="dsk-clock" dateTime={d.toISOString()} title="Hub time">
      <span className="dsk-clock-day">{day}</span> {time}
    </time>
  );
}

/** The name's initial when a name is known, else the account id's, else "?". */
export function avatarInitial(displayName?: string, id?: string): string {
  return (Array.from((displayName ?? '').trim()[0] ? displayName!.trim() : (id ?? '').trim())[0] ?? '?').toUpperCase();
}

/** `usageHref`: on a phone the Live usage icon leaves the menu bar (it no longer fits) and lives here instead. */
function PersonMenu({ person, displayName, demo, onConsoleView, onSignOut, onLock, usageHref }: Pick<DesktopShellProps, 'person' | 'displayName' | 'demo' | 'onSignOut' | 'onLock'> & { onConsoleView?: () => void; usageHref?: string }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const menuId = useId();
  useEffect(() => {
    if (!open) return;
    const close = (e: Event) => {
      if (e instanceof KeyboardEvent ? e.key === 'Escape' : !ref.current?.contains(e.target as Node)) {
        if (e instanceof KeyboardEvent) e.preventDefault();
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', close);
    document.addEventListener('keydown', close);
    return () => {
      document.removeEventListener('mousedown', close);
      document.removeEventListener('keydown', close);
    };
  }, [open]);
  const initial = avatarInitial(displayName, person?.id);
  return (
    <div className="dsk-person" ref={ref}>
      <button type="button" className="dsk-avatar" aria-expanded={open} aria-controls={menuId} onClick={() => setOpen((o) => !o)}>
        <span aria-hidden="true">{initial}</span>
        <span className="om-visually-hidden">{person ? `Account: ${person.id}` : 'Account'}</span>
      </button>
      {open && (
        <div id={menuId} className="dsk-menu" role="group" aria-label="Account">
          {person && (
            <div className="dsk-menu-who">
              <span className="dsk-avatar dsk-avatar-lg" aria-hidden="true">
                {initial}
              </span>
              <span>
                <strong>{person.id}</strong>
                <span className="om-hint">{person.role}</span>
              </span>
            </div>
          )}
          {demo && <p className="dsk-menu-demo">Demo data</p>}
          <a className="dsk-menu-item" href="/settings" onClick={() => setOpen(false)}>
            <Icon name="settings" size={16} /> Settings
          </a>
          {usageHref && (
            <a className="dsk-menu-item dsk-phone-only" href={usageHref} onClick={() => setOpen(false)}>
              <Icon name="gauge" size={16} /> Live usage
            </a>
          )}
          {onConsoleView && <button
            type="button"
            className="dsk-menu-item"
            onClick={() => {
              setOpen(false);
              onConsoleView();
            }}
          >
            <Icon name="menu" size={16} /> Console view
          </button>}
          {onLock && <button type="button" className="dsk-menu-item" onClick={onLock}>Lock now</button>}
          <button type="button" className="dsk-menu-item dsk-menu-danger" onClick={onSignOut}>
            <Icon name="lock" size={16} /> Sign out
          </button>
        </div>
      )}
    </div>
  );
}

export function DesktopShell(props: DesktopShellProps) {
  // Only the Spaces desktop shows what the box's own screen has, so only it asks.
  const content = <DesktopShellContent {...props} />;
  const live = !props.demo && (props.menuBar || inKiosk());
  return <SpacesController><WindowNamesProvider><BarProvider>
    {live ? <NeedsYouProvider><BoxScreenProvider>{content}</BoxScreenProvider></NeedsYouProvider> : content}
  </BarProvider></WindowNamesProvider></SpacesController>;
}

function SpaceWallpaper({ choice }: { choice: string | undefined }) {
  const wallpaper = APPEARANCE_WALLPAPER_IDS.find(id => id === choice);
  if (!wallpaper) return null;
  const background = (theme: 'light' | 'dark') => {
    const dim = wallpaperMinDim(APPEARANCE_WALLPAPERS[wallpaper].colors[theme], theme);
    const veil = `color-mix(in srgb, var(--om-color-bg) ${dim * 100}%, transparent)`;
    return `linear-gradient(${veil}, ${veil}), ${wallpaperBackground(wallpaper, theme)}`;
  };
  return <WallpaperSurface className="dsk-space-wallpaper" layers={[background('light'), background('dark')]} />;
}

function DesktopShellContent(props: DesktopShellProps) {
  const { boxName, status, bell, nav: screens, current, now, timeZone, person, displayName, demo, onSearch, onConsoleView, onSignOut, onLock, children } = props;
  // By its name Home is a window, from the dock and the launcher as from the Apps window and the menu; "/" is the desktop
  // behind it. The demo has no box that keeps a person's Home, so there Home stays the desktop.
  const nav = useMemo(() => demo ? screens : screens.map(item => item.id === 'home' ? { ...item, href: '/home' } : item), [demo, screens]);
  const box = useBoxScreen();
  const hasNativeBar = !demo && (onManagedDesktop() || (inKiosk() && !!box?.programs.length));
  const [nativeMenuOpen, setNativeMenuOpen] = useState(false);
  const nativeMenuTrigger = useRef<HTMLButtonElement>(null);
  const atBox = Boolean(box);
  const readProgramCount = useScreenProgramCount();
  const [signOutCount, setSignOutCount] = useState<number | 'unknown' | null>(null);
  const askingToSignOut = useRef(false);
  const waybarSignOutCsrf = useRef<string | undefined>(undefined);
  const active = useRef(false);
  useEffect(() => {
    active.current = true;
    return () => { active.current = false; };
  }, []);
  const askToSignOut = async (alwaysConfirm = false) => {
    if (askingToSignOut.current) return;
    const csrf = alwaysConfirm ? csrfToken() : undefined;
    if (csrf === '') return;
    waybarSignOutCsrf.current = csrf;
    askingToSignOut.current = true;
    if (!atBox) {
      onSignOut();
      return;
    }
    // Asked together, so the sign-out that needs no question is not later for it.
    const seat = alwaysConfirm ? undefined : askSeatBeforeSignOut();
    const count = await readProgramCount();
    if (csrf !== undefined && csrfToken() !== csrf) {
      askingToSignOut.current = false;
      return;
    }
    // Only a clear 0 leaves without a question: no answer may be a program with unsaved work.
    if (count === 0 && !alwaysConfirm) {
      await seat;
      onSignOut(); // also when this page has gone meanwhile: the person asked for it
    } else if (active.current) setSignOutCount(count ?? 'unknown');
  };
  /** The dialog's own button. It asks the hub now: the answer from when the dialog opened may be too old. The dialog is
   *  gone and `askingToSignOut` stays set, so a second press while this waits does nothing. */
  const confirmSignOut = async () => {
    setSignOutCount(null);
    const csrf = waybarSignOutCsrf.current;
    if (csrf === undefined || csrfToken() === csrf) {
      await askSeatBeforeSignOut();
      if (csrf === undefined || csrfToken() === csrf) return onSignOut();
    }
    askingToSignOut.current = false;
  };
  const cancelSignOut = () => {
    askingToSignOut.current = false;
    setSignOutCount(null);
  };
  const { fleet, waiting, machines = [], commands = [], onRunCommand, onOpen, runBar = false, waitingRequests = [] } = props;
  const location = useLocation();
  const navigate = useNavigate();
  const { enabled: spacesOn } = useSpacesDesktop();
  const atHome = location.pathname === '/' || (spacesOn && current === 'spaces');
  const { doc: spacesDoc, update: updateSpaces } = useSpacesController();
  const activeSpace = spacesOn ? spacesDoc?.spaces.find(space => space.id === spacesDoc?.active_space_id) : undefined;
  // On a plain desktop no page is open, so the dock does not mark Home.
  const plainDesktop = atHome && activeSpace?.kind === 'desktop' && activeSpace.id !== 'home';
  const { identify, marketRefused } = useWindowNames();
  const { pinned = [], apps = [] } = marketRefused ? {} : props;
  const wm = useWindows();
  const place = current === 'spaces' ? undefined : routeFor(location.pathname);
  const managed = !!place;
  /** Its window, for the dock: two apps that share a page are two tiles. */
  const currentWindow = place?.window ?? current;
  // Home loads once the person has been on the desktop: a deep link opens just its window over the
  // wallpaper, and a phone (every window full screen) never pays for a Home nobody can see.
  const [desktopSeen, setDesktopSeen] = useState(atHome);
  if (atHome && !desktopSeen) setDesktopSeen(true);
  function closeWindow(id: string) {
    if (asksBeforeClose(id, () => closeWindow(id))) return;
    // Compared, not put into a selector: the id holds what the address says, a quote too.
    const frame = [...rootRef.current?.querySelectorAll<HTMLElement>('[data-window-id]') ?? []].find(node => node.dataset.windowId === id);
    if (document.startViewTransition && frame && window.matchMedia?.('(prefers-reduced-motion: no-preference)').matches) {
      frame.style.viewTransitionName = 'wm-dismiss';
      document.startViewTransition(() => flushSync(() => wm.dismiss(id)));
    } else wm.dismiss(id);
  }
  const rootRef = useRef<HTMLDivElement>(null);
  const barRef = useRef<HTMLDivElement>(null);
  const [menuSlot, setMenuSlot] = useState<HTMLElement | null>(null);
  const [messageSlot, setMessageSlot] = useState<HTMLElement | null>(null);
  const [launchpad, setLaunchpad] = useState(false);
  const dockPreference = useOptionalCustomize()?.prefs.dockOrder;
  const { dock, more } = useMemo(() => dockSplit(nav, spacesOn ? SPACES_DOCK_ORDER : orderDock(dockOrder(), dockPreference)), [nav, dockPreference, spacesOn]);
  const workspaceWindows = onWorkspace(wm.windows, wm.workspace);
  const openExtras = workspaceWindows.filter(w => !dock.some(item => item.id === w.id)).map(w => {
    const { title, icon, app } = identify(w.path);
    return { id: w.id, label: title, icon, href: w.path, app };
  });
  const moreBadge = more.reduce((s, n) => s + (n.badge ?? 0), 0);
  const isTrash = (path: string) => path.split(/[?#]/, 1)[0] === '/files/trash';
  function withDockWindow(item: NavItem) {
    const win = workspaceWindows.find(w => w.id === item.id && !isTrash(w.path));
    return { ...item, open: !!win, href: win?.path ?? item.href };
  }
  const runBarOn = !spacesOn && runBar && !!onRunCommand;
  const runRef = useRef<HTMLInputElement>(null);
  const front = wm.windows.find(item => item.id === wm.active);
  const recent = useRecentApps(front?.path, identify);
  const showing = onWorkspace(wm.windows, wm.workspace).filter(item => !item.minimised);
  /** A window becomes a panel of the Space it stands in, where that Space is made of panels. */
  const makePanel = (id: string) => activeSpace?.kind === 'panels' && activeSpace.id !== 'overview' && standalonePanelScreen(id) && id !== 'spaces' ? () => {
    const next = addPanel(activeSpace, id);
    if (!next) return;
    updateSpaces(doc => editSpace(doc, next));
    wm.dismiss(id);
    void navigate('/');
  } : undefined;
  function showDesktop() {
    wm.update(wm.windows.map(item => showing.includes(item) ? { ...item, minimised: true } : item));
    void navigate('/');
  }
  const consoleView = wm.narrow ? onConsoleView : undefined;
  const account = <PersonMenu person={person} displayName={displayName} demo={demo} onConsoleView={consoleView} onSignOut={() => void askToSignOut()} onLock={onLock} usageHref={nav.some((n) => n.id === 'usage') ? '/usage' : undefined} />;

  // The window starts under the menu bar, which can wrap on phones: track its height.
  useEffect(() => {
    const bar = barRef.current;
    const root = rootRef.current;
    if (!bar || !root) return;
    return trackBarHeight(bar, root, '--dsk-bar-real');
  }, []);

  // Every touch gesture is an entry of shell/keys/gestures.ts: it opens a screen, never approves.
  const gesture = (command: GestureCommand) => {
    if (command === 'launchpad') setLaunchpad((o) => !o);
    else navigate(GESTURE_TARGETS[command].path!);
  };
  // `onemind-desktop open launchpad` (lisgd, outside the browser) reaches an open dashboard as ?open=launchpad.
  const openParam = new URLSearchParams(location.search).get('open');
  useEffect(() => {
    if (openParam !== 'launchpad') return;
    setLaunchpad(true);
    const next = new URLSearchParams(location.search);
    next.delete('open');
    navigate({ pathname: location.pathname, search: [...next].length ? `?${next}` : '' }, { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- runs once per ?open= value
  }, [openParam]);

  useEffect(() => {
    if (openParam !== 'sign-out' || !atBox) return;
    void askToSignOut(isWaybarSignOut(location.pathname, location.search));
    const next = new URLSearchParams(location.search);
    next.delete('open');
    navigate({ pathname: location.pathname, search: [...next].length ? `?${next}` : '' }, { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- the consumed URL action must run once
  }, [openParam, atBox]);

  // Every shortcut is an entry of shell/keys/keymap.ts; the palette (Ctrl/⌘ K) is bound in Shell.
  const [sheet, setSheet] = useState(false);
  const busy = () => launchpad || sheet || overlayOpen();
  useKeymap({
    launchpad: () => setLaunchpad((o) => !o),
    apps: () => {
      if (!spacesOn || !routeFor('/spaces-apps') || busy()) return false;
      void navigate('/spaces-apps');
    },
    'run-bar': () => (runBarOn && runRef.current ? runRef.current.focus() : false),
    close: () => (wm.active && !busy() ? closeWindow(wm.active) : false),
    shortcuts: () => (busy() ? false : setSheet(true)),
    'cycle-next': () => wm.cycle(1),
    'cycle-previous': () => wm.cycle(-1),
    tiling: () => (wm.narrow ? false : wm.toggleTiling()),
    ...Object.fromEntries(Array.from({ length: WORKSPACES }, (_, n) => [
      [`workspace-${n + 1}`, () => wm.switchWorkspace(n)],
      [`send-${n + 1}`, () => (wm.active ? wm.sendWindow(wm.active, n) : false)],
    ]).flat() as [string, () => void][]),
  });

  const previewMenu = props.menuBar && (
    <PreviewMenuBar nativeMenu={hasNativeBar}
      workspace={wm.workspace}
      onSwitchWorkspace={wm.switchWorkspace}
      {...props.menuBar}
      boxName={boxName}
      now={now}
      timeZone={timeZone}
      person={{ initial: avatarInitial(displayName, person?.id), id: person?.id, name: displayName, role: person?.role }}
      recent={recent}
      onShowDesktop={showing.length ? showDesktop : undefined}
      onConsoleView={consoleView}
      onLock={onLock}
      onSwitchPerson={props.onSwitchPerson}
      onSignOut={() => void askToSignOut()}
      demo={demo}
      canStop={props.canStop}
      onSearch={onSearch}
      onAsk={() => props.onOpen?.('/ask')}
      spaceSlot={setMenuSlot}
      front={front ? {
        id: front.id,
        path: front.path,
        title: identify(front.path).title,
        maximised: front.maximised,
        workspace: front.ws,
        onSend: wm.narrow ? undefined : n => wm.sendWindow(front.id, n),
        onSnap: wm.narrow || wm.tiles[front.id] ? undefined : rect => wm.update(snap(wm.windows, front.id, rect)),
        onMakePanel: makePanel(front.id),
        onMinimise: () => wm.dismiss(front.id, true),
        onMaximise: wm.narrow ? undefined : () => wm.update(toggleMax(wm.windows, front.id)),
        onClose: () => closeWindow(front.id),
      } : undefined}
    />
  );

  return (
    <DiscProvider enabled={spacesOn || ambientEnabled(inKiosk())}>
    <div ref={rootRef} className={atHome ? 'dsk dsk-at-home' : 'dsk dsk-in-window'}>
      <Dialog open={signOutCount !== null} title="Sign out of this screen?"
        onClose={cancelSignOut}
        actions={<><Button variant="secondary" onClick={cancelSignOut}>Cancel</Button>
          <Button variant="danger" onClick={() => void confirmSignOut()}>Sign out</Button></>}>
        <p>{signOutCount === 'unknown' ? 'This closes every program that is open on this screen.'
          : `This closes ${signOutCount} open ${signOutCount === 1 ? 'program' : 'programs'} on this screen.`}</p>
        <p>Unsaved changes may be lost.</p>
      </Dialog>
      <SpaceWallpaper choice={activeSpace?.wallpaper} />
      <a href="#om-main" className="om-skip">
        Skip to content
      </a>
      <EdgeSwipes onCommand={gesture} />
      <div ref={barRef} className="dsk-stop-header">
      {hasNativeBar && (previewMenu || bell) && (
        <div className="dsk-native-menu" onKeyDown={event => {
          if (event.key !== 'Escape' || event.defaultPrevented || !nativeMenuOpen
              || !event.currentTarget.contains(event.target as Node)) return;
          event.preventDefault();
          setNativeMenuOpen(false);
          nativeMenuTrigger.current?.focus();
        }}>
          <Button ref={nativeMenuTrigger} size="sm" aria-expanded={nativeMenuOpen} aria-controls="native-desktop-menu"
            onClick={() => setNativeMenuOpen(open => !open)}>Desktop menu</Button>
          <div id="native-desktop-menu" className="dsk-native-menu-items" hidden={!nativeMenuOpen}>
            {previewMenu || bell}
            <Button size="sm" variant="ghost" onClick={onSearch}>Search</Button>
            {spacesOn && <Button size="sm" variant="ghost" onClick={() => props.onOpen?.('/ask')}>Ask</Button>}
            {!previewMenu && onLock && <Button size="sm" variant="ghost" onClick={onLock}>Lock screen</Button>}
          </div>
        </div>
      )}
      <header hidden={hasNativeBar} className={props.menuBar ? 'dsk-bar dsk-preview-bar' : 'dsk-bar'}>
        {hasNativeBar ? null : previewMenu || <>
        <a href="/" className="dsk-brand" aria-label={`${boxName}: desktop`}>
          <BrandMark size={22} />
          <span className="dsk-box">{boxName}</span>
        </a>
        <ModeChip />
        <div className="dsk-status">
          {fleet && <FleetCountsView counts={fleet} />}
          {status}
          {demo && (
            <span className="dsk-demo" title="This screen shows sample data, not a real box">
              <span className="dsk-demo-short" aria-hidden="true">
                Demo
              </span>
              <span className="dsk-demo-long">Demo data</span>
            </span>
          )}
        </div>
        {waiting !== undefined && <NeedsYouChip waiting={waiting} />}
        {props.weatherItem}
        <Clock now={now} timeZone={timeZone} />
        <div className="dsk-actions">
          <div className="wm-spaces" role="group" aria-label="Workspaces">
            {Array.from({ length: WORKSPACES }, (_, n) => (
              <button key={n} type="button" className="wm-space" aria-pressed={wm.workspace === n} data-busy={onWorkspace(wm.windows, n).length > 0 || undefined}
                aria-label={`Workspace ${n + 1}${onWorkspace(wm.windows, n).length ? ', has windows' : ''}`} title={`Workspace ${n + 1} (Alt ${n + 1})`} onClick={() => wm.switchWorkspace(n)}>
                {n + 1}
              </button>
            ))}
          </div>
          {!wm.narrow && (
            <button type="button" className="wm-tiling" aria-label={`Tiling: ${wm.tiling ? LAYOUT_LABELS[wm.tiling] : 'off'}, next layout`} title="Tiling: click for the next layout (Alt T turns it on or off)" onClick={() => wm.setTiling(nextLayout(wm.tiling))}>
              {wm.tiling ? LAYOUT_LABELS[wm.tiling] : 'Tiling off'}
            </button>
          )}
          <button type="button" className="dsk-iconbtn" onClick={onSearch} aria-label="Search (Ctrl K)" title="Search (Ctrl K)">
            <Icon name="search" size={18} />
          </button>
          {nav.some((n) => n.id === 'usage') && (
            <a href="/usage" className="dsk-iconbtn dsk-wide-only" aria-label="Live usage" title="Live usage" aria-current={current === 'usage' ? 'page' : undefined}>
              <Icon name="gauge" size={18} />
            </a>
          )}
          {props.controlCentre}
          {bell}
          {account}
        </div>
        </>}
      </header>
      {current !== 'stop' && <StopNotice />}
      {spacesOn && <div ref={setMessageSlot} />}
      </div>

      {/* The desktop (Home) stays painted under the windows, so a window opens over the wallpaper and the
          tile column instead of replacing them. While a window has focus the desktop is inert, and a click on
          the bare wallpaper comes back to it. One element in both cases, so Home never remounts. */}
      {atHome || managed ? (
        <div id={managed ? undefined : 'om-main'} role={managed ? undefined : 'main'} tabIndex={-1} className={`dsk-desktop${spacesOn ? ' dsk-spaces-desktop' : ''}`} inert={managed} aria-hidden={managed || undefined}>
          {spacesOn ? <Suspense fallback={<p role="status">Opening Spaces…</p>}><SpacesWorkspace captureWindows={wm.captureSpaceWindows} restoreWindows={wm.restoreSpaceWindows} hasWindows={wm.windows.length > 0} windowsIn={wm.windowsIn} menuSlot={menuSlot} messageSlot={messageSlot} /></Suspense>
            : (atHome || (desktopSeen && !wm.narrow)) && <ScreenRoutes location="/" />}
        </div>
      ) : <main id="om-main" tabIndex={-1} className="dsk-desktop">{children}</main>}
      <div id={managed ? 'om-main' : undefined} role={managed ? 'main' : undefined} tabIndex={-1} className="dsk-stage wm-stage" hidden={!atHome && !managed}
        onClick={(e) => { if (managed && e.target === e.currentTarget) navigate('/'); }}>
        {[...wm.windows].reverse().map((item, index) => <WindowFrame z={wm.windows.length - index} key={item.id} item={item} active={wm.active === item.id} narrow={wm.narrow} here={item.ws === wm.workspace} unseen={wm.hidden.has(item.id)} tile={wm.tiles[item.id]}
          onMakePanel={props.menuBar ? undefined : makePanel(item.id)}
          onSend={props.menuBar ? undefined : n => wm.sendWindow(item.id, n)}
          onSnap={(rect, from) => wm.update(snap(wm.windows, item.id, rect, from))}
          onPosition={(rect, byItself) => wm.update(position(wm.windows, item.id, rect), byItself)}
          onMax={() => wm.update(toggleMax(wm.windows, item.id))}
          onMinimise={() => wm.dismiss(item.id, true)} onClose={() => closeWindow(item.id)} />)}
      </div>

      {spacesOn ? <SpacesDock
        current={location.pathname === '/files/trash' ? 'trash' : plainDesktop ? 'desktop' : currentWindow}
        canUseTrash={props.canUseTrash ?? false}
        trashOpen={!!props.canUseTrash && workspaceWindows.some(w => isTrash(w.path))}
        dock={dock.map(withDockWindow)}
        running={openExtras.filter(item => !isTrash(item.href)).map(item => {
          const app = item.app ?? apps.find(entry => entry.href === item.href);
          return { ...item, label: app?.name ?? item.label, open: true, app };
        })}
        more={more.map(withDockWindow)}
        apps={apps}
        personId={person?.id}
      /> : <nav className="dsk-dock" aria-label="Main">
        <button type="button" className="dsk-dock-item dsk-dock-launcher" aria-haspopup="dialog" aria-expanded={launchpad} onClick={() => setLaunchpad(true)} title="OneMind launcher: every screen, app and command (Ctrl /)">
          <span className="dsk-tile dsk-tile-mark" aria-hidden="true">
            <BrandMark size={30} />
          </span>
          <span className="dsk-dock-label">OneMind</span>
          <span className="om-visually-hidden">launcher: all screens and apps</span>
          {moreBadge > 0 && (
            <span className="dsk-badge">
              <span aria-hidden="true">{moreBadge}</span>
              <span className="om-visually-hidden">{`${moreBadge} new in other screens`}</span>
            </span>
          )}
        </button>
        <span className="dsk-dock-sep" aria-hidden="true" />
        <ul className="dsk-dock-group">
          {[...dock, ...openExtras].map((item: DockLink) => (
            <li key={item.id}>
              <a href={wm.windows.find(w => w.id === item.id && w.minimised)?.path ?? item.href} className="dsk-dock-item" data-open={wm.windows.some(w => w.id === item.id) || undefined} aria-current={item.id === currentWindow ? 'page' : undefined} aria-label={item.label ? undefined : 'Open window'}>
                {item.app ? <AppIcon app={item.app} source="self-hosted" size={44} /> : <ScreenTile id={item.id} icon={item.icon} />}
                <span className="dsk-dock-label">{item.label}</span>
                <Badge item={item} />
              </a>
            </li>
          ))}
        </ul>
        <DockApps apps={pinned} runBar={runBarOn} onMore={() => setLaunchpad(true)} />
        {runBarOn && (
          <>
            <span className="dsk-dock-sep" aria-hidden="true" />
            <RunBar ref={runRef} commands={commands} waiting={waitingRequests} onRun={onRunCommand!} onOpen={(href) => onOpen?.(href)} />
          </>
        )}
      </nav>}

      {launchpad && <Launchpad nav={nav} apps={apps} machines={machines} commands={commands} onRun={onRunCommand} onOpen={onOpen} onClose={() => setLaunchpad(false)} onShortcuts={() => { setLaunchpad(false); setSheet(true); }} />}
      <ShortcutSheet open={sheet} onClose={() => setSheet(false)} />
      <ModeEffects />
      {props.askOpen && props.onAskClose && <AskBar onClose={props.onAskClose} />}
      <Ambient />
    </div>
    </DiscProvider>
  );
}
