// SPDX-License-Identifier: Apache-2.0
// The apps this person opened last, for "Recent" in the OneMind menu. Kept in this browser, one list for each person.
import { useEffect, useMemo, useState } from 'react';
import { personList } from '../../data/prefs';
import { useSignedIn } from '../../session';
import type { WindowIdentity } from '../windowIdentity';
import { routeFor } from '../wm/ScreenRoutes';
import type { RecentApp } from './OneMindMenu';

const LAST = 6;
const RECENT = 'onemind:recent-apps';

function saveRecent(list: ReturnType<typeof personList>, paths: readonly string[], path: string): string[] {
  const next = [...paths.filter(previous => previous !== path), path].slice(-LAST);
  list.save(next);
  window.dispatchEvent(new Event(RECENT));
  return next;
}

/** Catalogue entries that open outside a dashboard window still count as recently used. */
export function rememberCatalogueOpen(person: string, path: string) {
  const list = personList(person, 'apps.recent', LAST);
  const before = list.load();
  if (before.at(-1) !== path) saveRecent(list, before, path);
}

function useRecentList() {
  const { person } = useSignedIn();
  return useMemo(() => personList(person, 'apps.recent', LAST), [person]);
}

/** Paths in most-recent order. Callers still filter them against this person's available apps. */
export function useRecentAppPaths(): readonly string[] {
  const list = useRecentList();
  const [history, setHistory] = useState(() => ({ list, paths: list.load().reverse() }));
  useEffect(() => {
    const read = () => setHistory({ list, paths: list.load().reverse() });
    window.addEventListener(RECENT, read);
    read();
    return () => window.removeEventListener(RECENT, read);
  }, [list]);
  return history.list === list ? history.paths : list.load().reverse();
}

/** An app's own address, without the note, the folder or the tab that was open in it. */
const appPath = (path: string) => /^\/(?:apps|browser)\/[^/?#]+/.exec(path)?.[0] ?? routeFor(path.split(/[?#]/)[0]!)?.screen.path;

export function useRecentApps(front: string | undefined, identify: (path: string) => WindowIdentity): RecentApp[] {
  const list = useRecentList();
  const { person } = useSignedIn();
  const [history, setHistory] = useState(() => ({ person, paths: list.load() }));
  const paths = history.person === person ? history.paths : list.load();
  const now = front && appPath(front);
  useEffect(() => {
    if (!now || now.includes(':')) return;
    if (paths.at(-1) === now) return;
    const stored = list.load();
    const next = stored.at(-1) === now ? stored : saveRecent(list, stored.length ? stored : paths, now);
    setHistory({ person, paths: next });
  }, [now, list, paths, person]);
  // Only what the person may still open has a name here.
  return paths.flatMap(path => {
    const { title } = identify(path);
    return title && routeFor(path) ? [{ path, title }] : [];
  }).reverse();
}
