// SPDX-License-Identifier: Apache-2.0
// The asset values for the Map tab: one `GET /v1/events?types=asset.*` stream through the gateway (never NATS), kept in
// memory. When the connection drops the last map stays on screen and every label keeps counting its age.
// The gateway does not replay removals on reconnect (eventstream.py), so each new connection's snapshot is collected
// into a fresh map and swapped in when `stream.snapshot` arrives: an asset removed meanwhile disappears.
import { useCallback, useEffect, useRef, useState } from 'react';
import { AppState } from 'react-native';
import { OP } from '../api/client';
import type { HubEvent } from '../api/types';
import { useSignedIn } from '../session';
import type { Saved } from '../sync/snapshots';
import { useSyncOptional } from '../sync/SyncProvider';
import { EventStream, type StreamState } from './events';
import { applyAssetEvent, type AssetMap } from './map';

export interface AssetFeed {
  assets: AssetMap;
  state: StreamState | 'off';
  /** The current connection's snapshot arrived, so an empty map can mean "no assets" (see `store`). */
  ready: boolean;
  /** The gateway's asset store (`stream.snapshot` data.state): only `ready` means an empty map is really empty. */
  store?: string;
  /** The snapshot's count differs from the values received: the map may be missing some. */
  incomplete: boolean;
  /** G3b: set when `assets` is the copy saved on this phone (the box has not answered yet in this run), not live values. */
  savedAt?: number;
}

export function hasLiveAssetSnapshot(feed: AssetFeed): boolean {
  return feed.state === 'open' && feed.ready && feed.store === 'ready' && !feed.incomplete;
}

/** Keep a copy of the map at most this often. */
export const MAP_SAVE_EVERY_MS = 15_000;

export function useAssets(): AssetFeed {
  const { api, features } = useSignedIn();
  const [feed, setFeed] = useState<AssetFeed & { hasConfirmedSnapshot: boolean }>({
    assets: {}, state: 'off', ready: false, incomplete: false, hasConfirmedSnapshot: false,
  });
  // G3b: the last map the box showed is kept on the phone, so the Map opens with it (ages counting) when the box is out of reach.
  const sync = useSyncOptional();
  const syncReady = !!sync?.ready;
  const syncRef = useRef(sync);
  syncRef.current = sync;
  const [saved, setSaved] = useState<Saved<AssetMap>>();
  const lastSave = useRef<{ assets: AssetMap; at: number } | undefined>(undefined);
  const pendingSnapshot = useRef<AssetMap | undefined>(undefined);
  const saveMap = useCallback((assets: AssetMap) => {
    const store = syncRef.current;
    if (!store?.ready || lastSave.current?.assets === assets) return;
    if (pendingSnapshot.current === assets) pendingSnapshot.current = undefined;
    lastSave.current = { assets, at: Date.now() };
    void store.saveSnapshot('map', assets);
  }, []);
  useEffect(() => {
    // SQLite may open after the stream drops. The pending snapshot still replaces the saved copy.
    const assets = pendingSnapshot.current;
    if (syncReady && assets) saveMap(assets);
  }, [saveMap, syncReady]);
  // A successful empty snapshot supersedes anything older in storage, even on a later reconnect.
  const showSaved = !feed.hasConfirmedSnapshot && (feed.incomplete || Object.keys(feed.assets).length === 0);
  useEffect(() => {
    if (!syncReady || !showSaved) return;
    let alive = true;
    void syncRef.current?.snapshot<AssetMap>('map').then((c) => { if (alive) setSaved(c); });
    return () => { alive = false; };
  }, [syncReady, showSaved]);
  const snapshotLive = hasLiveAssetSnapshot(feed);
  useEffect(() => {
    const previous = lastSave.current;
    if (!snapshotLive || !syncReady || previous?.assets === feed.assets) return;
    // The newest values are always saved: a change inside the quiet period is written when it ends.
    const wait = Math.max(0, (previous?.at ?? 0) + MAP_SAVE_EVERY_MS - Date.now());
    const timer = setTimeout(() => {
      // A confirmed empty snapshot may already have replaced this queued copy.
      if (lastSave.current === previous) saveMap(feed.assets);
    }, wait);
    return () => clearTimeout(timer);
  }, [feed.assets, saveMap, snapshotLive, syncReady]);

  useEffect(() => {
    const ep = features.has(OP.events) ? api.eventsEndpoint() : undefined;
    if (!ep) {
      setFeed((f) => ({ ...f, state: 'off' }));
      return;
    }
    let live: AssetMap = {};
    let incoming: AssetMap | undefined; // this connection's snapshot while it arrives
    let received = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const flush = () => {
      timer = undefined;
      setFeed((f) => ({ ...f, assets: live }));
    };
    const stream = new EventStream({
      url: ep.url,
      bearer: ep.bearer,
      refresh: ep.refresh,
      types: ['asset.*'],
      onEvent: (e: HubEvent) => {
        if (e.type === 'stream.snapshot') {
          const d = (e.data ?? {}) as { count?: unknown; state?: unknown };
          const complete = typeof d.count !== 'number' || d.count === received;
          const store = typeof d.state === 'string' ? d.state : undefined;
          const confirmed = store === 'ready' && complete;
          if (confirmed) {
            live = incoming ?? {};
            if (pendingSnapshot.current || Object.keys(live).length === 0) {
              // A newer confirmed snapshot replaces any pending clear while storage opens.
              pendingSnapshot.current = live;
              saveMap(live);
            }
          } else if (incoming && (store === 'ready' || store === undefined) && Object.keys(live).length === 0) {
            // Valid values in a partial or older snapshot can fill an otherwise blank map.
            live = incoming;
          }
          incoming = undefined;
          received = 0;
          if (timer !== undefined) clearTimeout(timer);
          timer = undefined;
          const assets = live;
          setFeed((f) => ({
            ...f, assets, ready: true, store, incomplete: !complete,
            hasConfirmedSnapshot: f.hasConfirmedSnapshot || confirmed,
          }));
          return;
        }
        if (e.type === 'asset.value' && e.data?.snapshot === true) {
          if (!incoming) {
            incoming = {};
            received = 0;
          }
          received++;
          incoming = applyAssetEvent(incoming, e);
          return;
        }
        const next = applyAssetEvent(live, e);
        if (next === live) return;
        live = next;
        if (timer === undefined) timer = setTimeout(flush, 250); // a burst of values is one render
      },
      onState: (st) => {
        if (st !== 'open') {
          incoming = undefined; // a half-received snapshot is dropped
          received = 0;
        }
        setFeed((f) => ({ ...f, state: st, ready: st === 'open' && f.ready }));
      },
    });
    if (AppState.currentState !== 'background') stream.start();
    const sub = AppState.addEventListener('change', (s) => (s === 'active' ? stream.start() : stream.stop()));
    return () => {
      sub.remove();
      stream.stop();
      if (timer !== undefined) clearTimeout(timer);
    };
  }, [api, features, saveMap]);

  return showSaved && saved ? { ...feed, assets: saved.value, savedAt: saved.savedAt } : feed;
}
