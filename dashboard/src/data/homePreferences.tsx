// SPDX-License-Identifier: Apache-2.0
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { OneMindError, type HomeBody, type OneMind } from '@onemind/sdk';
import { Button, sanitizeHomeLayout, type HomeLayout } from '@onemind/ui';
import { matchPath, useLocation } from 'react-router';
import { useGateway } from '../lib/gateway';
import { useSignedIn } from '../session';
import { loadDockPrefs, MAX_DOCK_PINS, saveDockPrefs } from '../shell/dockPrefs';
import { useSpacesDesktop } from '../shell/spacesDesktop';
import { DISPLAY_PATH } from '../screens/display/screen';
import { homeLayoutStore, personStorage } from './prefs';

type HomeApi = OneMind['me']['home'];
type Snapshot = Awaited<ReturnType<HomeApi['get']>>;
type Patch = Partial<Pick<HomeBody, 'dashboard_layout' | 'dock' | 'dock_customized'>>;
const PATCH_FIELDS = ['dashboard_layout', 'dock', 'dock_customized'] as const;
const SYNC_KEY = 'home-sync.v1';

interface LocalEdits {
  pending: Patch;
  /** The box values the edits were based on. Retained until that preference is saved. */
  base: Patch;
  observed: Patch;
  conflict?: boolean;
}

function readEdits(person: string): LocalEdits {
  try {
    const raw = personStorage(person)?.getItem(SYNC_KEY);
    if (raw) {
      const { pending, base, observed, conflict } = JSON.parse(raw) as LocalEdits;
      if ([pending, base, observed].every(value => value && typeof value === 'object' && !Array.isArray(value))) {
        return { pending, base, observed, conflict: conflict === true };
      }
    }
  } catch { /* A fresh browser or an unreadable local cache. */ }
  return { pending: {}, base: {}, observed: {} };
}

function preferences(home: Snapshot['home']): Patch {
  return { dashboard_layout: home.dashboard_layout ?? null, dock: home.dock ?? [], dock_customized: home.dock_customized ?? null };
}

function storedDock(home: Snapshot['home'] | undefined) {
  return home?.dock_customized || home?.dock?.some(id => id !== 'sys:approvals') ? home.dock : undefined;
}

function syncable(pending: Patch): Patch {
  if ((pending.dock?.length ?? 0) <= MAX_DOCK_PINS) return pending;
  const patch = { ...pending };
  delete patch.dock;
  delete patch.dock_customized;
  return patch;
}

function changed(base: Patch, next: Patch, edited: Patch) {
  return PATCH_FIELDS.some(field => field in edited && field in base &&
    JSON.stringify(base[field]) !== JSON.stringify(next[field]));
}

function editBase(pending: Patch, observed: Patch, previous: Patch): Patch {
  const values = { ...observed, ...previous };
  return Object.fromEntries(PATCH_FIELDS.filter(field => field in pending && field in values).map(field => [field, values[field]]));
}

