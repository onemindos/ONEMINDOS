// SPDX-License-Identifier: Apache-2.0
// P1: reads the box once for the disc and sheet: the kill switch, the scoped Stops (#1532) and the hub mode, next to
// what the shared hub data already holds (actions, alerts, last error). It reads again whenever the hub data
// refreshes, which the open events stream (G3) triggers, so the disc is event-driven and never polls on its own.
// A read that fails keeps the last good answer; nothing is guessed.
import { useEffect, useMemo, useState } from 'react';
import { OP, type OneMindApi } from '../api/client';
import type { KillSwitch } from '../api/types';
import { useHubData } from '../data';
import { formatAgo } from '../lib/time';
import { useSignedIn } from '../session';
import { useDiscBus } from './discBus';
import { discState, type DiscDetail, type DiscSignals, type DiscState } from './discState';
import { agentTasks, discSignals, stopLabel, type ModeState, type StopRow } from './signals';

/** Routes that land with the Stop and mode PR (#1532); the disc feature-detects them and works without. */
const STOP_LIST = 'GET /v1/stop';
const MODE_GET = 'GET /v1/instance/mode';

type Optional = { stops?: () => Promise<StopRow[]>; mode?: () => Promise<ModeState> };

export interface Disc {
  state: DiscState;
  signals: DiscSignals;
  detail: DiscDetail;
  kill?: KillSwitch;
  stops: StopRow[];
  /** The last time the phone heard from the box, in words; undefined before the first answer. */
  lastSynced?: string;
}

export function useDisc(): Disc {
  const hub = useHubData();
  const { api, features } = useSignedIn();
  const bus = useDiscBus();
  const [kill, setKill] = useState<KillSwitch>();
  const [stops, setStops] = useState<StopRow[]>([]);
  const [mode, setMode] = useState<ModeState>();

  useEffect(() => {
    let live = true;
    const extra = api as OneMindApi & Optional;
    if (features.has(OP.killSwitch)) void api.killSwitch().then((k) => live && setKill(k), () => undefined);
    if (features.has(STOP_LIST) && extra.stops) void extra.stops().then((r) => live && setStops(r), () => undefined);
    if (features.has(MODE_GET) && extra.mode) void extra.mode().then((m) => live && setMode(m), () => undefined);
    return () => {
      live = false;
    };
  }, [api, features, hub.fetchedAt]);

  return useMemo(() => {
    const now = Date.now();
    const box = { actions: hub.actions, alerts: hub.alerts, error: hub.error, kill, stops, mode };
    const signals = discSignals(box, bus, now);
    const lastSynced = hub.fetchedAt ? formatAgo(Math.max(0, Math.floor((now - hub.fetchedAt) / 1000))) : undefined;
    const detail: DiscDetail = {
      stopLabel: stopLabel(box),
      lastSynced,
      aiTasks: agentTasks(hub.actions).length,
      movingKind: bus.movingKind,
    };
    return { state: discState(signals), signals, detail, kill, stops, lastSynced };
  }, [hub.actions, hub.alerts, hub.error, hub.fetchedAt, kill, stops, mode, bus]);
}
