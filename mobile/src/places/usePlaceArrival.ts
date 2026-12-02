// SPDX-License-Identifier: Apache-2.0
// Reads the box's places and works out where the phone is. Position is read only while OneMind is open
// (the phone's location module has no background mode), only for places the person opted in, and only compared on the phone.
import { useCallback, useEffect, useRef, useState } from 'react';
import { AppState } from 'react-native';
import type { GeoSite } from '../api/types';
import { currentPosition, requestLocationPermission } from '../device/location';
import { connectionPath } from '../lib/path';
import { useSignedIn } from '../session';
import { parseTag, resolveArrival, sitesAt, type Arrival } from './arrival';
import { loadPlaces, savePlaces, type PlaceMemory } from './store';

export const FENCE_CHECK_MS = 60_000;

export interface PlaceArrival {
  sites?: GeoSite[];
  arrival?: Arrival;
  /** The place the phone was at before it left (for "Still waiting at ..."). */
  lastSite?: GeoSite;
  watch: string[];
  /** A short problem the person can act on (location off, tag unknown), or undefined. */
  note?: string;
  readTag(text: string): boolean;
  leave(): void;
  setWatch(siteId: string, on: boolean): Promise<void>;
}

export function usePlaceArrival(): PlaceArrival {
  const { api, connection } = useSignedIn();
  const [sites, setSites] = useState<GeoSite[]>();
  const [memory, setMemory] = useState<PlaceMemory>({ watch: [] });
  const [fenced, setFenced] = useState<string>();
  const [note, setNote] = useState<string>();
  const last = useRef<GeoSite | undefined>(undefined);

  useEffect(() => {
    let live = true;
    void loadPlaces().then((m) => live && setMemory(m));
    // A box without places or Spaces shows no card; a failed read is the same as none, never made-up places.
    void Promise.resolve(api.sites?.()).then((v) => live && setSites(v ?? []), () => live && setSites([]));
    return () => void (live = false);
  }, [api]);

  const watching = memory.watch.join(',');
  useEffect(() => {
    if (!sites?.length || !memory.watch.length) {
      setFenced(undefined);
      return;
    }
    let live = true;
    const check = async () => {
      if (AppState.currentState !== 'active') return;
      try {
        const here = sitesAt(sites.filter((s) => memory.watch.includes(s.id)), await currentPosition());
        if (!live) return;
        setFenced(here[0]?.id);
        setNote(undefined);
      } catch (e) {
        if (live) setNote(e instanceof Error ? e.message : 'Could not read your location.');
      }
    };
    void check();
    const timer = setInterval(() => void check(), FENCE_CHECK_MS);
    const app = AppState.addEventListener('change', (s) => s === 'active' && void check());
    return () => {
      live = false;
      clearInterval(timer);
      app.remove();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sites, watching]);

  const arrival = sites ? resolveArrival({ sites, path: connectionPath(connection?.hubUrl ?? '').kind, tag: memory.tag, fenced, now: Date.now() }) : undefined;
  if (arrival) last.current = arrival.site;

  const readTag = useCallback((text: string) => {
    const siteId = parseTag(text);
    const site = sites?.find((s) => s.id === siteId);
    if (!siteId || !site) {
      setNote(siteId ? 'This tag is for a place your box does not have.' : 'That is not a OneMind place tag.');
      return false;
    }
    const next = { ...memory, tag: { siteId, at: Date.now() } };
    setMemory(next);
    setNote(undefined);
    void savePlaces(next);
    return true;
  }, [sites, memory]);

  const leave = useCallback(() => {
    const next = { ...memory, tag: undefined };
    setMemory(next);
    setFenced(undefined);
    void savePlaces(next);
  }, [memory]);

  const setWatch = useCallback(async (siteId: string, on: boolean) => {
    if (on) {
      const state = await requestLocationPermission().catch(() => 'Denied');
      if (state !== 'Allowed') {
        setNote('Location is off for OneMind, so it cannot notice a place. Turn it on in the phone settings.');
        return;
      }
    }
    const watch = on ? [...new Set([...memory.watch, siteId])] : memory.watch.filter((x) => x !== siteId);
    const next = { ...memory, watch };
    setMemory(next);
    setNote(undefined);
    await savePlaces(next);
  }, [memory]);

  return { sites, arrival, lastSite: arrival ? undefined : last.current, watch: memory.watch, note, readTag, leave, setWatch };
}
