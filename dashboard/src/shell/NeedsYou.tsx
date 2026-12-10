// SPDX-License-Identifier: Apache-2.0
import { cloneElement, createContext, isValidElement, useContext, useState, type ReactNode } from 'react';
import { Link } from 'react-router';
import { actionTitle, Button, Dialog, Icon, NotificationBell, StatusPill, type NotificationBellProps } from '@onemind/ui';
import type { AlertInfo } from '../api/wiring';
import { toActionSummary } from '../data/adapters';
import { useHub } from '../data/hub';
import { usePoll, type Polled } from '../lib/hooks';
import { useSignedIn } from '../session';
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
  alerts: AlertInfo[];
  waiting: number | undefined;
  alertCount: number | undefined;
  loading: boolean;
  stale: boolean;
  total: number;
  complete: boolean;
  open: boolean;
  show: () => void;
} | null>(null);

export function useNeedsYou() {
  const value = useContext(NeedsYouContext);
  if (!value) throw new Error('Needs you requires the desktop shell');
  return value;
}

export function useHasNeedsYou() {
  return useContext(NeedsYouContext) !== null;
}

export function NeedsYouProvider({ children }: { children: ReactNode }) {
  const { api } = useSignedIn();
  const hub = useHub();
  const alerts = usePoll(() => api.alerts('open'), 15_000);
  const [open, setOpen] = useState(false);
  const approvalsState = sourceState(hub.actions, 30_000);
  const alertsState = sourceState(alerts, 45_000);
  const pending = hub.actionList.filter(action => action.state === 'awaiting_approval');
  const openAlerts = (alerts.data ?? []).filter(alert => alert.state === 'open' && alert.type !== 'approval.requested');
  const close = () => setOpen(false);
  const value = {
    alerts: openAlerts,
    waiting: hub.actions.data === undefined ? undefined : pending.length,
    alertCount: alerts.data === undefined ? undefined : openAlerts.length,
    loading: approvalsState === 'loading' || alertsState === 'loading',
    stale: approvalsState === 'stale' || alertsState === 'stale',
    complete: approvalsState === 'ready' && alertsState === 'ready',
    total: pending.length + openAlerts.length,
    open,
    show: () => setOpen(true),
  };
  return <NeedsYouContext.Provider value={value}>
    {children}
    <Dialog open={open} onClose={close} title="Needs you">
      <div className="dsk-needs-drawer dash-stack">
        {value.complete && value.total === 0 && <p>Nothing needs you right now.</p>}
        <section aria-labelledby="needs-you-approvals">
          <h3 id="needs-you-approvals">Approvals{value.waiting !== undefined || pending.length ? ` (${pending.length})` : ''}</h3>
          <SourceNote label="approvals" state={approvalsState} />
          {pending.length > 0 && <ul className="dsk-needs-rows">{pending.map(action => {
            const summary = toActionSummary(action, hub.appName);
            const plan = action.plan?.summary;
            return <li key={action.id}>
              <Link to={href.approval(action.id)} onClick={close}>{actionTitle(summary)}</Link>
              {typeof plan === 'string' && plan && <p>{plan}</p>}
            </li>;
          })}</ul>}
        </section>
        <section aria-labelledby="needs-you-alerts">
          <h3 id="needs-you-alerts">Alerts{value.alertCount !== undefined ? ` (${openAlerts.length})` : ''}</h3>
          <SourceNote label="alerts" state={alertsState} />
          {openAlerts.length > 0 && <ul className="dsk-needs-rows">{openAlerts.map(alert => <li key={alert.id}>
            <div className="dsk-needs-alert">
              <Link to={`${href.alerts}?highlight=${encodeURIComponent(alert.id)}`} onClick={close}>{alert.title}</Link>
              <StatusPill tone={alert.severity === 'critical' ? 'bad' : alert.severity === 'warning' ? 'warn' : 'info'} label={alert.severity} />
            </div>
            {alert.body && <p>{alert.body}</p>}
          </li>)}</ul>}
        </section>
        <Link to={href.activity} onClick={close}>Open activity</Link>
      </div>
    </Dialog>
  </NeedsYouContext.Provider>;
}

export function NeedsYouTrigger({ menuBar = false }: { menuBar?: boolean }) {
  const { total, complete, loading, stale, open, show } = useNeedsYou();
  if (!menuBar) return <Button onClick={show} aria-haspopup="dialog" aria-expanded={open}>Needs you{total ? ` · ${total}` : ''}</Button>;
  const label = total > 0 ? `${total} need${total === 1 ? 's' : ''} you` : complete ? 'All fine' : 'Needs you';
  const status = complete ? '' : stale ? ' · Last report' : loading ? ' · Checking status' : ' · Some sources unavailable';
  return <button type="button" className="oms-bell oms-bell-text" onClick={show} aria-haspopup="dialog" aria-expanded={open}
    aria-label={`Needs you${total ? ` · ${total}` : complete ? ' · All fine' : ''}${status}`}>
    <span className="dsk-preview-needs-text">{label}</span>
    <span className="dsk-preview-needs-compact" aria-hidden="true"><Icon name="approvals" size={16} />{total || ''}</span>
  </button>;
}

/** The existing bell keeps its notifications and callbacks when Needs you has its own button. */
export function NeedsYouMenu({ bell }: { bell: ReactNode }) {
  const notifications = isValidElement<NotificationBellProps>(bell) && bell.type === NotificationBell
    ? cloneElement(bell, { trigger: undefined })
    : bell;
  return <><NeedsYouTrigger menuBar />{notifications}</>;
}