export function useHomePreferencesStore(api: HomeApi | undefined, person: string, active: boolean, dockPerson = person) {
  const [cachedLayout] = useState(() => homeLayoutStore().load(person));
  const cachedDock = useMemo(() => loadDockPrefs(dockPerson).pinned, [dockPerson]);
  const [snapshot, setSnapshot] = useState<Snapshot>();
  const last = useRef<Snapshot>(undefined);
  const [edits, setEdits] = useState(() => readEdits(person));
  const local = useRef(edits);
  const [readError, setReadError] = useState(false);
  const [writeError, setWriteError] = useState(() => Object.keys(edits.pending).length
    ? 'Home has unsynced changes saved in this browser.' : '');
  const serial = useRef(0);
  const inFlight = useRef(0);
  const queue = useRef(Promise.resolve());
  const live = useRef(true);

  const remember = useCallback((next: LocalEdits) => {
    local.current = next;
    setEdits(next);
    try { personStorage(person)?.setItem(SYNC_KEY, JSON.stringify(next)); }
    catch { /* The current tab can still retry. */ }
  }, [person]);

  const accept = useCallback((next: Snapshot) => {
    last.current = next;
    setSnapshot(next);
    remember({ ...local.current, observed: preferences(next.home) });
  }, [remember]);

  useEffect(() => {
    live.current = true;
    return () => { live.current = false; };
  }, []);

  useEffect(() => {
    if (!api || !active) return;
    let open = true;
    async function refresh() {
      if (!api || inFlight.current) return;
      const request = ++serial.current;
      try {
        const next = await api.get();
        if (!open || request !== serial.current) return;
        accept(next);
        setReadError(false);
      } catch {
        if (open && request === serial.current) setReadError(true);
      }
    }
    void refresh();
    const timer = window.setInterval(refresh, 30_000);
    window.addEventListener('focus', refresh);
    return () => {
      open = false;
      window.clearInterval(timer);
      window.removeEventListener('focus', refresh);
    };
  }, [api, active, accept]);

  function send(replace = false) {
    if (!api) return;
    serial.current++;
    inFlight.current++;
    queue.current = queue.current.then(async () => {
      try {
        const draft = local.current;
        const patch = syncable(draft.pending);
        if (!live.current || (!replace && draft.conflict) || !Object.keys(patch).length) return;
        const base = replace || !last.current ? await api.get() : last.current;
        if (!live.current) return;
        const expected = replace ? preferences(base.home) : draft.base;
        const unseenLayout = 'dashboard_layout' in patch && !('dashboard_layout' in expected) && base.home.dashboard_layout;
        const unseenDock = 'dock' in patch && !('dock' in expected) && storedDock(base.home);
        if (unseenLayout || unseenDock || changed(expected, preferences(base.home), patch)) {
          accept(base);
          throw new OneMindError(412, 'stale_precondition', 'Home changed');
        }
        let next: Snapshot;
        try {
          next = await api.save({ ...base.home, ...patch }, base.etag);
        } catch (error) {
          if (!(error instanceof OneMindError && error.status === 412)) throw error;
          const fresh = await api.get();
          if (!live.current) return;
          accept(fresh);
          if (changed(preferences(base.home), preferences(fresh.home), patch)) throw error;
          next = await api.save({ ...fresh.home, ...patch }, fresh.etag);
        }
        if (!live.current) return;
        accept(next);
        setReadError(false);
        setWriteError('');
        const remaining = { ...local.current.pending };
        const previous = { ...local.current.base };
        // Rebase edits made while this request was in flight on this tab's own committed values.
        for (const field of PATCH_FIELDS) {
          if (!(field in patch)) continue;
          if (remaining[field] === patch[field]) delete remaining[field];
          delete previous[field];
        }
        const observed = preferences(next.home);
        remember({ pending: remaining, observed, base: editBase(remaining, observed, previous) });
        if (replace && Object.keys(syncable(remaining)).length) send();
      } catch (error) {
        if (!live.current) return;
        if (error instanceof OneMindError && error.status === 412) remember({ ...local.current, conflict: true });
        else setWriteError('Home preferences could not sync. Changes are saved in this browser.');
      } finally {
        inFlight.current--;
      }
    });
  }

  function update(patch: Patch) {
    const current = local.current;
    const pending = { ...current.pending, ...patch };
    const next = { ...current, pending, base: editBase(pending, edits.observed, current.base) };
    if (!api) {
      local.current = next;
      setEdits(next);
      return;
    }
    remember(next);
    send();
  }

  const { pending, conflict } = edits;
  const home = snapshot?.home;
  const rawLayout = pending.dashboard_layout ?? home?.dashboard_layout;
  const layout = useMemo(() => rawLayout ? sanitizeHomeLayout(rawLayout) : cachedLayout, [rawLayout, cachedLayout]);
  const rawDock = pending.dock ?? storedDock(home);
  const dock = useMemo(() => rawDock?.map(id => id.startsWith('sys:') ? id.slice(4) : id) ?? cachedDock, [rawDock, cachedDock]);
  useEffect(() => {
    if (layout) homeLayoutStore().save(person, layout);
    if (dock) saveDockPrefs(dockPerson, { ...loadDockPrefs(dockPerson), pinned: dock });
  }, [layout, dock, person, dockPerson]);

  const unsynced = Object.keys(syncable(pending)).length > 0;
  const tooManyPins = !!api && (pending.dock?.length ?? 0) > MAX_DOCK_PINS;
  return {
    layout, dock,
    warning: conflict ? 'Home changed on another device. Your changes are saved in this browser.' :
      unsynced && writeError ? writeError :
      tooManyPins ? 'Remove pins until eight remain to save the dock order on the box.' :
      readError ? 'The box could not load Home preferences. Showing this browser’s layout.' : '',
    retry: api && unsynced && (conflict || writeError) ? () => send(conflict) : undefined,
    retryLabel: conflict ? 'Save this browser’s edits' : 'Retry sync',
    setLayout: (next: HomeLayout) => update({ dashboard_layout: next }),
    setDock: (ids: string[]) => update({
      dock: ids.map(id => id.includes(':') ? id : `sys:${id}`),
      dock_customized: true,
    }),
  };
}

const HomePreferences = createContext<ReturnType<typeof useHomePreferencesStore> | null>(null);

export function HomePreferencesProvider({ children }: { children: ReactNode }) {
  const { token, mock, person, principal } = useSignedIn();
  const sdk = useGateway(token);
  const { enabled } = useSpacesDesktop();
  const { pathname } = useLocation();
  // The Settings index shows Appearance by default.
  const showsHomePreferences = pathname === '/' || matchPath('/settings', pathname) !== null
    || matchPath('/settings/appearance/*', pathname) !== null;
  const active = !matchPath(DISPLAY_PATH, pathname) && (enabled || showsHomePreferences);
  const prefs = useHomePreferencesStore(!mock && principal?.kind === 'person' ? sdk.me.home : undefined, person, active, principal?.id);
  return <HomePreferences.Provider value={prefs}>{children}</HomePreferences.Provider>;
}

export function useHomePreferences() {
  const value = useContext(HomePreferences);
  if (!value) throw new Error('Home preferences need the signed-in shell');
  return value;
}

export function HomePreferencesNote() {
  const { warning, retry, retryLabel } = useHomePreferences();
  return warning ? <p role="status" className="om-note">{warning}{retry && <> <Button size="sm" onClick={retry}>{retryLabel}</Button></>}</p> : null;
}
