// SPDX-License-Identifier: Apache-2.0
import { createContext, useContext, useMemo, type ReactNode } from 'react';
import { Link } from 'react-router';
import { actionTitle, Button, StatusPill } from '@onemind/ui';
import type { AlertInfo } from '../api/wiring';
import { toActionSummary } from '../data/adapters';
import { useHub } from '../data/hub';
import { notificationHubAvailable, useNotificationScope } from '../data/notificationPrivacy';
import { usePoll, type Polled } from '../lib/hooks';
import { steadyNow } from '../lib/steadyClock';
import { useSignedIn } from '../session';
import { useBar } from './bar/barItem';
import { href } from './routes';
import './needs-you.css';

type SourceState = 'loading' | 'unavailable' | 'stale' | 'ready';

function sourceState(source: Pick<Polled<unknown>, 'data' | 'error' | 'loading' | 'fetchedAt'>, maxAgeMs: number): SourceState {
  if (source.data === undefined) return source.loading ? 'loading' : 'unavailable';
  return source.error || (source.fetchedAt !== undefined && Date.now() - source.fetchedAt > maxAgeMs) ? 'stale' : 'ready';
}

function SourceNote({ label, state }: { label: string; state: SourceState }) {
  if (state === 'ready') return null;
  return <p className="om-hint" role="status">{
    state === 'loading' ? `Checking ${label}…` :
    state === 'stale' ? `Could not refresh ${label}. Showing the last report.` :
    `${label[0]!.toUpperCase()}${label.slice(1)} are unavailable.`
  }</p>;
}

const NeedsYouContext = createContext<{
  alerts: Polled<AlertInfo[]>;
  waiting: number | undefined;
  alertCount: number | undefined;
  loading: boolean;
  stale: boolean;
  total: number;
  complete: boolean;
  open: boolean;
  show: () => void;
  pending: ReturnType<typeof useHub>['actionList'];
  openAlerts: AlertInfo[];
  approvalsState: SourceState;
  alertsState: SourceState;
} | null>(null);

export function useNeedsYou() {
  const value = useContext(NeedsYouContext);
  if (!value) throw new Error('Needs you requires the desktop shell');
  return value;
}

/** Undefined where there is no hub to ask (demo data) and outside the Spaces desktop. */
export function useOptionalNeedsYou() {
  return useContext(NeedsYouContext) ?? undefined;
}

export function useHasNeedsYou() {
  return useContext(NeedsYouContext) !== null;
}

export function NeedsYouProvider({ children }: { children: ReactNode }) {
  const { api } = useSignedIn();
  const hub = useHub();
  const scope = useNotificationScope(notificationHubAvailable(hub));
  const grantReadback = useMemo(() => scope ? steadyNow() : Infinity, [scope]);
  const alerts = usePoll(() => api.alerts('open', scope ?? undefined), 15_000, scope);
  const bar = useBar();
  const refreshed = !hub.actions.error && (hub.actions.asked.fetchedAt ?? 0) >= grantReadback;
  const approvalsState = refreshed ? sourceState(hub.actions, 30_000) : hub.actions.error ? 'unavailable' : 'loading';
  const alertsState = sourceState(alerts, 45_000);
  const pending = refreshed ? (hub.actions.data ?? []).filter(action => action.state === 'awaiting_approval') : [];
  const openAlerts = (alerts.data ?? []).filter(alert => alert.state === 'open' && alert.type !== 'approval.requested');
  const value = {
    alerts,
    waiting: refreshed ? pending.length : undefined,
    alertCount: alerts.data === undefined ? undefined : openAlerts.length,
    loading: approvalsState === 'loading' || alertsState === 'loading',
    stale: approvalsState === 'stale' || alertsState === 'stale',
    complete: approvalsState === 'ready' && alertsState === 'ready',
    total: pending.length + openAlerts.length,
    open: bar.open === 'notifications',
    show: () => bar.show('notifications'),
    pending, openAlerts, approvalsState, alertsState,
  };
  return <NeedsYouContext.Provider value={value}>{children}</NeedsYouContext.Provider>;
}

/** What waits for this person: requests to decide on, then open alerts. It stands in the notification centre. */
export function NeedsYouList() {
  const hub = useHub();
  const value = useNeedsYou();
  const { pending, openAlerts, approvalsState, alertsState } = value;
  return <div className="dsk-needs">
    {value.complete && value.total === 0 && <p>Nothing needs you right now.</p>}
    <SourceNote label="approvals" state={approvalsState} />
    {pending.length > 0 && <section aria-labelledby="needs-you-approvals">
      <h4 id="needs-you-approvals">Approvals ({pending.length})</h4>
      <ul className="dsk-needs-rows">{pending.map(action => {
        const plan = action.plan?.summary;
        return <li key={action.id}>
          <Link to={href.approval(action.id)}>{actionTitle(toActionSummary(action, hub.appName))}</Link>
          {typeof plan === 'string' && plan && <p>{plan}</p>}
        </li>;
      })}</ul>
    </section>}
    <SourceNote label="alerts" state={alertsState} />
    {openAlerts.length > 0 && <section aria-labelledby="needs-you-alerts">
      <h4 id="needs-you-alerts">Alerts ({openAlerts.length})</h4>
      <ul className="dsk-needs-rows">{openAlerts.map(alert => <li key={alert.id}>
        <div className="dsk-needs-alert">
          <Link to={`${href.alerts}?highlight=${encodeURIComponent(alert.id)}`}>{alert.title}</Link>
          <StatusPill tone={alert.severity === 'critical' ? 'bad' : alert.severity === 'warning' ? 'warn' : 'info'} label={alert.severity} />
        </div>
        {alert.body && <p>{alert.body}</p>}
      </li>)}</ul>
    </section>}
  </div>;
}

/** A button for a page: it opens the notification centre in the bar. */
export function NeedsYouTrigger() {
  const { total, open, show } = useNeedsYou();
  return <Button onClick={show} aria-expanded={open}>Needs you{total ? ` · ${total}` : ''}</Button>;
}
