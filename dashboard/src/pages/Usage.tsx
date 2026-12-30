// SPDX-License-Identifier: Apache-2.0
// Live usage (UMB-P11, #429) reads machine heartbeats and app runtime totals from GET /v1/usage.
import { useState } from 'react';
import type { components } from '@onemind/sdk';
import { Button, Card, EmptyState, FreshnessPill, Meter, PageHeader, Table, type Column } from '@onemind/ui';
import { ApiError, type NodeStatus } from '../api/types';
import { formatDate } from '../i18n';
import { effectiveStatus, formatAgo, secondsSince, STALE_AFTER_S } from '../lib/time';
import { usePoll, useNow } from '../lib/hooks';
import { steadyNow } from '../lib/steadyClock';
import { useSignedIn } from '../session';
import { Load } from './parts';
import { useGateway, viaSdk } from '../lib/gateway';

type Usage = components['schemas']['Usage'];
type UsageNode = components['schemas']['UsageNode'];
type UsageApp = components['schemas']['UsageApp'];

export const USAGE_REFRESH_MS = 5_000;

const number = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const dash = (v: number | null | undefined, f: (n: number) => string) => (number(v) && v >= 0 ? f(v) : '–');
const cores = (m: number) => (m >= 1000 ? `${(m / 1000).toFixed(2)} cores` : `${Math.round(m)} m`);
const mem = (m: number) => (m >= 1024 ? `${(m / 1024).toFixed(1)} GiB` : `${Math.round(m)} MiB`);
const FRESH = { online: 'live', stale: 'stale', offline: 'offline' } as const;

function MeasuredAt({ at }: { at: string }) {
  return <time dateTime={at}>{formatDate(at, {
    month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', second: '2-digit', timeZoneName: 'short',
  })}</time>;
}

export function Usage() {
  const { key, token, person, principal, mock } = useSignedIn();
  return mock ? (
    <>
      <PageHeader title="Live usage" />
      <p role="status">Connect to a real hub to see live usage. Demo mode has no usage data.</p>
    </>
  ) : (
    <LiveUsage key={JSON.stringify([person, key, principal?.role])} token={token} />
  );
}

function MachineCard({ n, hubNow, askedAt, now, failed }: {
  n: UsageNode; hubNow: number; askedAt: number; now: number; failed: boolean;
}) {
  const age = secondsSince(n.last_seen, hubNow);
  const reported = age !== null && Number.isFinite(hubNow);
  const server: NodeStatus = n.status === 'offline' ? 'offline' : n.status === 'online' && !n.stale ? 'online' : 'stale';
  const status = reported ? effectiveStatus(server, n.last_seen, now, {
    fetchedAt: askedAt, hubOffsetMs: hubNow - now,
  }) : server === 'offline' ? 'offline' : 'stale';
  const freshness = failed && status === 'online' ? 'stale' : FRESH[status];
  const notLive = freshness !== 'live';
  const cpu = n.cpu_source === 'heartbeat' && number(n.cpu_pct) && n.cpu_pct >= 0 && n.cpu_pct <= 100 ? n.cpu_pct : null;
  return (
    <Card
      as="article"
      variant={notLive ? 'stale' : 'default'}
      title={n.hostname || n.node_id}
      aside={<FreshnessPill state={freshness} />}
    >
      {reported
        ? <p>Hub received this machine’s report <MeasuredAt at={n.last_seen} /> ({formatAgo(age)}).</p>
        : <p>Report time unavailable.</p>}
      {notLive && <p className="om-note om-tone-warn" role="status">Showing the last report. Measurements are out of date.</p>}
      <div className="om-node-meters">
        {cpu !== null ? (
          <Meter label="Processor" value={cpu} max={100} valueText={`${cpu.toFixed(1)}% busy`} stale={notLive} />
        ) : (
          <p className="om-hint">Processor: {n.cpu_source === 'metrics-server' ? 'measurement time unavailable.' : 'not reported.'}</p>
        )}
        {number(n.mem_used_mb) && number(n.mem_total_mb) && n.mem_total_mb > 0 && n.mem_used_mb >= 0 && n.mem_used_mb <= n.mem_total_mb ? (
          <Meter label="Memory" value={n.mem_used_mb} max={n.mem_total_mb} valueText={`${mem(n.mem_used_mb)} of ${mem(n.mem_total_mb)} used`} stale={notLive} />
        ) : (
          <p className="om-hint">Memory: not reported.</p>
        )}
        {number(n.disk_used_gb) && number(n.disk_total_gb) && n.disk_total_gb > 0 && n.disk_used_gb >= 0 && n.disk_used_gb <= n.disk_total_gb ? (
          <Meter label="Disk" value={n.disk_used_gb} max={n.disk_total_gb} valueText={`${n.disk_used_gb.toFixed(1)} of ${n.disk_total_gb.toFixed(1)} GB used`} stale={notLive} />
        ) : (
          <p className="om-hint">Disk: not reported.</p>
        )}
      </div>
      <p className="om-hint">Temperature: {number(n.temp_c) ? `${n.temp_c.toFixed(0)} °C` : 'not reported.'}</p>
    </Card>
  );
}

