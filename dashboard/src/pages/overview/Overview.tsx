// SPDX-License-Identifier: Apache-2.0
import { useState, type ReactNode } from 'react';
import { Link, Navigate } from 'react-router';
import type { components } from '@onemind/sdk';
import { BrandMark, Button, Card, Dialog, Icon, PageHeader, StatusPill } from '@onemind/ui';
import type { AlertInfo } from '../../api/wiring';
import { useHub } from '../../data/hub';
import { formatDate } from '../../i18n';
import { viaSdk, useGateway } from '../../lib/gateway';
import { usePoll, type Polled } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { useShell } from '../../shell/Shell';
import { useSpacesPreview } from '../../shell/spacesPreview';
import { routeFor } from '../../shell/wm/ScreenRoutes';
import './overview.css';

type Site = components['schemas']['GeoSite'];
const FEED_LIMIT = 6;
const NODE_TONES = { online: 'ok', stale: 'warn', offline: 'bad' } as const;
const count = (n: number, label: string, plural = `${label}s`) => `${n} ${n === 1 ? label : plural}`;

function placeHref(id: string) {
  // TODO(spaces): The place-space route arrives in D4. Until then, open this place on OneMap.
  return `${routeFor('/spaces') ? '/spaces?place=' : '/map?site='}${encodeURIComponent(id)}`;
}

/** Surveyed anchor centroids projected to the extent of the places on this hub. */
function markers(sites: Site[]) {
  const points = sites.flatMap(site => {
    if (!site.anchors.length) return [];
    const origin = site.anchors[0]!.lon;
    const lat = site.anchors.reduce((n, a) => n + a.lat, 0) / site.anchors.length;
    const lon = origin + site.anchors.reduce((n, a) => n + ((a.lon - origin + 540) % 360 - 180), 0) / site.anchors.length;
    return [{ id: site.id, name: site.name, lat, lon }];
  });
  if (!points.length) return [];
  const origin = points[0]!.lon;
  const unwrapped = points.map(p => ({ ...p, lon: (p.lon - origin + 540) % 360 - 180 }));
  const xs = unwrapped.map(p => p.lon);
  const ys = unwrapped.map(p => p.lat);
  const minX = Math.min(...xs), maxX = Math.max(...xs), minY = Math.min(...ys), maxY = Math.max(...ys);
  const position = (value: number, min: number, max: number) => min === max ? 50 : 15 + (value - min) / (max - min) * 70;
  return unwrapped.map(p => ({ ...p, left: position(p.lon, minX, maxX), top: 100 - position(p.lat, minY, maxY) }));
}

function OverviewData<T>({ source, name, children }: { source: Polled<T>; name: string; children: (data: T) => ReactNode }) {
  if (source.data === undefined) {
    if (source.loading) return <p className="om-hint" role="status">Loading {name}…</p>;
    return <p className="om-hint" role="status">{source.error?.status === 403 ? 'Unavailable for this account.' : 'Not connected yet.'}</p>;
  }
  return <>
    {source.error && <p className="om-hint" role="status">Could not refresh {name}. Showing the last report.</p>}
    {children(source.data)}
  </>;
}

export function Overview() {
  const { enabled } = useSpacesPreview();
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
  const briefing = usePoll(() => viaSdk(() => sdk.legacy.briefing(Intl.DateTimeFormat().resolvedOptions().timeZone)), 60_000);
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
      <BrandMark size={36} />
      <div>
        <h2>Briefing</h2>
        <p>{briefing.data?.text ?? (loading ? 'Checking alerts and approvals…' : `${attention.join(' · ')}${stale ? ' · Last report' : ''}`)}</p>
      </div>
      <div className="om-overview-actions">
        <Button onClick={() => setNeedsOpen(true)}>Needs you{needs ? ` · ${needs}` : ''}</Button>
        {routeFor('/ask') ? <a className="om-btn om-btn-ghost" href="/ask">Ask</a> : <Button variant="ghost" onClick={openPalette}>Ask</Button>}
      </div>
    </Card>
    <div className="om-overview-grid">
      <Card className="om-overview-map" title="OneMap">
        <OverviewData source={sites} name="places">{rows => {
          const points = markers(rows);
          return rows.length ? <>
            {points.length > 0 && <div className="om-overview-plan" role="group" aria-label="Surveyed places">
              {points.map(point => <Link key={point.id} className="om-overview-marker" to={placeHref(point.id)} style={{ left: `${point.left}%`, top: `${point.top}%` }}>
                <Icon name="map" size={16} /> {point.name}
              </Link>)}
            </div>}
            <p className="om-hint">{count(rows.length, 'place')}{hub.nodes.data ? ` · ${count(hub.nodes.data.length, 'node')}` : ''}</p>
          </> : <p className="om-hint">No places have been mapped.</p>;
        }}</OverviewData>
        <OverviewData source={hub.nodes} name="nodes">{nodes => nodes.length ? <ul className="om-overview-nodes" aria-label="Nodes">
          {/* TODO(spaces): Position nodes when the gateway provides a site or a pose for each node. */}
          {nodes.map(node => <li key={node.node_id}>
            {node.hostname || node.node_id} <StatusPill tone={NODE_TONES[hub.nodeStatus(node)]} label={hub.nodeStatus(node)} />
          </li>)}
        </ul> : <p className="om-hint">No nodes have reported.</p>}</OverviewData>
      </Card>
      <Card title="AI is working on">
        <OverviewData source={agents} name="agents">{rows => rows.length ? <ul className="om-overview-rows">
          {/* TODO(spaces): Show task names and progress when the agents API includes running work. */}
          {rows.map(agent => <li key={agent.id}>
            <strong>{agent.id}</strong>
            <span>{agent.cancelled ? 'Cancelled' : agent.pending_approvals ? `${count(agent.pending_approvals, 'approval')} waiting` : 'No pending approvals'}</span>
          </li>)}
        </ul> : <p className="om-hint">No agents have registered.</p>}</OverviewData>
      </Card>
      <Card title="Feed" aside={<Link to="/activity">Activity</Link>}>
        <OverviewData source={feed} name="the feed">{rows => rows.length ? <ul className="om-overview-rows om-overview-feed">
          {rows.map(entry => <li key={entry.seq}>
            <time dateTime={entry.ts}>{formatDate(entry.ts, { hour: 'numeric', minute: '2-digit' })}</time>
            <span>{entry.event}</span>
          </li>)}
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
