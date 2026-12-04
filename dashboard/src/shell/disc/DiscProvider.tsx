// SPDX-License-Identifier: Apache-2.0
// One poll of what the disc needs, shared by the dock tile, the overview and the ambient screen. Real reads only:
// a read that fails is "not known", never "fine" (it is never turned into a state the box did not report).
import { createContext, useContext, useEffect, useMemo, useRef, type ReactNode } from 'react';
import { useHub } from '../../data/hub';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { pickDisc, type DiscState } from './disc';

interface Alert { type?: string; severity?: string; state?: string }

const DiscContext = createContext<DiscState | null>(null);

/** The disc state, or `undefined` outside a provider (the dock then draws a plain tile). */
export function useDisc(): DiscState | undefined {
  return useContext(DiscContext) ?? undefined;
}

/** `enabled` is false when nothing on screen draws the disc (classic desktop, no box screen): then it reads nothing
 *  and gives no state, so the screens keep their own requests and fall back to the plain mark. The provider stays
 *  one component either way, so turning the Spaces desktop on or off never remounts the screens under it. */
export function DiscProvider({ children, enabled = true }: { children: ReactNode; enabled?: boolean }) {
  const hub = useHub();
  const { token, mock } = useSignedIn();
  const sdk = useGateway(token);
  const off = mock || !enabled;
  const kill = usePoll(() => off ? Promise.resolve(undefined) : viaSdk(() => sdk.call<{ on?: boolean }>({ method: 'GET', path: '/v1/agents/kill-switch' })), 15_000);
  const alerts = usePoll(() => off ? Promise.resolve(undefined) : viaSdk(() => sdk.call<Alert[]>({ method: 'GET', path: '/v1/alerts?state=open' })), 15_000);
  // Read at once when the disc comes on screen later (Spaces switched on), not at the next tick.
  const was = useRef(enabled);
  const { reload: reloadKill } = kill;
  const { reload: reloadAlerts } = alerts;
  useEffect(() => {
    if (enabled && !was.current && !mock) { void reloadKill(); void reloadAlerts(); }
    was.current = enabled;
  }, [enabled, mock, reloadKill, reloadAlerts]);
  const state = useMemo(() => {
    const approvals = hub.actionList.filter(a => a.state === 'awaiting_approval').length;
    const serious = (Array.isArray(alerts.data) ? alerts.data : []).filter(a => a.state === 'open' && a.type !== 'approval.requested' && a.severity !== 'info').length;
    return pickDisc({
      stopped: kill.data?.on === true,
      // Reachable once the hub's own read has answered, and until it fails with nothing to show.
      reachable: hub.actions.data !== undefined || !hub.actions.error,
      waiting: approvals + serious > 0,
    });
  }, [hub.actionList, hub.actions.data, hub.actions.error, kill.data, alerts.data]);
  return <DiscContext.Provider value={enabled ? state : null}>{children}</DiscContext.Provider>;
}
