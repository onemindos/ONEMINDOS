// SPDX-License-Identifier: Apache-2.0
// The apps this person opened last, for "Recent" in the OneMind menu. Kept in this browser, one list for each person.
import { useEffect, useMemo, useState } from 'react';
import { personList } from '../../data/prefs';
import { useSignedIn } from '../../session';
import type { WindowIdentity } from '../windowIdentity';
import { routeFor } from '../wm/ScreenRoutes';
import type { RecentApp } from './OneMindMenu';

const LAST = 6;
/** An app's own address, without the note, the folder or the tab that was open in it. */
const appPath = (path: string) => /^\/apps\/[^/?#]+/.exec(path)?.[0] ?? routeFor(path.split(/[?#]/)[0]!)?.screen.path;

export function useRecentApps(front: string | undefined, identify: (path: string) => WindowIdentity): RecentApp[] {
  const { person } = useSignedIn();
  const list = useMemo(() => personList(person, 'apps.recent', LAST), [person]);
  const [paths, setPaths] = useState(() => list.load());
  const now = front && appPath(front);
  useEffect(() => {
    if (!now || now.includes(':')) return;
    setPaths(before => {
      if (before.at(-1) === now) return before;
      const next = [...before.filter(path => path !== now), now].slice(-LAST);
      list.save(next);
      return next;
    });
  }, [now, list]);
  // Only what the person may still open has a name here.
  return paths.flatMap(path => {
    const { title } = identify(path);
    return title && routeFor(path) ? [{ path, title }] : [];
  }).reverse();
}