const COLUMNS: Column<UsageApp>[] = [
  { key: 'name', header: 'App', render: (a) => a.name ?? a.app_id, sortValue: (a) => (a.name ?? a.app_id).toLowerCase() },
  { key: 'cpu', header: 'Processor', align: 'end', render: (a) => dash(a.cpu_millicores, cores), sortValue: (a) => a.cpu_millicores ?? -1 },
  { key: 'mem', header: 'Memory', align: 'end', render: (a) => dash(a.mem_mib, mem), sortValue: (a) => a.mem_mib ?? -1 },
  { key: 'disk', header: 'Disk', align: 'end', render: (a) => dash(a.disk_mib, mem), sortValue: (a) => a.disk_mib ?? -1 },
];

function LiveUsage({ token }: { token: string }) {
  const client = useGateway(token);
  const res = usePoll<{ usage: Usage; askedAt: number } | null>(async () => {
    // The hub stamps `at` some time after this and the answer can be slow, so ages count from the
    // request: a reading may look older than it is, never newer.
    const askedAt = steadyNow();
    try {
      return { usage: await viaSdk(() => client.call<Usage>({ method: 'GET', path: '/v1/usage' })), askedAt };
    } catch (e) {
      // A denial supersedes the last authorized reading. Keep it cleared even
      // if the next request cannot reach the hub.
      if (e instanceof ApiError && e.status === 403) return null;
      throw e;
    }
  }, USAGE_REFRESH_MS);
  // Kept here, not with the readings, so a denial clears what is shown but not which machine was chosen.
  // LiveUsage has a key per sign-in, so another person starts again.
  const [selected, setSelected] = useState<string>();
  const firstNodeId = res.data?.usage.nodes[0]?.node_id;
  if (selected === undefined && firstNodeId) setSelected(firstNodeId);
  const [refreshing, setRefreshing] = useState(false);
  const [refreshed, setRefreshed] = useState(false);
  async function refresh() {
    if (refreshing) return;
    setRefreshing(true);
    await res.reload();
    setRefreshing(false);
    setRefreshed(true);
  }
  return (
    <div className="dash-stack">
      <PageHeader title="Live usage" actions={<Button aria-disabled={refreshing} onClick={() => void refresh()}>Refresh usage</Button>} />
      <p role="status" className="om-visually-hidden">
        {refreshing ? 'Refreshing usage…' : refreshed && res.data && !res.error ? 'Usage refreshed.' : ''}
      </p>
      <Load res={res} what="Loading live usage">
        {(answer) => answer && res.error?.status !== 401 ? (
          <UsageReadings {...answer} failed={!!res.error} selected={selected ?? ''} onSelect={setSelected} />
        ) : <p role="status">Usage measurements are unavailable for this account.</p>}
      </Load>
    </div>
  );
}

function UsageReadings({ usage, askedAt, failed, selected, onSelect }: {
  usage: Usage; askedAt: number; failed: boolean; selected: string; onSelect: (nodeId: string) => void;
}) {
  const { nodes, apps } = usage;
  const node = nodes.find(n => n.node_id === selected);
  useNow();
  const now = steadyNow();
  const hubNow = Date.parse(usage.at) + Math.max(0, now - askedAt);
  const sampled = apps.sampled_at && Number.isFinite(hubNow) ? secondsSince(apps.sampled_at, hubNow) : null;
  const appsStale = failed || apps.stale || sampled === null || sampled >= STALE_AFTER_S;
  return (
    <>
      {failed && <p className="om-note om-tone-warn" role="status">Could not refresh usage. Showing the last hub response.</p>}
      {nodes.length > 0 && (
        <label>Machine{' '}
          <select value={selected} onChange={event => onSelect(event.currentTarget.value)}>
            {!node && <option value={selected} disabled>{selected ? 'Selected machine unavailable' : 'Choose a machine'}</option>}
            {nodes.map(n => <option key={n.node_id} value={n.node_id}>{n.hostname ? `${n.hostname} (${n.node_id})` : n.node_id}</option>)}
          </select>
        </label>
      )}
      {node ? <MachineCard n={node} hubNow={hubNow} askedAt={askedAt} now={now} failed={failed} />
        : selected ? <p role="status">No readings for the selected machine.</p> : null}
      {!nodes.length && (
        <EmptyState icon="nodes" title="No machines have reported yet">
          <p>The hub lists a machine after its first heartbeat.</p>
        </EmptyState>
      )}
      <Card title="Apps across machines" subtitle="Usage reported by the app runtime, summed across machines.">
        {apps.source !== 'kubernetes' ? <p role="status">No per-app measurements are available from the app runtime.</p> : (
          <>
            {sampled !== null && apps.sampled_at
              ? <p>Hub read the app runtime <MeasuredAt at={apps.sampled_at} /> ({formatAgo(sampled)}).</p>
              : <p>App runtime read time unavailable.</p>}
            {appsStale && <p className="om-note om-tone-warn" role="status">App measurements are out of date.</p>}
            <Table
              caption="CPU, memory and disk per visible app across machines"
              hideCaption
              columns={COLUMNS}
              rows={apps.items}
              rowKey={(a) => a.app_id}
              initialSort={{ key: 'cpu', dir: 'desc' }}
              empty={<p>No app measurements to show for this account.</p>}
            />
          </>
        )}
      </Card>
    </>
  );
}
