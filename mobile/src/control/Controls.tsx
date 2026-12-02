// SPDX-License-Identifier: Apache-2.0
// G1c/G1d: one place that reads the box's mode and its active Stops for the top bar, so every tab shows the same
// state and the box is asked once, not once per tab. The box, never a guess on the phone, confirms each change:
// after every write the phone reads the state back.
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { AppState } from 'react-native';
import type { ModeChange, ModeState, StopView } from '../api/types';
import { ApiError } from '../api/types';
import { requestError } from '../lib/manage';
import { useSignedIn } from '../session';
import { modeAccess, type ModeAccess } from './modes';
import { activeStops, stopAccess, type StopAccess } from './stop';

/** How often the top bar re-reads the mode and the Stops while the app is open. */
export const CONTROLS_POLL_MS = 15_000;

export interface Controls {
  modeAccess: ModeAccess;
  mode?: ModeState;
  /** The last read failed; `mode` still holds the last good answer, if any. */
  modeError?: ApiError;
  modeBusy: boolean;
  modeMessage?: string;
  setMode(next: ModeChange): Promise<void>;
  stopAccess: StopAccess;
  stops?: StopView[];
  stopsError?: ApiError;
  active: StopView[];
  reloadStops(): Promise<void>;
  stopOpen: boolean;
  modesOpen: boolean;
  openStop(): void;
  openModes(): void;
  close(): void;
}

const Ctx = createContext<Controls | null>(null);

export function useControls(): Controls {
  const c = useContext(Ctx);
  if (!c) throw new Error('useControls outside ControlsProvider');
  return c;
}

export function ControlsProvider({ children, pollMs = CONTROLS_POLL_MS }: { children: ReactNode; pollMs?: number }) {
  const { api, features, principal } = useSignedIn();
  const mAccess = modeAccess(principal, features);
  const sAccess = stopAccess(principal, features);
  const [mode, setModeState] = useState<ModeState>();
  const [modeError, setModeError] = useState<ApiError>();
  const [modeBusy, setModeBusy] = useState(false);
  const [modeMessage, setModeMessage] = useState<string>();
  const [stops, setStops] = useState<StopView[]>();
  const [stopsError, setStopsError] = useState<ApiError>();
  const [open, setOpen] = useState<'stop' | 'modes' | undefined>();
  const modeWrite = useRef(false);

  const reloadMode = useCallback(async () => {
    if (mAccess === 'unsupported' || !api.mode) return;
    try {
      setModeState(await api.mode());
      setModeError(undefined);
    } catch (e) {
      setModeError(e instanceof ApiError ? e : new ApiError(0, 'unknown', String(e)));
    }
  }, [api, mAccess]);

  // Only the owner may list Stops (the hub answers 403 to anyone else), so nobody else asks.
  const reloadStops = useCallback(async () => {
    if (sAccess !== 'owner' || !api.stops) return;
    try {
      setStops(await api.stops());
      setStopsError(undefined);
    } catch (e) {
      setStopsError(e instanceof ApiError ? e : new ApiError(0, 'unknown', String(e)));
    }
  }, [api, sAccess]);

  useEffect(() => {
    const tick = () => {
      if (AppState.currentState === 'background') return;
      void reloadMode();
      void reloadStops();
    };
    tick();
    const timer = pollMs > 0 ? setInterval(tick, pollMs) : undefined;
    const sub = AppState.addEventListener('change', (st) => { if (st === 'active') tick(); });
    return () => {
      if (timer !== undefined) clearInterval(timer);
      sub.remove();
    };
  }, [reloadMode, reloadStops, pollMs]);

  const setMode = useCallback(async (next: ModeChange) => {
    if (mAccess !== 'owner' || !api.setMode || modeWrite.current) return;
    modeWrite.current = true;
    setModeBusy(true);
    setModeMessage(undefined);
    try {
      await api.setMode(next);
    } catch (e) {
      setModeMessage(requestError(e, 'changing the mode').text);
    } finally {
      // Read back even after a lost answer: the box says which mode is in force.
      await reloadMode();
      setModeBusy(false);
      modeWrite.current = false;
    }
  }, [api, mAccess, reloadMode]);

  const openStop = useCallback(() => {
    setOpen('stop');
    void reloadStops();
  }, [reloadStops]);
  const openModes = useCallback(() => {
    setModeMessage(undefined);
    setOpen('modes');
    void reloadMode();
  }, [reloadMode]);
  const close = useCallback(() => setOpen(undefined), []);

  const value = useMemo<Controls>(() => ({
    modeAccess: mAccess, mode, modeError, modeBusy, modeMessage, setMode,
    stopAccess: sAccess, stops, stopsError, active: activeStops(stops), reloadStops,
    stopOpen: open === 'stop', modesOpen: open === 'modes', openStop, openModes, close,
  }), [mAccess, mode, modeError, modeBusy, modeMessage, setMode, sAccess, stops, stopsError, reloadStops, open, openStop, openModes, close]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
