// SPDX-License-Identifier: Apache-2.0
// Runs the sync (G3): pull on open, pull again when the box says something changed (the shared /v1/events stream
// makes the hub data refresh; this follows it), and replay queued changes as soon as the box answers again.
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { AppState } from 'react-native';
import { ApiError } from '../api/types';
import { openLocalDb } from '../device/localDb';
import { useHubData } from '../data';
import { useSignedIn } from '../session';
import { SyncEngine, type Resolution } from './engine';
import { trimApprovals, type InboxCopy, type Saved, type SnapshotKind } from './snapshots';
import { SYNC_DB, SYNC_MIGRATIONS, SyncStore, type Db, type Fields, type LocalRecord, type OutboxEntry } from './store';

export interface SyncState {
  /** False until the local store is open, and on a demo box or when the phone is locked: screens read the box directly then. */
  ready: boolean;
  /** The box answered the last try. False means it is out of reach and changes are queued. */
  online: boolean;
  syncing: boolean;
  /** Phone time (ms) the app last synced fully, per app id. */
  lastSynced: Record<string, number | undefined>;
  counts: Record<string, number>;
  /** Phone time (ms) each read-only copy was taken for the box now in use: Inbox, Needs you, Spaces, Map. */
  saved: Partial<Record<SnapshotKind, number>>;
  outbox: OutboxEntry[];
  /** Changes waiting to be sent. */
  waiting: number;
  conflicts: OutboxEntry[];
  rejected: OutboxEntry[];
  /** Bumps whenever the local copy changes, so lists reload. */
  revision: number;
  syncNow(): Promise<void>;
  /** The copy of one screen's data kept for this box, if any. */
  snapshot<T>(kind: SnapshotKind): Promise<Saved<T> | undefined>;
  /** Keep a copy of what the box showed, for reading when it is out of reach. A failed write is ignored: it is only a copy. */
  saveSnapshot(kind: SnapshotKind, value: unknown): Promise<void>;
  records(appId: string): Promise<LocalRecord[]>;
  record(appId: string, id: string): Promise<LocalRecord | undefined>;
  create(appId: string, fields: Fields): Promise<void>;
  update(appId: string, id: string, fields: Fields): Promise<void>;
  remove(appId: string, id: string): Promise<void>;
  resolve(seq: number, how: Resolution): Promise<void>;
  discard(seq: number): Promise<void>;
}

const Ctx = createContext<SyncState | null>(null);

/** Null outside a SyncProvider (tests, the lock screen): callers fall back to reading the box directly. */
export const useSyncOptional = () => useContext(Ctx);

export function useSync(): SyncState {
  const c = useContext(Ctx);
  if (!c) throw new Error('useSync outside SyncProvider');
  return c;
}

const RELOAD_MIN_MS = 30_000;
const NEAR_NOW_MS = 2_000;
const isOffline = (e?: ApiError) => !!e && (e.code === 'network' || e.code === 'unavailable');

