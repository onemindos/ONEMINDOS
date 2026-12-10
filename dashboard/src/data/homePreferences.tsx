// SPDX-License-Identifier: Apache-2.0
import { createContext, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { OneMindError, type HomeBody, type OneMind } from '@onemind/sdk';
import { Button, sanitizeHomeLayout, type HomeLayout } from '@onemind/ui';
import { matchPath, useLocation } from 'react-router';
import { useGateway } from '../lib/gateway';
import { useSignedIn } from '../session';
import { loadDockPrefs, saveDockPrefs } from '../shell/dockPrefs';
import { useSpacesDesktop } from '../shell/spacesDesktop';
import { DISPLAY_PATH } from '../screens/display/screen';
import { homeLayoutStore } from './prefs';

type HomeApi = OneMind['me']['home'];
type Snapshot = Awaited<ReturnType<HomeApi['get']>>;
type Patch = Partial<Pick<HomeBody, 'dashboard_layout' | 'dock' | 'dock_customized'>>;
const PATCH_FIELDS = ['dashboard_layout', 'dock', 'dock_customized'] as const;

export function useHomePreferencesStore(api: HomeApi | undefined, person: string, active: boolean, dockPerson = person) {
  const [cachedLayout] = useState(() => homeLayoutStore().load(person));
  const cachedDock = useMemo(() => loadDockPrefs(dockPerson).pinned, [dockPerson]);
  const [snapshot, setSnapshot] = useState<Snapshot>();
  const last = useRef<Snapshot>(undefined);
  const [pending, setPending] = useState<Patch>({});
  const [readError, setReadError] = useState(false);
  const [writeError, setWriteError] = useState('');
  const serial = useRef(0);
  const inFlight = useRef(0);
  const queue = useRef(Promise.resolve());
  const live = useRef(true);

  function accept(next: Snapshot) {
    last.current = next;
    setSnapshot(next);
  }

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
  }, [api, active]);

  function update(patch: Patch) {
    setPending(current => ({ ...current, ...patch }));
    if (!api) return;
    serial.current++;
    inFlight.current++;
    queue.current = queue.current.then(async () => {
      try {
        if (!live.current) return;
        const base = last.current ?? await api.get();
        if (!live.current) return;
        let next: Snapshot;
        try {
          next = await api.save({ ...base.home, ...patch }, base.etag);
        } catch (error) {
          if (!(error instanceof OneMindError && error.status === 412)) throw error;
          const fresh = await api.get();
          if (!live.current) return;
          accept(fresh);
          if (PATCH_FIELDS.some(field => field in patch &&
              JSON.stringify(base.home[field]) !== JSON.stringify(fresh.home[field]))) throw error;
          next = await api.save({ ...fresh.home, ...patch }, fresh.etag);
        }
        if (!live.current) return;
        accept(next);
        setReadError(false);
        setPending(current => {
          const remaining = { ...current };
          for (const field of PATCH_FIELDS) {
            if (field in patch && current[field] === patch[field]) delete remaining[field];
          }
          return remaining;
        });
      } catch (error) {
        if (live.current) setWriteError(error instanceof OneMindError && error.status === 412
          ? 'Home changed on another device. This browser is showing your edit. Retry to save it on the box.'
          : 'Home preferences could not sync. Changes are saved in this browser.');
      } finally {
        inFlight.current--;
      }
    });
  }

  const home = snapshot?.home;
  const rawLayout = pending.dashboard_layout ?? home?.dashboard_layout;
  const layout = useMemo(() => rawLayout ? sanitizeHomeLayout(rawLayout) : cachedLayout, [rawLayout, cachedLayout]);
  const remoteDock = home?.dock;
  const rawDock = pending.dock ?? (home?.dock_customized || remoteDock?.some(id => id !== 'sys:approvals') ? remoteDock : undefined);
  const dock = useMemo(() => rawDock?.map(id => id.startsWith('sys:') ? id.slice(4) : id) ?? cachedDock, [rawDock, cachedDock]);
  useEffect(() => {
    if (layout) homeLayoutStore().save(person, layout);
    if (dock) saveDockPrefs(dockPerson, { ...loadDockPrefs(dockPerson), pinned: dock });
  }, [layout, dock, person, dockPerson]);

  const unsynced = Object.keys(pending).length > 0;
  return {
    layout, dock,
    warning: unsynced ? writeError : readError ? 'The box could not load Home preferences. Showing this browser’s layout.' : '',
    retry: unsynced && writeError ? () => update(pending) : undefined,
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
  const active = !matchPath(DISPLAY_PATH, pathname) && (enabled || pathname === '/' || pathname.startsWith('/settings'));
  const prefs = useHomePreferencesStore(!mock && principal?.kind === 'person' ? sdk.me.home : undefined, person, active, principal?.id);
  return <HomePreferences.Provider value={prefs}>{children}</HomePreferences.Provider>;
}

export function useHomePreferences() {
  const value = useContext(HomePreferences);
  if (!value) throw new Error('Home preferences need the signed-in shell');
  return value;
}

export function HomePreferencesNote() {
  const { warning, retry } = useHomePreferences();
  return warning ? <p role="status" className="om-note">{warning}{retry && <> <Button size="sm" onClick={retry}>Retry sync</Button></>}</p> : null;
}
