// SPDX-License-Identifier: Apache-2.0
// Which desktop this person sees. On a real hub the Spaces desktop is the default; a person who
// prefers the classic layout switches back in Settings > Desktop, and the choice is saved on the
// box in their Spaces document (`classic_desktop`), so it follows them to every browser. A browser
// with no hub (the demo) has nowhere to save it on a box, so it keeps the classic layout unless the
// person turns Spaces on, remembered in this browser only.
import { createContext, useContext, useState, type ReactNode } from 'react';
import { matchPath, useLocation } from 'react-router';
import { personStorage } from '../data/prefs';
import { useGateway } from '../lib/gateway';
import { useSignedIn } from '../session';
import { DISPLAY_PATH } from '../screens/display/screen';
import { useSpaces } from './spaces/useSpaces';

const KEY = 'desktop.spaces-preview';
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
  // The last answer from the box stays in force while the document reads again after a save.
  // A hub that returns something that is not a Spaces document leaves the classic layout.
  const valid = !!store.doc && Array.isArray(store.doc.spaces);
  const fromHub = valid ? !store.doc!.classic_desktop : undefined;
  const [held, setHeld] = useState(fromHub);
  if (fromHub !== undefined && held !== fromHub) setHeld(fromHub);
  const enabled = mock ? local : held ?? false;
  function update(next: boolean) {
    if (mock) {
      setLocal(next);
      try { storage?.setItem(KEY, next ? 'on' : 'off'); }
      catch { /* The choice still applies until reload. */ }
      return;
    }
    store.update(doc => doc.classic_desktop === !next ? doc : { ...doc, classic_desktop: !next });
  }
  // Wait for the hub's answer so the desktop does not flash the classic layout first. A hub that
  // cannot answer leaves the classic layout.
  const waiting = !mock && !onDisplay && held === undefined && !store.doc && !store.error;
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