export function SyncProvider({ children, open = openLocalDb }: { children: ReactNode; open?: (id: string, m: typeof SYNC_MIGRATIONS) => Promise<Db> }) {
  const { api, connection } = useSignedIn();
  const { builtinApps, fetchedAt, error, live, inbox, alerts, actions } = useHubData();
  const box = connection.mode === 'live' ? connection.hubUrl : '';
  const [engine, setEngine] = useState<{ engine: SyncEngine; store: SyncStore }>();
  const [online, setOnline] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [view, setView] = useState<Pick<SyncState, 'lastSynced' | 'counts' | 'outbox' | 'saved'>>({ lastSynced: {}, counts: {}, outbox: [], saved: {} });
  const [revision, setRevision] = useState(0);
  const lastPull = useRef(0);
  const [attempt, setAttempt] = useState(0);
  const engineRef = useRef(engine);
  engineRef.current = engine;
  const running = useRef<Promise<void> | undefined>(undefined);
  const appIds = useMemo(() => (builtinApps ?? []).filter((a) => a.state === 'records').map((a) => a.id), [builtinApps]);
  const appKey = appIds.join(',');

  useEffect(() => {
    if (connection.mode !== 'live') return;
    let alive = true;
    open(SYNC_DB, SYNC_MIGRATIONS).then(
      (db) => { if (alive) { const store = new SyncStore(db); setEngine({ store, engine: new SyncEngine(store, api) }); } },
      () => undefined, // locked or no local storage: the app keeps reading the box directly
    );
    return () => { alive = false; setEngine(undefined); };
    // Opening can fail until the session has unlocked the private database: try again after the next hub refresh.
  }, [api, connection.mode, open, attempt]);
  useEffect(() => { if (!engineRef.current) setAttempt((n) => n + 1); }, [fetchedAt]);

  const refreshView = useCallback(async () => {
    if (!engine) return;
    const [outbox, counts, saved] = await Promise.all([engine.store.outbox(), engine.store.counts(), engine.store.snapshotTimes(box)]);
    const lastSynced: Record<string, number | undefined> = {};
    for (const id of appKey ? appKey.split(',') : []) lastSynced[id] = await engine.store.lastSynced(id);
    setView({ outbox, counts, lastSynced, saved: saved as SyncState['saved'] });
    setRevision((n) => n + 1);
  }, [engine, appKey, box]);

  const run = useCallback((pull: boolean): Promise<void> => {
    if (!engine) return Promise.resolve();
    if (running.current) return running.current;
    const work = (async () => {
      setSyncing(true);
      try {
        const sent = await engine.engine.flush();
        if (sent.offline) { setOnline(false); return; }
        if (pull) {
          for (const id of appKey ? appKey.split(',') : []) await engine.engine.pull(id);
          lastPull.current = Date.now();
        }
        setOnline(true);
      } catch (e) {
        if (e instanceof ApiError && (e.code === 'network' || e.code === 'unavailable')) setOnline(false);
        // Anything else (a 403 on one app) leaves that app as it was; the rest synced.
      } finally {
        await refreshView().catch(() => undefined);
        setSyncing(false);
        running.current = undefined;
      }
    })();
    running.current = work;
    return work;
  }, [engine, appKey, refreshView]);

  // Pull on open, and when the hub data refreshed: at most every 30 s, or every 2 s while the event stream is open.
  useEffect(() => {
    if (!engine || fetchedAt === undefined) return;
    const gap = live === 'open' ? NEAR_NOW_MS : RELOAD_MIN_MS;
    if (Date.now() - lastPull.current >= gap) void run(true);
  }, [engine, fetchedAt, live, run, appKey]);

  // The box answered again after a failed refresh: replay the queue now.
  const wasOffline = useRef(false);
  useEffect(() => {
    const off = isOffline(error);
    if (off) { wasOffline.current = true; setOnline(false); }
    else if (wasOffline.current && fetchedAt !== undefined) { wasOffline.current = false; void run(true); }
  }, [error, fetchedAt, run]);

  useEffect(() => {
    const sub = AppState.addEventListener('change', (s) => { if (s === 'active') void run(true); });
    return () => sub.remove();
  }, [run]);

  const saveSnapshot = useCallback(async (kind: SnapshotKind, value: unknown) => {
    if (!engine) return;
    try {
      await engine.store.putSnapshot(box, kind, JSON.stringify(value), Date.now());
    } catch {
      // Only a copy: the screen it came from is unaffected.
    }
  }, [engine, box]);
  const snapshot = useCallback(async <T,>(kind: SnapshotKind) => {
    try {
      return await engine?.store.getSnapshot<T>(box, kind);
    } catch {
      return undefined;
    }
  }, [engine, box]);

  // Keep the box's last Inbox and Needs you data, so both still open when the box is out of reach.
  // Written only after a successful refresh, and only when it differs from what is already kept.
  const lastCopy = useRef<Record<string, string>>({});
  useEffect(() => {
    if (!engine || fetchedAt === undefined || error) return;
    const copies: Array<[SnapshotKind, unknown | undefined]> = [
      ['inbox', inbox || alerts ? ({ inbox, alerts } satisfies InboxCopy) : undefined],
      ['approvals', actions ? trimApprovals(actions) : undefined],
    ];
    for (const [kind, value] of copies) {
      if (value === undefined) continue;
      const text = JSON.stringify(value);
      if (lastCopy.current[`${box}|${kind}`] === text) continue;
      lastCopy.current[`${box}|${kind}`] = text;
      void saveSnapshot(kind, value).then(() => refreshView().catch(() => undefined));
    }
  }, [engine, fetchedAt, error, inbox, alerts, actions, box, saveSnapshot, refreshView]);

  const mutate = useCallback(<A extends unknown[]>(fn: (e: SyncEngine, ...a: A) => Promise<unknown>) => async (...a: A) => {
    if (!engine) throw new Error('Local data is not ready.');
    await fn(engine.engine, ...a);
    await refreshView();
    void run(false); // send it now if the box is reachable; otherwise it stays queued
  }, [engine, refreshView, run]);

  const value = useMemo<SyncState>(() => ({
    ready: !!engine,
    online,
    syncing,
    ...view,
    waiting: view.outbox.filter((e) => e.state === 'pending').length,
    conflicts: view.outbox.filter((e) => e.state === 'conflict'),
    rejected: view.outbox.filter((e) => e.state === 'rejected'),
    revision,
    syncNow: () => run(true),
    snapshot,
    saveSnapshot,
    records: async (appId) => (engine ? engine.store.records(appId) : []),
    record: async (appId, id) => engine?.store.record(appId, id),
    create: mutate((e, appId: string, f: Fields) => e.create(appId, f)),
    update: mutate((e, appId: string, id: string, f: Fields) => e.update(appId, id, f)),
    remove: mutate((e, appId: string, id: string) => e.remove(appId, id)),
    resolve: mutate((e, seq: number, how: Resolution) => e.resolve(seq, how)),
    discard: mutate((e, seq: number) => e.discard(seq)),
  }), [engine, online, syncing, view, revision, run, mutate, snapshot, saveSnapshot]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
