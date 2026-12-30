// SPDX-License-Identifier: Apache-2.0
// Monitoring: the summary (GET /v1/monitoring/summary) and open alerts (GET /v1/alerts).
// "Ask to fix" calls POST /v1/alerts/{id}/fix with approve=false, so the fix becomes a request in
// Approvals and nothing changes until a person approves it there. Acknowledge and resolve only
// change the alert's own state. Alert text comes from the hub and is shown as text.
import { useEffect, useRef } from 'react';
import { Link, useSearchParams } from 'react-router';
import { Button, Card, PageHeader, StatusPill, useToast, type Tone } from '@onemind/ui';
import type { AlertInfo, Severity } from '../api/wiring';
import { useHub } from '../data/hub';
import { notificationHubAvailable, useNotificationScope } from '../data/notificationPrivacy';
import { t } from '../i18n';
import { usePoll } from '../lib/hooks';
import { formatAgo, secondsSince } from '../lib/time';
import { href } from '../shell/routes';
import { useShell } from '../shell/Shell';
import { useSignedIn } from '../session';
import { Load, useRun } from './parts';
import { AlertDetail, Toggle } from './OwnerPanels';
import { NotificationRecovery } from '../shell/bar/NotificationRecovery';

const TONE: Record<Severity, Tone> = { info: 'info', warning: 'warn', critical: 'bad' };

export function Alerts() {
  const { api } = useSignedIn();
  const shell = useShell();
  const hub = useHub();
  const scope = useNotificationScope(notificationHubAvailable(hub));
  const run = useRun();
  const toast = useToast();
  const summary = usePoll(() => api.monitoring(), 30_000);
  const alerts = usePoll(() => api.alerts('open', scope ?? undefined), 15_000, scope);
  const [params] = useSearchParams();
  const highlight = params.get('highlight');
  const selected = alerts.data?.find(alert => alert.id === highlight)?.id;
  const selectedCard = useRef<HTMLLIElement>(null);
  useEffect(() => { if (selected) selectedCard.current?.focus(); }, [selected]);
  // Buttons follow the scopes from GET /v1/me (session.tsx): Acknowledge is for owners and adults,
  // Resolve for the owner only, Ask to fix for anyone who may file a request.
  const canAck = shell.view === 'pro';
  const canResolve = hub.canDecide === 'yes';
  const canAsk = hub.canRequest !== 'no';

  const fix = (a: AlertInfo) =>
    void run(async () => {
      await api.askToFix(a.id);
      if (!scope?.aborted) toast.show({ tone: 'info', title: t('alerts.fix.sent') });
      hub.reloadAll();
    }, 'Could not request the alert fix');

  return (
    <div className="dash-stack">
      <PageHeader title={t('alerts.title')} lede={t('alerts.lede')} />
      <Load res={summary} what="Loading the summary">
        {(s) => (
          <Card title="Right now" variant="sunken">
            <dl className="om-facts">
              <div><dt>{t('alerts.stat.nodes')}</dt><dd>{s.nodes.online} of {s.nodes.online + s.nodes.stale + s.nodes.offline}</dd></div>
              <div><dt>{t('alerts.stat.healthy')}</dt><dd>{s.apps.healthy ?? 0}</dd></div>
              <div><dt>{t('alerts.stat.unhealthy')}</dt><dd>{s.apps.unhealthy ?? 0}</dd></div>
              <div><dt>{t('alerts.stat.open')}</dt><dd>{s.open_alerts.critical} critical, {s.open_alerts.warning} warning, {s.open_alerts.info} info</dd></div>
            </dl>
          </Card>
        )}
      </Load>
      {highlight && alerts.data && !selected && <p role="status">{t('alerts.noLongerOpen')}</p>}
      {scope ? <Load res={alerts} what="Loading alerts">
        {(rows) =>
          rows.length === 0 ? (
            <p className="om-hint">{t('alerts.none')}</p>
          ) : (
            <ul className="dash-list" aria-label={t('alerts.title')}>
              {rows.map((a) => (
                <li key={a.id} ref={a.id === selected ? selectedCard : undefined} tabIndex={a.id === selected ? -1 : undefined}>
                  <Card as="article" level={3} title={a.title} variant={a.severity === 'critical' ? 'attention' : 'default'} aside={<StatusPill tone={TONE[a.severity]} label={a.severity} detail={a.state} />}>
                    {a.body && <p>{a.body}</p>}
                    <p className="om-hint">
                      Opened {formatAgo(secondsSince(a.opened_at, hub.now))}
                      {a.occurrences > 1 ? `, seen ${a.occurrences} times` : ''}
                      {a.flapping ? ', keeps flapping' : ''}
                    </p>
                    {api.alertById && <Toggle label={`details of ${a.title}`}><AlertDetail api={api} id={a.id} /></Toggle>}
                    <div className="dash-actions">
                      {a.state === 'open' && canAck && (
                          <Button size="sm" variant="secondary" aria-label={t('alerts.ack', { title: a.title })} onClick={() => void run(async () => { await api.ackAlert(a.id); await alerts.reload(); }, 'Could not acknowledge the alert')}>
                          Acknowledge
                        </Button>
                      )}
                      {a.fix && canAsk && (
                        <Button size="sm" variant="primary" aria-label={t('alerts.fix', { title: a.title })} onClick={() => fix(a)}>
                          {t('alerts.fix.short')}
                        </Button>
                      )}
                      {canResolve && (
                        <Button size="sm" variant="ghost" aria-label={t('alerts.resolve', { title: a.title })} onClick={() => void run(async () => { await api.resolveAlert(a.id); await alerts.reload(); }, 'Could not resolve the alert')}>
                          Resolve
                        </Button>
                      )}
                      {a.fix && canAsk && <Link to={href.approvals}>Open Approvals</Link>}
                    </div>
                  </Card>
                </li>
              ))}
            </ul>
          )
        }
      </Load> : <NotificationRecovery onRetry={hub.reloadAll} />}
    </div>
  );
}
