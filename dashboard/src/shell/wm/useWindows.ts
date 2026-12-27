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
import { isSpaceWindowPath, type Space, type SpaceWindow } from '../spaces/model';
import { close, fit, LIMIT, minimise, onWorkspace, open, restore, save, sendTo, top, validWorkspace, type Rect, type Windows } from './store';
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
const WINDOWS_KEY = 'shell.windows';
const LEGACY_SPACE_KEY = 'shell.windows.migrated-space';
type WindowSpace = Pick<Space, 'id' | 'active_layout_id' | 'saved_layouts'>;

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
  return layout ? JSON.stringify(layout.windows.map(item => ({ ...item, ws: workspace }))) : previous;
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
  const { identify, setAppOpen } = useWindowNames();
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

  const update = useCallback((next: Windows) => {
    const before = latest.current;
    latest.current = next;
    setWindows(next);
    if (!person || loaded.current?.person !== person || loaded.current.key !== key) {
      for (const was of before) {
        const now = next.find(w => w.id === was.id);
        if (!now) placedEarly.current.delete(was.id);
        else if (now.rect !== was.rect || now.maximised !== was.maximised) placedEarly.current.add(was.id);
      }
      return;
    }
    stacks.current.set(scope, next);
    try {
      storage?.setItem(key, save(next.filter(w => allowed(w.path))));
    } catch { /* Private or full storage still permits this visit. */ }
  }, [allowed, key, person, scope, storage]);

  function captureSpaceWindows(): SpaceWindow[] {
    return onWorkspace(latest.current, wsRef.current).flatMap(({ path, rect, minimised, maximised }) => {
      const route = path.split(/[?#]/)[0]!;
      return isSpaceWindowPath(route) && allowed(route) ? [{ path: route, rect: fit(rect, HUB_MIN.width, HUB_MIN.height), minimised, maximised }] : [];
    });
  }

  const restoreSpaceWindows = useCallback((saved: SpaceWindow[]) => {
    if (role === undefined || !person) return false;
    const ws = wsRef.current;
    const incoming = restore(JSON.stringify(saved.map(item => ({ ...item, ws }))), allowed);
    const visible = narrow ? incoming.slice(-1) : incoming;
    const elsewhere = latest.current.filter(item => item.ws !== ws && !visible.some(next => next.id === item.id));
    pendingRestore.current = undefined;
    update([...elsewhere, ...visible].slice(-LIMIT));
    return true;
  }, [allowed, narrow, person, role, update]);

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
    // The router may still hold the old Space's focused URL. Load the new stack before routing it.
    const match = atDesktop || switchingSpace || pendingRestore.current ? undefined : routeFor(path);
    if (match && (spacesOn || !match.screen.spacesOnly)) {
      if (next.length === LIMIT && !next.some(w => w.id === match.window)) {
        toast.show({ title: `Closed ${identify(next[0]!.path).title || 'a window'} to make room` });
      }
      next = open(next, match.window, path, wsRef.current);
    }
    if (first) {
      const early = latest.current.filter(w => placedEarly.current.has(w.id));
      next = next.map(w => {
        const placed = early.find(item => item.id === w.id);
        return placed ? { ...w, rect: placed.rect, maximised: placed.maximised, own: placed.own } : w;
      });
      placedEarly.current.clear();
    }
    // At "/" the desktop has focus: the windows stay where they are over it (Atlas), none of them active.
    if (narrow) {
      const visible = top(next, wsRef.current);
      next = visible ? [{ ...visible, ws: wsRef.current }] : next.slice(-1);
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
  return { windowsIn, windows, narrow, update, dismiss, active, workspace, switchWorkspace, sendWindow, tiling, setTiling, toggleTiling, tiles, cycle, captureSpaceWindows, restoreSpaceWindows };
}
