// SPDX-License-Identifier: Apache-2.0
import { createContext, useContext, useRef, useState, type ReactNode } from 'react';
import type { components } from '@onemind/sdk';
import { useHub } from '../../data/hub';
import { sessionLapsed, useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { ModeDisplay } from '../modeDisplay';
import { useSpacesPreview } from '../spacesPreview';

type ModeState = components['schemas']['DesktopModeState'];
export type ModeChange = components['schemas']['DesktopModeChange']['mode'];
export type Mode = ModeState['mode'];

export const MODE_LABELS: Record<Mode, string> = {
  calm: 'Calm', focus: 'Focus', away: 'Away', night: 'Night', ops: 'Ops', omni: 'Omni',
};

interface HubMode {
  mode: Mode | undefined;
  remaining: number;
  loading: boolean;
  refreshFailed: boolean;
  changeError: string;
  busy: boolean;
  setMode: (mode: ModeChange) => Promise<void>;
}

const HubModeContext = createContext<HubMode | null>(null);

export function useHubMode() { return useContext(HubModeContext); }

export function HubModeProvider({ children }: { children: ReactNode }) {
  const { enabled } = useSpacesPreview();
  const { mock, token, signOut } = useSignedIn();
  const hub = useHub();
  const api = useGateway(token);
  const connected = enabled && !mock;
  const current = usePoll(() => connected
    ? viaSdk(() => api.call<ModeState>({ method: 'GET', path: '/v1/instance/mode' }))
    : Promise.resolve(undefined), connected ? 5000 : 0);
  const active = useRef(false);
  const [busy, setBusy] = useState(false);
  const [changeError, setChangeError] = useState('');
  const state = connected ? current.data : undefined;
  const expires = state?.expires_at ? Date.parse(state.expires_at) : 0;
  const remaining = Math.max(0, Math.ceil((expires - hub.now) / 1000));
  const mode = state?.mode === 'omni' && !remaining ? state.previous_mode ?? 'calm' : state?.mode;

  async function setMode(next: ModeChange) {
    if (!connected || active.current) return;
    active.current = true;
    setBusy(true);
    setChangeError('');
    try {
      await api.call<ModeState>({ method: 'PUT', path: '/v1/instance/mode', body: { mode: next } satisfies components['schemas']['DesktopModeChange'] });
    } catch (error) {
      if (sessionLapsed(error)) signOut();
      else setChangeError(error instanceof Error ? error.message : 'Could not change the mode.');
    } finally {
      // Refresh even after a lost response. The hub, never a client prediction, confirms a mode change.
      await current.reload();
      setBusy(false);
      active.current = false;
    }
  }

  return <HubModeContext.Provider value={{ mode, remaining, loading: connected && current.loading,
    refreshFailed: !!current.error, changeError, busy, setMode }}>
    <ModeDisplay.Provider value={mode ? MODE_LABELS[mode] : null}>{children}</ModeDisplay.Provider>
  </HubModeContext.Provider>;
}
