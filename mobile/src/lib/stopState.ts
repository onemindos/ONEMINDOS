// SPDX-License-Identifier: Apache-2.0
// N2: whether a Stop is active, as far as this phone has read it. The Stop sheet's provider (G1c, #1532) is the
// one writer: `setStopActive(active.length > 0)` after each read, and `undefined` when it has not read yet or the
// person may not list Stops. Until it writes, the status surfaces simply do not claim a Stop state.
import { useSyncExternalStore } from 'react';

let current: boolean | undefined;
const listeners = new Set<() => void>();

export function setStopActive(next: boolean | undefined): void {
  if (next === current) return;
  current = next;
  listeners.forEach((l) => l());
}

export function useStopActive(): boolean | undefined {
  return useSyncExternalStore(
    (l) => { listeners.add(l); return () => { listeners.delete(l); }; },
    () => current,
    () => current,
  );
}
