// SPDX-License-Identifier: Apache-2.0
import { useCallback, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react';
import { useLocation, useNavigate } from 'react-router';
import { SETTINGS_SECTIONS, useToast } from '@onemind/ui';
import { PRO_SETTINGS } from '../proSettings';
import { personStorage } from '../../data/prefs';
import { useSignedIn } from '../../session';
import { useShell } from '../Shell';
import { showsPanel } from '../roles';
import { SpacesStoreContext, useSpacesDesktop } from '../spacesDesktop';
import { namedByList, useWindowNames } from '../windowIdentity';
import { routeFor } from './ScreenRoutes';
import { isSpaceWindowPath, type SavedSpaceLayout, type Space, type SpaceWindow } from '../spaces/model';
import { close, fit, isFull, LIMIT, minimise, onWorkspace, open, restore, save, sendTo, top, unseen, validWorkspace, type Rect, type Windows } from './store';
import { isLayout, tile, type Layout } from './tiling';

const query = '(max-width: 720px)';
function watchWidth(notify: () => void) {
  const media = window.matchMedia?.(query);
  media?.addEventListener?.('change', notify);
  return () => media?.removeEventListener?.('change', notify);
}
const isNarrow = () => window.matchMedia?.(query).matches ?? false;
/** A layout saved at the hub: it refuses windows smaller than this share of the screen (SpaceWindowRect in core/onemind_core/spaces.py). */
const HUB_MIN = { width: 25, height: 20 };
/** And no more than this many of them (SavedSpaceLayout there). It gets the ones used last; this browser keeps them all. */
const HUB_WINDOWS = 8;
const FULL = `${LIMIT} windows are open. Close one first.`;
const WINDOWS_KEY = 'shell.windows';
const LEGACY_SPACE_KEY = 'shell.windows.migrated-space';
const layoutKey = (id: string) => `shell.layout-windows.${id}`;
type WindowSpace = Pick<Space, 'id' | 'active_layout_id' | 'saved_layouts'>;

const sameWindow = (a: SpaceWindow, b?: SpaceWindow) => !!b && a.path === b.path && a.minimised === b.minimised && a.maximised === b.maximised
  && (['x', 'y', 'width', 'height'] as const).every(side => a.rect[side] === b.rect[side]);
/** The windows of a saved layout: all of them where this browser saved it, else (or once it was saved again elsewhere) the hub's. */
function layoutWindows(storage: Storage | null, layout: Pick<SavedSpaceLayout, 'id' | 'windows'>): SpaceWindow[] {
  try {
    const all = JSON.parse(storage?.getItem(layoutKey(layout.id)) ?? '[]') as SpaceWindow[];
    const last = all.slice(-HUB_WINDOWS);
    if (all.length > HUB_WINDOWS && last.length === layout.windows.length && layout.windows.every((item, i) => sameWindow(item, last[i]))) return all;
  } catch { /* Unreadable: the hub has the windows used last. */ }
  return layout.windows;
}

function readWindowStack(storage: Storage | null, key: string, space: WindowSpace | undefined, workspace: number): string | null {
  let previous: string | null = null;
  try {
    const saved = storage?.getItem(key) ?? null;
    if (!space || saved !== null) return saved;
    const migrated = storage?.getItem(LEGACY_SPACE_KEY);
    // A legacy stack has no Space. Give its initial copy to just one Space and retain the classic stack.
    if (!migrated) storage?.setItem(LEGACY_SPACE_KEY, space.id);
    if (!migrated || migrated === space.id) previous = storage?.getItem(WINDOWS_KEY) ?? null;
  } catch { /* Storage unavailable. A hub layout can still seed the stack. */ }
  const layout = space?.saved_layouts?.find(item => item.id === space.active_layout_id);
  return layout ? JSON.stringify(layoutWindows(storage, layout).map(item => ({ ...item, ws: workspace }))) : previous;
}

export function useWindows(activeSpace?: WindowSpace) {
  const { api, principal, mock } = useSignedIn();
  const [hubPerson, setHubPerson] = useState<string>();
  // Live sessions rotate tokens. Only the principal returned by the hub owns this slot.
  useEffect(() => {
    if (principal) return;
    let live = true;
    let timer: number;
    const read = () => api.me().then(me => {
      if (live) setHubPerson(me.principal.id);
    }, () => { if (live) timer = window.setTimeout(read, 3000); });
    void read();
    return () => { live = false; window.clearTimeout(timer); };
  }, [api, principal]);
  const person = principal?.id ?? hubPerson;
  const { view, role } = useShell();
  const { enabled: spacesOn } = useSpacesDesktop();
  const doc = useContext(SpacesStoreContext)?.doc;
  const activeId = doc?.active_space_id;
  const space = activeSpace ?? (spacesOn ? doc?.spaces.find(item => item.id === activeId) : undefined);
  const toast = useToast();
  const { setAppOpen } = useWindowNames();
  const said = useRef<number | undefined>(undefined);
  /** One message, also after many tries. */
  const sayFull = useCallback(() => {
    if (said.current !== undefined) toast.dismiss(said.current);
    said.current = toast.show({ title: FULL });
  }, [toast]);
  const storage = useMemo(() => person ? personStorage(person) : null, [person]);
  const narrow = useSyncExternalStore(watchWidth, isNarrow, () => false);
  const { pathname, search, hash } = useLocation();
  const path = pathname + search + hash;
  const atDesktop = pathname === '/' || pathname === '/spaces';
  const navigate = useNavigate();
  const [windows, setWindows] = useState<Windows>([]);
  const latest = useRef(windows);
  const appOpen = windows.some(item => namedByList(item.path));
  useEffect(() => setAppOpen(appOpen), [appOpen, setAppOpen]);
  const [workspace, setWorkspaceState] = useState(0);
  const wsRef = useRef(0);
  // Opt-in and remembered per person; null is off. Never applied on a phone.
  const [tiling, setTilingState] = useState<Layout | null>(null);
  const lastLayout = useRef<Layout>('halves');
  const order = useRef<string[]>([]);
  const loaded = useRef<{ person: string; key: string } | undefined>(undefined);
  const stacks = useRef(new Map<string, Windows>());
  /** What this tab last read or wrote for a Space. Anything else on the saved list was opened in another tab and stays there. */
  const written = useRef(new Map<string, ReadonlySet<string>>());
  /** For each Space seen on a narrow screen: the windows it had before (`ids`), and those of them not drawn now. They come back when it is wide. */
  const waiting = useRef(new Map<string, { ids: ReadonlySet<string>; windows: Windows }>());
  const beenWide = useRef(false);
  /** Windows the person placed or maximised before their own stack was loaded: that size wins over the saved one. */
  const placedEarly = useRef(new Set<string>());
  // A hub reload may briefly hide the active ID. Keep its stack until the document returns.
  const retainedKey = spacesOn && loaded.current?.person === person ? loaded.current?.key : undefined;
  const key = space ? `${WINDOWS_KEY}.${space.id}` : retainedKey ?? WINDOWS_KEY;
  const waitingForSpace = spacesOn && !mock && !space && key === WINDOWS_KEY;
  const scope = JSON.stringify([person, key]);
  const pendingRestore = useRef<{ from: string; to: string } | undefined>(undefined);
  const allowed = useCallback((path: string) => {
    const route = routeFor(path);
    if (route?.screen.id === 'spaces') return;
    if (!route || (!spacesOn && route.screen.spacesOnly) || (route.owner && role !== 'owner') || !showsPanel(route.screen.id, view, role)) return;
    if (route.screen.id === 'settings' && route.section) {
      const section = SETTINGS_SECTIONS.find(s => s.id === route.section);
      if (!section || (view !== 'pro' && PRO_SETTINGS.has(section.id))) return;
    }
    if (route.screen.id === 'troubleshoot' && role !== 'owner') return;
    return route.window;
  }, [role, spacesOn, view]);

  /** `byItself`: a new window that took its first size, which nobody chose. */
  const update = useCallback((next: Windows, byItself = false) => {
    const before = latest.current;
    latest.current = next;
    setWindows(next);
    if (!person || loaded.current?.person !== person || loaded.current.key !== key) {
      for (const was of before) {
        const now = next.find(w => w.id === was.id);
        if (!now) placedEarly.current.delete(was.id);
        else if (!byItself && (now.rect !== was.rect || now.maximised !== was.maximised)) placedEarly.current.add(was.id);
      }
      return;
    }
    stacks.current.set(scope, next);
    try {
      const mine = written.current.get(scope);
      const others = restore(storage?.getItem(key) ?? null, allowed).filter(w => !mine?.has(w.id) && !next.some(own => own.id === w.id));
      written.current.set(scope, new Set(next.map(w => w.id)));
      storage?.setItem(key, save([...others, ...next.filter(w => allowed(w.path))]));
    } catch { /* Private or full storage still permits this visit. */ }
  }, [allowed, key, person, scope, storage]);

  /** For the hub the windows used last; `all` says how many this browser keeps for this layout. */
  function captureSpaceWindows(layoutId: string): { windows: SpaceWindow[]; all: number } {
    const all: SpaceWindow[] = onWorkspace(latest.current, wsRef.current).flatMap(({ path, rect, minimised, maximised }) => {
      const route = path.split(/[?#]/)[0]!;
      return isSpaceWindowPath(route) && allowed(route) ? [{ path: route, rect: fit(rect, HUB_MIN.width, HUB_MIN.height), minimised, maximised }] : [];
    });
    const windows = all.slice(-HUB_WINDOWS);
    try {
      if (all.length === windows.length) storage?.removeItem(layoutKey(layoutId));
      else if (storage) {
        storage.setItem(layoutKey(layoutId), JSON.stringify(all));
        return { windows, all: all.length };
      }
    } catch { /* Private or full storage: only the hub's part is kept. */ }
    return { windows, all: windows.length };
  }

  const restoreSpaceWindows = useCallback((layout: Pick<SavedSpaceLayout, 'id' | 'windows'>) => {
    if (role === undefined || !person) return false;
    const ws = wsRef.current;
    const incoming = restore(JSON.stringify(layoutWindows(storage, layout).map(item => ({ ...item, ws }))), allowed);
    const visible = narrow ? incoming.slice(-1) : incoming;
    const elsewhere = latest.current.filter(item => item.ws !== ws && !visible.some(next => next.id === item.id));
    pendingRestore.current = undefined;
    // The windows on the other workspaces stay. What does not fit beside them is not opened, and that is said.
    const over = Math.max(0, elsewhere.length + visible.length - LIMIT);
    if (over) sayFull();
    update([...elsewhere, ...visible.slice(over)]);
    return true;
  }, [allowed, narrow, person, role, sayFull, storage, update]);

  useLayoutEffect(() => {
    if (waitingForSpace || role === undefined || !person) {
      // The current URL renders while the account or Space loads. Do not restore a different stack.
      if (waitingForSpace) pendingRestore.current = undefined;
      const match = atDesktop ? undefined : routeFor(path);
      const next = match && (spacesOn || !match.screen.spacesOnly) ? open(latest.current, match.window, path) : [];
      if (!next.length) placedEarly.current.clear();
      latest.current = next;
      setWindows(next);
      return;
    }
    const firstPerson = loaded.current?.person !== person;
    const first = firstPerson || loaded.current?.key !== key;
    const switchingSpace = first && !firstPerson && !!space && loaded.current?.key !== WINDOWS_KEY;
    let next = latest.current;
    if (firstPerson) {
      try {
        const savedWorkspace = Number(storage?.getItem('shell.workspace'));
        wsRef.current = validWorkspace(savedWorkspace) ? savedWorkspace : 0;
        const layout = storage?.getItem('shell.tiling');
        setTilingState(isLayout(layout) ? layout : null);
        if (isLayout(layout)) lastLayout.current = layout;
      } catch { wsRef.current = 0; }
      setWorkspaceState(wsRef.current);
    }
    if (first) {
      next = (stacks.current.get(scope) ?? restore(readWindowStack(storage, key, space, wsRef.current), allowed))
        .filter(w => allowed(w.path));
      if (!written.current.has(scope)) written.current.set(scope, new Set(next.map(w => w.id)));
      loaded.current = { person, key };
      order.current = [];
      const reopen = switchingSpace || (space ? path === '/' : pathname === '/');
      const restored = reopen ? top(next, wsRef.current)?.path : undefined;
      const target = restored ?? (switchingSpace ? '/' : path);
      pendingRestore.current = target === path ? undefined : { from: path, to: target };
    } else {
      next = next.filter(w => allowed(w.path));
      const pending = pendingRestore.current;
      if (pending && (path !== pending.from || (pending.to !== '/' && !allowed(pending.to)))) pendingRestore.current = undefined;
    }
    if (!narrow) {
      beenWide.current = true;
      const back = waiting.current.get(scope)?.windows ?? [];
      next = [...back.filter(w => allowed(w.path) && !next.some(item => item.id === w.id)), ...next];
      waiting.current.delete(scope);
    }
    // The router may still hold the old Space's focused URL. Load the new stack before routing it.
    const match = atDesktop || switchingSpace || pendingRestore.current ? undefined : routeFor(path);
    if (match && (spacesOn || !match.screen.spacesOnly)) {
      if (!narrow && isFull(next, match.window)) {
        sayFull();
        pendingRestore.current = { from: path, to: top(next, wsRef.current)?.path ?? '/' };
      } else next = open(next, match.window, path, wsRef.current);
    }
    if (first) {
      const early = latest.current.filter(w => placedEarly.current.has(w.id));
      next = next.map(w => {
        const placed = early.find(item => item.id === w.id);
        return placed ? { ...w, rect: placed.rect, maximised: placed.maximised, own: placed.own, needsInitialSize: placed.needsInitialSize } : w;
      });
      placedEarly.current.clear();
    }
    // At "/" the desktop has focus: the windows stay where they are over it (Atlas), none of them active.
    if (narrow) {
      const visible = top(next, wsRef.current);
      const drawn = visible ? [{ ...visible, ws: wsRef.current }] : next.slice(-1);
      const isDrawn = (w: { id: string }) => w.id === drawn[0]?.id;
      // What was open before the screen was narrow waits, also the window in front once another takes its place.
      // A window opened on a narrow screen makes room for the next, and a screen that was never wide (a phone) has one.
      const before = waiting.current.get(scope)
        ?? { ids: new Set((beenWide.current ? next : next.filter(w => !isDrawn(w))).map(w => w.id)), windows: [] };
      const left = next.filter(w => !isDrawn(w) && before.ids.has(w.id));
      const windows = [...before.windows.filter(w => !isDrawn(w) && !left.some(item => item.id === w.id)), ...left];
      waiting.current.set(scope, { ids: before.ids, windows });
      // This tab does not draw them, so it must not take them off the saved list either.
      written.current.set(scope, new Set([...written.current.get(scope) ?? []].filter(id => !windows.some(w => w.id === id))));
      next = drawn;
    }
    update(next);
  // URL, Space ID, view and display size drive the stack. Edits within the same Space leave it alone.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, pathname, atDesktop, person, view, role, narrow, storage, allowed, update, key, scope, waitingForSpace]);

  // A parent router subscribes during its layout effect. Navigate after that
  // subscription and keep the saved windows open until the restored URL commits.
  useEffect(() => {
    const pending = pendingRestore.current;
    if (!waitingForSpace && person && role !== undefined && pending?.from === path) {
      navigate(pending.to, { replace: true });
    }
  }, [navigate, path, person, role, view, key, waitingForSpace]);

  function dismiss(id: string, minimiseOnly = false) {
    const next = (minimiseOnly ? minimise : close)(latest.current, id);
    update(next);
    navigate(top(next, wsRef.current)?.path ?? '/');
  }
  function remember(key: string, value: string) {
    try { storage?.setItem(key, value); } catch { /* Private or full storage still permits this visit. */ }
  }
  function switchWorkspace(n: number) {
    if (!validWorkspace(n) || n === wsRef.current) return;
    wsRef.current = n;
    setWorkspaceState(n);
    remember('shell.workspace', String(n));
    // The windows of that workspace keep their place; a minimised one comes back with the last focused.
    navigate(onWorkspace(latest.current, n).at(-1)?.path ?? '/');
  }
  function sendWindow(id: string, n: number) {
    if (!validWorkspace(n)) return;
    const next = sendTo(latest.current, id, n);
    update(next);
    if (id === top(latest.current, wsRef.current)?.id) navigate(top(next, wsRef.current)?.path ?? '/');
  }
  function setTiling(layout: Layout | null) {
    if (layout) lastLayout.current = layout;
    setTilingState(layout);
    remember('shell.tiling', layout ?? 'off');
  }
  const toggleTiling = () => setTiling(tiling ? null : lastLayout.current);
  // Windows keep a stable order (first opened first), so focusing one never reshuffles the tiles.
  const here = windows.filter(w => w.ws === workspace);
  order.current = [...order.current.filter(id => windows.some(w => w.id === id)), ...windows.map(w => w.id).filter(id => !order.current.includes(id))];
  const visible = order.current.filter(id => here.some(w => w.id === id && !w.minimised));
  const tiled = visible.filter(id => !here.find(w => w.id === id)!.maximised);
  const rects = tiling && !narrow ? tile(tiling, tiled.length) : [];
  const tiles: Record<string, Rect> = Object.fromEntries(rects.map((rect, i) => [tiled[i]!, rect]));
  const hidden = unseen(windows, workspace, w => (narrow || w.maximised ? { x: 0, y: 0, width: 100, height: 100 } : tiles[w.id] ?? w.rect));
  function cycle(step: 1 | -1) {
    const live = visible.map(id => here.find(w => w.id === id)!);
    if (live.length < 2) return false;
    const at = live.findIndex(w => w.id === (atDesktop ? undefined : top(windows, workspace)?.id));
    navigate(live[(at + step + live.length) % live.length]!.path);
  }
  const active = atDesktop ? undefined : top(windows, workspace)?.id;
  /** How many windows are open in a Space: the ones here now, or the ones it was left with. */
  function windowsIn(spaceId: string): number {
    if (spaceId === space?.id) return windows.length;
    const other = `${WINDOWS_KEY}.${spaceId}`;
    try {
      return (stacks.current.get(JSON.stringify([person, other])) ?? restore(storage?.getItem(other) ?? null, allowed)).filter(w => allowed(w.path)).length;
    } catch { return 0; }
  }
  return { windowsIn, windows, hidden, narrow, update, dismiss, active, workspace, switchWorkspace, sendWindow, tiling, setTiling, toggleTiling, tiles, cycle, captureSpaceWindows, restoreSpaceWindows };
}
