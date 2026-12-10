// SPDX-License-Identifier: Apache-2.0
import { Link } from 'react-router';
import type { OneMind, components, operations } from '@onemind/sdk';
import { Button, Card, Meter, PageHeader, StatusPill } from '@onemind/ui';
import type { AlertInfo, MonitoringSummary } from '../../api/wiring';
import { useHub } from '../../data/hub';
import { formatDate } from '../../i18n';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { useShell } from '../../shell/Shell';
import { showsNav } from '../../shell/roles';
import { useSpacesDesktop } from '../../shell/spacesDesktop';
import { SPACE_KITS } from '../../shell/spaces/kits';
import { editSpace, layoutSpace, type SpacesDocument } from '../../shell/spaces/model';
import { Load } from '../parts';
import './spacesPages.css';

type Usage = components['schemas']['Usage'];
type UsageNode = components['schemas']['UsageNode'];
type SeriesQuery = NonNullable<operations['series.query']['parameters']['query']>;
type Series = operations['series.query']['responses'][200]['content']['application/json'];
type Services = components['schemas']['ServicesView'];
const REFRESH_MS = 15_000;

export function HealthSpace() {
  const { enabled } = useSpacesDesktop();
  const { token, mock } = useSignedIn();
  return <div className="dash-stack"><PageHeader title="Health" actions={enabled && !mock && <HealthWorkspaceAction />} />
    {!enabled ? <Link to="/settings/desktop">Turn on the Spaces desktop in Desktop settings</Link>
      : mock ? <p role="status">Connect to a real hub to see machine and service health.</p>
      : <LiveHealth token={token} />}
  </div>;
}

function stockHealth(doc: SpacesDocument | undefined) {
  if (doc?.active_space_id !== 'health') return;
  const space = doc.spaces.find(item => item.id === 'health');
  const slot = space?.slots[0];
  // Match the seeded layout so the action cannot overwrite a person's custom layout or saved choices.
  if (space?.name === 'Health' && space.kind === 'panels' && space.layout === 'one' && space.split === 0.6
    && space.wallpaper === 'ripple' && space.place_id == null && space.display_id == null
    && !space.active_layout_id && !space.saved_layouts?.length
    && space.slots.length === 1 && slot?.tabs.length === 1 && slot.tabs[0] === 'health') return space;
}

function HealthWorkspaceAction() {
  const { store } = useSpacesDesktop();
  const { view, role } = useShell();
  const kit = SPACE_KITS.find(item => item.name === 'Health');
  if (!store || store.error || !stockHealth(store.doc) || view === 'unknown' || !kit?.panels || !kit.layout) return null;
  const slots = kit.panels.map(tabs => ({ tabs: tabs.filter(id => showsNav(id, view, role)), active_tab: 0 }))
    .filter(slot => slot.tabs.length > 0);
  const layout = slots.length === 2 ? 'two' : kit.layout;
  return <Button variant="secondary" onClick={() => store.update(doc => {
    const space = stockHealth(doc);
    if (!space) return doc;
    const expanded = layoutSpace({ ...space, slots }, layout);
    return expanded ? editSpace(doc, expanded) : doc;
  })}>Use Health workspace layout</Button>;
}

function diskVerdict(devices: unknown): string | undefined {
  if (!Array.isArray(devices)) return undefined;
  const verdicts = devices.map(row => (row as { health?: { verdict?: unknown } } | null)?.health?.verdict);
  if (verdicts.includes('critical')) return 'critical';
  if (verdicts.includes('warning')) return 'warning';
  return verdicts.length && verdicts.every(v => v === 'ok') ? 'ok' : undefined;
}

