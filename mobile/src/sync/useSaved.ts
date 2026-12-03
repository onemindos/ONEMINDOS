// SPDX-License-Identifier: Apache-2.0
// G3b: the saved copies a screen may fall back to. A copy is offered only when this run of the app has never reached the
// box (no refresh ever succeeded) and the box is failing now; after one successful refresh the app's own in-memory data
// is already the freshest it has, and it keeps it with its age. The copy is for reading only.
import { useEffect, useState } from 'react';
import type { Action } from '../api/types';
import { useHubData } from '../data';
import { formatAgo } from '../lib/time';
import type { InboxCopy, Saved, SnapshotKind } from './snapshots';
import { useSyncOptional } from './SyncProvider';

/** One saved copy for the box in use, loaded when `wanted` is true. Undefined while loading, when there is none, and outside a SyncProvider. */
export function useSavedCopy<T>(kind: SnapshotKind, wanted: boolean): Saved<T> | undefined {
  const sync = useSyncOptional();
  const ready = !!sync?.ready;
  const snapshot = sync?.snapshot;
  const [copy, setCopy] = useState<Saved<T>>();
  useEffect(() => {
    if (!wanted || !ready || !snapshot) {
      setCopy(undefined);
      return;
    }
    let alive = true;
    void snapshot<T>(kind).then((c) => { if (alive) setCopy(c); });
    return () => { alive = false; };
  }, [wanted, ready, snapshot, kind]);
  return copy;
}

/** The box has never answered in this run and is failing now. */
export function useColdOffline(): boolean {
  const { fetchedAt, error } = useHubData();
  return fetchedAt === undefined && !!error;
}

export const useSavedInbox = () => useSavedCopy<InboxCopy>('inbox', useColdOffline());
export const useSavedApprovals = () => useSavedCopy<Action[]>('approvals', useColdOffline());

/** "Saved on this phone 5m ago." for a copy, with the same age words as the rest of the app. */
export const savedLine = (savedAt: number, now = Date.now()): string => `Saved on this phone ${formatAgo(Math.max(0, Math.floor((now - savedAt) / 1000)))}.`;
