// SPDX-License-Identifier: Apache-2.0
// P2: the quick actions' own settings, kept on this phone only (the OS secure store, like the rest of this phone's
// local state): pinned and hidden chips, "keep my quick actions fixed", and how often each chip was opened in each
// window. Nothing here leaves the phone.
import * as SecureStore from 'expo-secure-store';
import { useCallback, useEffect, useState } from 'react';
import { bumpHabit, type ChipId, type QuickContext, type Window } from './quickActions';

const KEY = 'onemind.quick.v1';

export interface QuickPrefs {
  pinned: ChipId[];
  hidden: ChipId[];
  fixed: boolean;
  habits: NonNullable<QuickContext['habits']>;
}

const EMPTY: QuickPrefs = { pinned: [], hidden: [], fixed: false, habits: {} };

export function parsePrefs(raw: string | null): QuickPrefs {
  try {
    const v = JSON.parse(raw ?? '') as Partial<QuickPrefs>;
    const list = (x: unknown) => (Array.isArray(x) ? x.filter((i): i is ChipId => typeof i === 'string') : []);
    return { pinned: list(v.pinned), hidden: list(v.hidden), fixed: v.fixed === true, habits: typeof v.habits === 'object' && v.habits ? v.habits : {} };
  } catch {
    return EMPTY;
  }
}

export function useQuickPrefs() {
  const [prefs, setPrefs] = useState<QuickPrefs>(EMPTY);
  useEffect(() => {
    let live = true;
    void SecureStore.getItemAsync(KEY).then((raw) => live && setPrefs(parsePrefs(raw)), () => undefined);
    return () => {
      live = false;
    };
  }, []);
  const update = useCallback((fn: (p: QuickPrefs) => QuickPrefs) => {
    setPrefs((cur) => {
      const next = fn(cur);
      void SecureStore.setItemAsync(KEY, JSON.stringify(next)).catch(() => undefined);
      return next;
    });
  }, []);
  return {
    prefs,
    pin: (id: ChipId) => update((p) => ({ ...p, pinned: [...p.pinned.filter((x) => x !== id), id], hidden: p.hidden.filter((x) => x !== id) })),
    unpin: (id: ChipId) => update((p) => ({ ...p, pinned: p.pinned.filter((x) => x !== id) })),
    hide: (id: ChipId) => update((p) => ({ ...p, hidden: [...p.hidden.filter((x) => x !== id), id], pinned: p.pinned.filter((x) => x !== id) })),
    unhideAll: () => update((p) => ({ ...p, hidden: [] })),
    setFixed: (fixed: boolean) => update((p) => ({ ...p, fixed })),
    used: (win: Window, id: ChipId) => update((p) => ({ ...p, habits: bumpHabit(p.habits, win, id) })),
  };
}
