// SPDX-License-Identifier: Apache-2.0
import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { ApiError } from '../api/types';
import { noAnswer, type Asked } from '../data/hubState';
import { useSession } from '../session';
import { isLocked } from './browserSession';
import { steadyNow, wallTime } from './steadyClock';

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
  /** When the data currently on screen was fetched (ms since epoch, on the computer's clock as it is set now). */
  fetchedAt: number | undefined;
  /** What became of the requests, on the steady clock (lib/steadyClock.ts): to compare, not to show. */
  asked: Omit<Asked, 'everyMs'>;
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
 * A caller can set `clearOnUnavailable` for a resource that uses 403 or 404 for lost access.
 * That response discards the cached result and its fetch time. Transport errors keep
 * whatever result is still cached. A later transport error cannot mask a refusal,
 * and neither an older success nor an older refusal can undo a newer access result.
 * A 401 signs the user out, unless it says "locked": then the page waits for the unlock (session.tsx), and what the
 * hub had said about the list stays: "locked" is no news about the list.
 * In a window nobody sees it asks once a minute, and again at once when the window comes back into view.
 */
export function usePoll<T>(fn: () => Promise<T>, intervalMs = 10_000, { clearOnUnavailable = false } = {}): Polled<T> {
  const { signOut } = useSession();
  const [data, setData] = useState<T>();
  const [error, setError] = useState<ApiError>();
  const [loading, setLoading] = useState(true);
  const [fetchedAt, setFetchedAt] = useState<number>();
  const unseen = useContext(Unseen);
  const wasUnseen = useRef(unseen);
  const askedAt = useRef(0);
  const [answeredAt, setAnsweredAt] = useState<number>();
  const [missedAt, setMissedAt] = useState<number>();
  const fnRef = useRef(fn);
  fnRef.current = fn;
  const alive = useRef(true);
  // Requests can overlap (interval plus a manual reload) and land out of order.
  // Only a response newer than the last one applied may replace the data.
  const sent = useRef(0);
  const applied = useRef(0);
  const accessResult = useRef(0); // last applied data or definitive refusal for an opted-in resource
  const told = useRef(false); // the hub has said something about the list: the list itself, or an error of its own
  // When each request still on its way was sent. An answer settles the older ones too.
  const waiting = useRef(new Map<number, number>());

  const reload = useCallback(async () => {
    const seq = ++sent.current;
    askedAt.current = steadyNow();
    waiting.current.set(seq, steadyNow());
    const settle = () => {
      applied.current = Math.max(applied.current, seq);
      for (const s of [...waiting.current.keys()]) if (s <= seq) waiting.current.delete(s);
    };
    try {
      const d = await fnRef.current();
      if (!alive.current || seq < applied.current) return;
      settle();
      if (clearOnUnavailable) accessResult.current = seq;
      told.current = true;
      setData(d);
      setError(undefined);
      setFetchedAt(steadyNow());
      setAnsweredAt(steadyNow());
    } catch (e) {
      if (!alive.current) return;
      const err = e instanceof ApiError ? e : new ApiError(0, 'unknown', String(e));
      const refused = clearOnUnavailable && (err.status === 403 || err.status === 404);
      // Keep the normal completion fence. An opted-in refusal must also be applied
      // if only a newer failure, with no later access decision, has settled.
      if (seq < applied.current && (!refused || seq <= accessResult.current)) return;
      settle(); // A newer failure must still fence off older successes.
      if (err.code === 'unauthenticated') {
        if (!isLocked(err)) signOut();
        else if (told.current) return;
      }
      if (refused) {
        accessResult.current = seq;
        setData(undefined);
        setFetchedAt(undefined);
      }
      setError(err);
      if (noAnswer(err)) return setMissedAt(steadyNow());
      told.current = true;
      setAnsweredAt(steadyNow());
    } finally {
      if (alive.current) setLoading(false);
    }
  }, [clearOnUnavailable, signOut]);

  useEffect(() => {
    alive.current = true;
    void reload();
    return () => { alive.current = false; };
  }, [reload, intervalMs]);

  useEffect(() => {
    const back = wasUnseen.current && !unseen;
    wasUnseen.current = unseen;
    if (intervalMs <= 0) return;
    if (back && steadyNow() - askedAt.current >= intervalMs) void reload();
    const id = window.setInterval(() => void reload(), unseen ? Math.max(intervalMs, UNSEEN_MS) : intervalMs);
    return () => window.clearInterval(id);
  }, [reload, intervalMs, unseen]);

  const waitingSince = waiting.current.size ? Math.min(...waiting.current.values()) : undefined;
  return { data, error, loading, fetchedAt: fetchedAt === undefined ? undefined : wallTime(fetchedAt), asked: { fetchedAt, answeredAt, missedAt, waitingSince }, reload };
}
