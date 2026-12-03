// SPDX-License-Identifier: Apache-2.0
// N2: "open the Stop hold sheet" as a request any surface can make before the sheet exists on screen (a tile tap
// that cold-starts the app). The sheet's owner subscribes; a request made earlier waits up to a minute and is
// then dropped, so an old tap never pops the sheet later. This only OPENS the sheet. The hold inside it, and the
// owner's rights, decide whether anything stops.
const WAIT_MS = 60_000;
const listeners = new Set<() => void>();
let waitingSince: number | undefined;

export function requestStopSheet(now = Date.now()): void {
  if (listeners.size === 0) {
    waitingSince = now;
    return;
  }
  waitingSince = undefined;
  [...listeners].forEach((l) => l());
}

/** Subscribe the sheet's owner. Returns the unsubscribe. A request that arrived in the last minute is delivered now. */
export function onStopSheetRequested(listener: () => void, now = Date.now()): () => void {
  listeners.add(listener);
  if (waitingSince !== undefined) {
    const fresh = now - waitingSince <= WAIT_MS;
    waitingSince = undefined;
    if (fresh) listener();
  }
  return () => { listeners.delete(listener); };
}

/** For tests. */
export function resetStopIntent(): void {
  listeners.clear();
  waitingSince = undefined;
}
