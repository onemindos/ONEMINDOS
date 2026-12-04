// SPDX-License-Identifier: Apache-2.0
// Small phone-side signals that no box route carries: the person is holding the disc to talk, Legacy's answer is
// streaming, a Move to OneMind job is running, and whether the OneMind sheet is open. The Ask tab (#1524), the
// talk view and the Move to OneMind importer call these setters; the disc and sheet read them. Nothing here is
// persisted or invented: with nobody calling a setter, the disc simply never shows that state.
import { useSyncExternalStore } from 'react';

export interface DiscBusState {
  listening: boolean;
  answering: boolean;
  /** Legacy's audio is playing (a tap on the disc silences it). */
  speaking: boolean;
  /** 0..1 of items verified; undefined when no move runs. */
  movingIn: number | undefined;
  movingKind: string | undefined;
  /** The OneMind sheet is open (tapping the disc again closes it). */
  sheetOpen: boolean;
  /** Words typed in the sheet's Ask box that became "Ask Legacy": the Ask tab (#1524) starts its question from them. */
  askDraft: string | undefined;
  /** A stamp set when something other than the red Stop (the talk view, on a spoken stop word) asks for the Stop sheet. */
  stopRequest: number | undefined;
}

const initial: DiscBusState = { listening: false, answering: false, speaking: false, movingIn: undefined, movingKind: undefined, sheetOpen: false, askDraft: undefined, stopRequest: undefined };
let state = initial;
const listeners = new Set<() => void>();

export function setDiscBus(patch: Partial<DiscBusState>): void {
  const next = { ...state, ...patch };
  if ((Object.keys(next) as Array<keyof DiscBusState>).every((k) => next[k] === state[k])) return;
  state = next;
  listeners.forEach((l) => l());
}

export function getDiscBus(): DiscBusState {
  return state;
}

/** Tests and sign-out: forget everything. */
export function resetDiscBus(): void {
  state = initial;
  listeners.forEach((l) => l());
}

const subscribe = (l: () => void) => {
  listeners.add(l);
  return () => void listeners.delete(l);
};

export function useDiscBus(): DiscBusState {
  return useSyncExternalStore(subscribe, getDiscBus, getDiscBus);
}