function LiveHealth({ token }: { token: string }) {
  const gateway = useGateway(token);
  const { role } = useShell();
  const hubId = useHub().instance.data?.hub_node_id;
  const owner = role === 'owner';
  const usage = usePoll(() => viaSdk(() => gateway.call<Usage>({ method: 'GET', path: '/v1/usage' })), REFRESH_MS);
  const monitoring = usePoll(() => viaSdk(() => gateway.call<MonitoringSummary>({ method: 'GET', path: '/v1/monitoring/summary' })), REFRESH_MS);
  const alerts = usePoll(() => viaSdk(() => gateway.call<AlertInfo[]>({ method: 'GET', path: '/v1/alerts?state=open' })), REFRESH_MS);
  const services = usePoll(() => owner ? viaSdk(() => gateway.call<Services>({ method: 'GET', path: '/v1/system/services' })) : Promise.resolve(undefined), owner ? REFRESH_MS : 0);
  const devices = usePoll(() => owner ? viaSdk(() => gateway.call<unknown>({ method: 'GET', path: '/v1/storage/devices' })) : Promise.resolve(undefined), owner ? 60_000 : 0);
  const storage = monitoring.error?.status === 403 ? [] : monitoring.data?.storage ?? [];
  const alertRows = alerts.error?.status === 403 ? [] : alerts.data ?? [];
  // TODO(spaces): Add peer SMART verdicts when the gateway reports them by node.
  const smart = owner && !devices.error ? diskVerdict(devices.data) : undefined;
  const counts = monitoring.error ? undefined : monitoring.data?.open_alerts;
  return <>
    <Card title="Machines" aside={counts && counts.critical + counts.warning > 0 ? (
      <StatusPill tone="bad" label={`${counts.critical + counts.warning} need attention`} />
    ) : undefined}>
      {usage.error?.status === 403 ? <p role="status">Machine measurements are unavailable for this account.</p>
        : <Load res={usage} what="Machine health">{({ nodes }) => <>
          {usage.error && <p className="om-hint" role="status">Could not refresh. Showing the last measurements.</p>}
          {!nodes.length ? <p>No machines have reported.</p> : <div className="dsk-health-table" tabIndex={0} role="region" aria-label="Machine health measurements">
            <table className="om-table">
              <thead><tr>{['Machine', 'CPU', 'Memory', 'Disk', 'Temperature', 'Disk health'].map(label => <th scope="col" key={label}>{label}</th>)}</tr></thead>
              <tbody>{nodes.map(node => <MachineHealth key={node.node_id} node={node} gateway={gateway} stale={node.stale || !!usage.error}
                protection={storage.find(s => s.node_id === node.node_id)?.state ?? undefined}
                smart={node.node_id === hubId ? smart : undefined}
                alert={alertRows.find(alert => alert.subject.node_id === node.node_id && alert.severity !== 'info')?.title} />)}</tbody>
            </table>
          </div>}
        </>}</Load>}
    </Card>
    <Card title="Services">
      {!owner || services.error?.status === 403 ? <p role="status">Service details are available to the hub owner.</p>
        : <Load res={services} what="Services">{report => {
          if (!report?.available) return <p role="status">Services not connected yet.</p>;
          const installed = report.services.filter(service => service.installed);
          return <>
            {services.error && <p className="om-hint" role="status">Could not refresh services. Showing the last report.</p>}
            {installed.length ? <ul className="dsk-health-services">{installed.map(service => <li key={service.unit}>
              <span>{service.name}</span>
              <StatusPill tone={service.active_state === 'failed' ? 'bad' : service.active_state === 'active' ? 'ok' : 'neutral'}
                label={service.active_state || 'Not reported'} />
            </li>)}</ul> : <p>No installed services reported.</p>}
          </>;
        }}</Load>}
    </Card>
  </>;
}

function Percent({ label, used, total, stale }: { label: string; used?: number | null; total?: number | null; stale: boolean }) {
  if (typeof used !== 'number' || typeof total !== 'number' || !Number.isFinite(used) || !Number.isFinite(total) || used < 0 || total <= 0) return <>Not reported</>;
  return <Meter label={label} value={used} max={Math.max(total, used)} valueText={`${Math.round(used / total * 100)}%`} stale={stale} />;
}

function MachineHealth({ node, gateway, protection, smart, alert, stale }: {
  node: UsageNode; gateway: OneMind; protection?: string; smart?: string; alert?: string; stale: boolean;
}) {
  const problem = alert || (node.status === 'offline' ? 'Offline' : undefined)
    || (protection === 'degraded' ? 'Storage degraded' : undefined)
    || (smart === 'critical' || smart === 'warning' ? `SMART ${smart}` : undefined);
  return <tr className={problem ? 'dsk-health-problem' : undefined}>
    <th scope="row">{node.hostname || node.node_id}
      {problem && <span className="dsk-health-row-note">{problem}</span>}
      {stale && <small className="dsk-health-row-note">Last report</small>}
    </th>
    <td><Percent label="CPU" used={node.cpu_pct} total={100} stale={stale} /></td>
    <td><Percent label="Memory" used={node.mem_used_mb} total={node.mem_total_mb} stale={stale} /></td>
    <td><Percent label="Disk" used={node.disk_used_gb} total={node.disk_total_gb} stale={stale} /></td>
    <td>{typeof node.temp_c === 'number' ? `${Math.round(node.temp_c)} °C` : <PreviousTemperature gateway={gateway} id={node.node_id} />}</td>
    <td>{smart ? `SMART ${smart}` : 'SMART not reported'}{protection && <small className="dsk-health-row-note">Storage {protection}</small>}</td>
  </tr>;
}

function PreviousTemperature({ gateway, id }: { gateway: OneMind; id: string }) {
  const report = usePoll(() => {
    const q: SeriesQuery = { node_id: id, metric: 'temp_c', window_s: 3600, points: 60 };
    const params = new URLSearchParams(Object.entries(q).map(([k, v]) => [k, String(v)]));
    return viaSdk(() => gateway.call<Series>({ method: 'GET', path: `/v1/series?${params}` }));
  }, 60_000);
  const latest = report.error?.status === 403 ? undefined : report.data?.at(-1);
  if (!latest) return <>Not reported</>;
  return <>{Math.round(latest.value)} °C<small className="dsk-health-row-note">
    <time dateTime={latest.at}>Last measured {formatDate(latest.at, { hour: 'numeric', minute: '2-digit' })}</time>
  </small></>;
}
