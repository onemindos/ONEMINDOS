// SPDX-License-Identifier: Apache-2.0
import { createContext, useContext, useState, type ReactNode } from 'react';
import { personStorage } from '../data/prefs';

const KEY = 'desktop.spaces-preview';
const PreviewContext = createContext<{ enabled: boolean; setEnabled(enabled: boolean): void }>({
  enabled: false,
  setEnabled() {},
});

export function SpacesPreviewProvider({ person, children }: { person: string; children: ReactNode }) {
  const storage = personStorage(person);
  const [enabled, setEnabled] = useState(() => {
    try { return storage?.getItem(KEY) === 'on'; }
    catch { return false; }
  });
  function update(next: boolean) {
    setEnabled(next);
    try { storage?.setItem(KEY, next ? 'on' : 'off'); }
    catch { /* The preference still applies until reload. */ }
  }
  return <PreviewContext.Provider value={{ enabled, setEnabled: update }}>{children}</PreviewContext.Provider>;
}

export function useSpacesPreview() {
  return useContext(PreviewContext);
}
