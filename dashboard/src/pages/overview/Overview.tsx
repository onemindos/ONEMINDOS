// SPDX-License-Identifier: Apache-2.0
import { useState, type ReactNode } from 'react';
import { Link, Navigate } from 'react-router';
import type { components } from '@onemind/sdk';
import { BrandMark, Button, Card, Dialog, Icon, PageHeader, StatusPill } from '@onemind/ui';
import type { AlertInfo } from '../../api/wiring';
import { briefOn, saveHomePrefs } from '../../data/brief';
import { useHub } from '../../data/hub';
import { viaSdk, useGateway } from '../../lib/gateway';
import { usePoll, type Polled } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { useShell } from '../../shell/Shell';
import { useSpacesDesktop } from '../../shell/spacesDesktop';
import { useDisc } from '../../shell/disc/DiscProvider';
import { OneMindDisc } from '../../shell/disc/OneMindDisc';
import { routeFor } from '../../shell/wm/ScreenRoutes';
import { OneMap } from '../map/MapScreen';
import { AgentWork, AuditFeedEntry, BriefingDetails, HubDataStatus } from './OverviewSources';
import './overview.css';

const FEED_LIMIT = 6;
const count = (n: number, label: string, plural = `${label}s`) => `${n} ${n === 1 ? label : plural}`;

function placeHref(id: string) {
  // TODO(spaces): The place-space route arrives in D4. Until then, open this place on OneMap.
  return `${routeFor('/spaces') ? '/spaces?place=' : '/map?site='}${encodeURIComponent(id)}`;
}

function OverviewData<T>({ source, name, children }: { source: Polled<T>; name: string; children: (data: T) => ReactNode }) {
  if (source.error?.status === 403) return <p className="om-hint" role="status">Unavailable for this account.</p>;
  if (source.data === undefined) {
    if (source.loading) return <p className="om-hint" role="status">Loading {name}…</p>;
    return <p className="om-hint" role="status">Not connected yet.</p>;
  }
  return <>
    {source.error && <p className="om-hint" role="status">Could not refresh {name}. Showing the last report.</p>}
    {children(source.data)}
  </>;
}

export function Overview() {
  const { enabled } = useSpacesDesktop();
  const { mock } = useSignedIn();
  if (!enabled) return <Navigate to="/" replace />;
  if (mock) return <div className="om-overview">
    <PageHeader title="This is your OneMind" />
    <p role="status">Connect to a real hub to see your OneMind overview.</p>
  </div>;
  return <LiveOverview />;
}

