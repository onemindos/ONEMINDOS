// SPDX-License-Identifier: Apache-2.0
import { useCallback, useLayoutEffect, useRef, useState } from 'react';
import { loadDockPrefs, pin, pinnedIds, saveDockPrefs, unpin, type DockPrefs } from './dockPrefs';

type Change = { personId: string | undefined; prefs: DockPrefs };
const changes = new EventTarget();

/** Notes keeps its saved short ID and both Library routes share the screen's slot. */
export function appDockId(id: string): string {
  const app = id.startsWith('app:') ? id.slice(4) : id;
  return app === 'notes' || app === 'library' ? app : `app:${app}`;
}

export function useDockPrefs(personId: string | undefined) {
  const [state, setState] = useState<Change>(() => ({ personId, prefs: loadDockPrefs(personId) }));
  const latest = useRef(state);
  const prefs = state.personId === personId ? state.prefs : loadDockPrefs(personId);
  useLayoutEffect(() => {
    if (latest.current.personId !== personId) {
      const change = { personId, prefs: loadDockPrefs(personId) };
      latest.current = change;
      setState(change);
    }
    function receive(event: Event) {
      const change = (event as CustomEvent<Change>).detail;
      if (change.personId !== personId) return;
      latest.current = change;
      setState(change);
    }
    changes.addEventListener('change', receive);
    return () => changes.removeEventListener('change', receive);
  }, [personId]);

  const update = useCallback((edit: (current: DockPrefs) => DockPrefs) => {
    const current = latest.current.personId === personId ? latest.current.prefs : loadDockPrefs(personId);
    const next = edit(current);
    if (current === next) return;
    saveDockPrefs(personId, next);
    changes.dispatchEvent(new CustomEvent<Change>('change', { detail: { personId, prefs: next } }));
  }, [personId]);

  return { prefs, update };
}

/** Shared by the dock and the Apps window, using their signed-in person's preferences. */
export function useDockPins(personId: string | undefined) {
  const { prefs, update } = useDockPrefs(personId);
  return {
    isPinned: (id: string) => pinnedIds(prefs).includes(id),
    setPinned: (id: string, pinned: boolean) => update(current => pinned ? pin(current, id) : unpin(current, id)),
  };
}
