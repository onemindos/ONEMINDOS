// SPDX-License-Identifier: Apache-2.0
import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { ApiError } from '../api/types';
import { useSession } from '../session';
import { isLocked } from './browserSession';

/** A clock that ticks every `ms`, so "last seen Ns ago" keeps counting up. */
export function useNow(ms = 1000): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), ms);
    return () => window.clearInterval(id);
  }, [ms]);
  return now;
}

export interface Polled<T> {
  data: T | undefined;
  error: ApiError | undefined;
  loading: boolean;
  /** When the data currently on screen was fetched (ms since epoch). */
  fetchedAt: number | undefined;
  reload: () => Promise<void>;
}

/** True inside a window nobody can see now. It stays as it is, but asks the hub less often (usePoll). */
export const Unseen = createContext(false);
/** How often it still asks. */
export const UNSEEN_MS = 60_000;

/**
 * Fetch now and every `intervalMs` (heartbeats arrive every 10 s, §1).
 * On error the previous data is KEPT but `error` is set, so screens can say
 * "could not refresh, showing data from N s ago" instead of pretending.
 * A 401 signs the user out, unless it says "locked": then the page waits for the unlock (session.tsx).
 * In a window nobody sees it asks once a minute, and again at once when the window comes back into view.
 */
export function usePoll<T>(fn: () => Promise<T>, intervalMs = 10_000): Polled<T> {
  const { signOut } = useSession();
  const [data, setData] = useState<T>();
  const [error, setError] = useState<ApiError>();
  const [loading, setLoading] = useState(true);
  const [fetchedAt, setFetchedAt] = useState<number>();
  const unseen = useContext(Unseen);
  const wasUnseen = useRef(unseen);
  const askedAt = useRef(0);
  const fnRef = useRef(fn);
  fnRef.current = fn;
  const alive = useRef(true);
  // Requests can overlap (interval plus a manual reload) and land out of order.
  // Only a response newer than the last one applied may replace the data.
  const sent = useRef(0);
  const applied = useRef(0);

  const reload = useCallback(async () => {
    const seq = ++sent.current;
    askedAt.current = Date.now();
    try {
      const d = await fnRef.current();
      if (!alive.current || seq < applied.current) return;
      applied.current = seq;
      setData(d);
      setError(undefined);
      setFetchedAt(Date.now());
    } catch (e) {
      if (!alive.current || seq < applied.current) return;
      applied.current = seq; // A newer failure must also fence off older successes.
      const err = e instanceof ApiError ? e : new ApiError(0, 'unknown', String(e));
      if (err.code === 'unauthenticated' && !isLocked(err)) signOut();
      setError(err);
    } finally {
      if (alive.current) setLoading(false);
    }
  }, [signOut]);

  useEffect(() => {
    alive.current = true;
    void reload();
    return () => { alive.current = false; };
  }, [reload, intervalMs]);

  useEffect(() => {
    const back = wasUnseen.current && !unseen;
    wasUnseen.current = unseen;
    if (intervalMs <= 0) return;
    if (back && Date.now() - askedAt.current >= intervalMs) void reload();
    const id = window.setInterval(() => void reload(), unseen ? Math.max(intervalMs, UNSEEN_MS) : intervalMs);
    return () => window.clearInterval(id);
  }, [reload, intervalMs, unseen]);

  return { data, error, loading, fetchedAt, reload };
}