function LiveOverview() {
  const hub = useHub();
  const { token } = useSignedIn();
  const { openPalette } = useShell();
  const sdk = useGateway(token);
  const [needsOpen, setNeedsOpen] = useState(false);
  const disc = useDisc();
  // The brief is on unless the person turned it off (first run or here); an unreadable Home keeps it on.
  const home = usePoll(() => viaSdk(() => sdk.me.home.get()), 300_000);
  const showBrief = briefOn(home.data?.home);
  const briefing = usePoll(() => showBrief ? viaSdk(() => sdk.legacy.briefing(Intl.DateTimeFormat().resolvedOptions().timeZone)) : Promise.resolve(undefined), 60_000);
  const report = showBrief && briefing.error?.status !== 403 ? briefing.data : undefined;
  const sites = usePoll(() => viaSdk(sdk.maps.sites), 60_000);
  const alerts = usePoll(() => viaSdk(() => sdk.call<AlertInfo[]>({ method: 'GET', path: '/v1/alerts?state=open' })), 15_000);
  const agents = usePoll(() => viaSdk(() => sdk.call<components['schemas']['AgentView'][]>({ method: 'GET', path: '/v1/agents' })), 30_000);
  const feed = usePoll(() => viaSdk(async () => {
    // The log pages oldest first. Bound the read to the newest records, as Activity does.
    const { head } = await sdk.audit.verify();
    const { records } = await sdk.audit.list({ afterSeq: Math.max(0, (head?.seq ?? 0) - FEED_LIMIT), limit: FEED_LIMIT });
    return [...records].sort((a, b) => b.seq - a.seq);
  }), 60_000);
  const approvals = hub.actions.data === undefined ? undefined : hub.actionList.filter(action => action.state === 'awaiting_approval');
  const waiting = approvals?.length;
  const alertCount = alerts.data?.filter(alert => alert.type !== 'approval.requested').length;
  const needs = waiting === undefined || alertCount === undefined ? undefined : waiting + alertCount;
  const attention = [
    alertCount === undefined ? 'Alerts unavailable' : count(alertCount, 'open alert'),
    waiting === undefined ? 'Approvals unavailable' : `${count(waiting, 'approval')} waiting`,
  ];
  const loading = alerts.loading || hub.actions.loading;
  const stale = Boolean((alerts.error && alerts.data) || (hub.actions.error && hub.actions.data));

  return <div className="om-overview dash-stack">
    <PageHeader title="This is your OneMind" />
    <Card className="om-overview-brief" variant={needs ? 'attention' : 'default'}>
      {disc ? <OneMindDisc state={disc} size={72} showWord><BrandMark size={38} /></OneMindDisc> : <BrandMark size={36} />}
      <div>
        <h2>Briefing</h2>
        <p>{report?.summary || report?.text || (loading ? 'Checking alerts and approvals…' : `${attention.join(' · ')}${stale ? ' · Last report' : ''}`)}</p>
        {showBrief && <BriefingDetails report={report} refreshFailed={!!briefing.error} />}
        {!showBrief && <p className="om-hint">The brief is off. <button type="button" className="om-btn om-btn-ghost om-btn-sm"
          onClick={() => void viaSdk(() => saveHomePrefs(sdk.me.home, { brief: true })).then(home.reload, () => undefined)}>Turn the brief on</button></p>}
      </div>
      <div className="om-overview-actions">
        <HubDataStatus freshness={hub.freshness} />
        <Button onClick={() => setNeedsOpen(true)}>Needs you{needs ? ` · ${needs}` : ''}</Button>
        {routeFor('/ask') ? <a className="om-btn om-btn-ghost" href="/ask">Ask</a> : <Button variant="ghost" onClick={openPalette}>Ask</Button>}
      </div>
    </Card>
    <div className="om-overview-grid">
      <Card className="om-overview-map" title="OneMap">
        <OneMap sites={sites} compact />
      </Card>
      <Card title="AI is working on">
        <OverviewData source={agents} name="agents">{rows => rows.length ? <ul className="om-overview-rows">
          {rows.map(agent => <li key={agent.id}>
            <strong>{agent.id}</strong>
            <span>{agent.cancelled ? 'Cancelled' : agent.pending_approvals ? `${count(agent.pending_approvals, 'approval')} waiting` : 'No pending approvals'}</span>
          </li>)}
        </ul> : <p className="om-hint">No agents have registered.</p>}</OverviewData>
        <AgentWork agents={agents.error ? [] : agents.data ?? []} />
      </Card>
      <Card title="Feed" aside={<Link to="/activity">Activity</Link>}>
        <OverviewData source={feed} name="the feed">{rows => rows.length ? <ul className="om-overview-rows om-overview-feed">
          {rows.map(entry => <AuditFeedEntry key={entry.seq} entry={entry} sites={sites.error ? [] : sites.data ?? []} />)}
        </ul> : <p className="om-hint">No recent audit events.</p>}</OverviewData>
      </Card>
    </div>
    <section aria-label="Places">
      <OverviewData source={sites} name="places">{rows => rows.length > 0 && <ul className="om-overview-places">
        {rows.map(place => {
          const open = alerts.data?.filter(alert => alert.subject.site_id === place.id).length;
          return <li key={place.id}>
            <Link to={placeHref(place.id)} className="om-overview-place">
              <Icon name="map" size={20} />
              <strong>{place.name}</strong>
              {/* TODO(spaces): Add place health and camera previews when the gateway exposes them. */}
              <StatusPill tone={open ? 'warn' : 'neutral'} label={open ? count(open, 'open alert') : 'Health not connected yet'} />
            </Link>
          </li>;
        })}
      </ul>}</OverviewData>
    </section>
    <Dialog open={needsOpen} onClose={() => setNeedsOpen(false)} title="Needs you">
      <div className="dash-stack">
        <section>
          <h3><Link to="/alerts" onClick={() => setNeedsOpen(false)}>Alerts</Link></h3>
          <OverviewData source={alerts} name="alerts">{rows => rows.length ? <ul className="om-overview-rows">
            {rows.slice(0, FEED_LIMIT).map(alert => <li key={alert.id}>{alert.title}</li>)}
          </ul> : <p>No open alerts.</p>}</OverviewData>
        </section>
        <section>
          <h3><Link to="/approvals" onClick={() => setNeedsOpen(false)}>Approvals</Link></h3>
          <p>{waiting === undefined ? 'Approvals unavailable.' : `${count(waiting, 'approval')} waiting.`}</p>
        </section>
      </div>
    </Dialog>
  </div>;
}
