// SPDX-License-Identifier: Apache-2.0
// Which desktop this person sees. On a real hub the Spaces desktop is the default; a person who
// prefers the classic layout switches back in Settings > Desktop, and the choice is saved on the
// box in their Spaces document (`classic_desktop`), so it follows them to every browser. A browser
// with no hub (the demo) has nowhere to save it on a box, so it keeps the classic layout unless the
// person turns Spaces on, remembered in this browser only.
import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import { matchPath, useLocation } from 'react-router';
import { personStorage } from '../data/prefs';
import { useGateway } from '../lib/gateway';
import { useSignedIn } from '../session';
import { DISPLAY_PATH } from '../screens/display/screen';
import { useSpaces } from './spaces/useSpaces';

const KEY = 'desktop.spaces-preview';
/** How long a page waits for the box to say which desktop this person chose, before it opens the Spaces desktop. */
export const CHOICE_WAIT_MS = 1_000;
type Store = ReturnType<typeof useSpaces>;
const DesktopContext = createContext<{ enabled: boolean; setEnabled(enabled: boolean): void }>({
  enabled: false,
  setEnabled() {},
});
/** The person's Spaces document, held once for the whole shell. */
export const SpacesStoreContext = createContext<Store | null>(null);

export function SpacesDesktopProvider({ person, children }: { person: string; children: ReactNode }) {
  const { token, mock } = useSignedIn();
  const sdk = useGateway(token);
  const { pathname } = useLocation();
  // A wall display reads its own pinned Space and never waits for, or reads, the desktop choice.
  const onDisplay = !!matchPath(DISPLAY_PATH, pathname);
  const store = useSpaces(mock || onDisplay ? undefined : sdk.me.spaces);
  const storage = personStorage(person);
  const [local, setLocal] = useState(() => {
    try { return storage?.getItem(KEY) === 'on'; }
    catch { return false; }
  });
  // Until the box confirms a classic preference, keep the Spaces shell and its Stop bar available.
  const enabled = mock ? local : store.doc?.classic_desktop !== true;
  // Changing the desktop mounts the page anew and loses what was typed, so the first answer is worth a moment. Only a
  // moment: a box that refuses, or says nothing, gets the Spaces shell with its Stop bar.
  const [waiting, setWaiting] = useState(!mock && !onDisplay);
  if (waiting && (mock || onDisplay || store.doc || store.error)) setWaiting(false);
  useEffect(() => {
    if (!waiting) return;
    const timer = window.setTimeout(() => setWaiting(false), CHOICE_WAIT_MS);
    return () => window.clearTimeout(timer);
  }, [waiting]);
  function update(next: boolean) {
    if (mock) {
      setLocal(next);
      try { storage?.setItem(KEY, next ? 'on' : 'off'); }
      catch { /* The choice still applies until reload. */ }
      return;
    }
    store.update(doc => doc.classic_desktop === !next ? doc : { ...doc, classic_desktop: !next });
  }
  return <SpacesStoreContext.Provider value={store}>
    <DesktopContext.Provider value={{ enabled, setEnabled: update }}>
      {waiting ? <p role="status">Opening your desktop…</p> : children}
    </DesktopContext.Provider>
  </SpacesStoreContext.Provider>;
}

export function useSpacesDesktop() {
  const desktop = useContext(DesktopContext);
  const store = useContext(SpacesStoreContext);
  return { ...desktop, store };
}
