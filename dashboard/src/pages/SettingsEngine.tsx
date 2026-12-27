// SPDX-License-Identifier: Apache-2.0
// The Messages part of Fabric (it was the Engine card of Settings, issue #619): the NATS server every computer talks
// over, from GET /v1/engine. Everybody who may read it gets three plain facts: does it run, how many computers are
// linked, how full its message storage is. The owner also gets the server's own numbers and the link of each computer,
// by name. Everything is the hub's own reading of NATS; a number nobody reported says so and is never 0.
import type { ReactNode } from 'react';
import { OneMindError, type components } from '@onemind/sdk';
import { Link } from 'react-router';
import { Card, Meter, StatusPill, Table, formatAgo, type Column } from '@onemind/ui';
import { ApiError } from '../api/types';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';
import { useGateway } from '../lib/gateway';
import { useFleet } from './OneFleet';
import { partPath, thingPath } from './fabric/app/parts';

type Engine = components['schemas']['EngineView'];
type EngineNode = components['schemas']['EngineNode'];
type EngineAccount = components['schemas']['EngineAccount'];

export const ENGINE_REFRESH_MS = 5_000;

const mib = (b: number | null | undefined) => (typeof b === 'number' ? `${(b / 1048576).toFixed(1)} MiB` : '–');
const num = (n: number | null | undefined) => (typeof n === 'number' ? String(n) : '–');
const count = (n: number | null | undefined) => (typeof n === 'number' ? n.toLocaleString() : 'Not reported');

function apiError(e: unknown) {
  return e instanceof OneMindError ? new ApiError(e.status, e.status === 401 ? 'unauthenticated' : e.status === 403 ? 'permission_denied' : 'unknown', e.message, e.reason) : e;
}

const nodeColumns = (names: ReadonlyMap<string, string>): Column<EngineNode>[] => [
  { key: 'node', header: 'Computer', render: (n) => <Link to={thingPath(`node:${n.node_id}`)}>{names.get(n.node_id) ?? n.node_id}</Link>, sortValue: (n) => names.get(n.node_id) ?? n.node_id },
  {
    key: 'link',
    header: 'Link',
    render: (n) => <StatusPill tone={n.link === 'up' ? 'ok' : n.link === 'down' ? 'warn' : 'neutral'} label={n.link === 'up' ? 'Linked' : n.link === 'down' ? 'Not linked' : 'Not known'} />,
    sortValue: (n) => n.link,
  },
  { key: 'lag', header: 'Messages waiting', align: 'end', render: (n) => num(n.outbox?.lag), sortValue: (n) => n.outbox?.lag ?? -1 },
  { key: 'rtt', header: 'Delay', align: 'end', render: (n) => n.rtt ?? '–' },
  { key: 'heard', header: 'Last message', align: 'end', render: (n) => (typeof n.outbox?.last_active_s === 'number' ? formatAgo(Math.round(n.outbox.last_active_s)) : '–') },
];

const ACCOUNT_COLUMNS: Column<EngineAccount>[] = [
  { key: 'account', header: 'Account', render: (a) => <code>{a.account}</code>, sortValue: (a) => a.account },
  { key: 'conns', header: 'Connections', align: 'end', render: (a) => String(a.connections), sortValue: (a) => a.connections },
  { key: 'leafs', header: 'Leaf links', align: 'end', render: (a) => String(a.leafnodes), sortValue: (a) => a.leafnodes },
];

export function SettingsEngine() {
  const { token, mock } = useSignedIn();
  if (mock) {
    return (
      <Card title="NATS server">
        <p role="status">Connect to a real hub to see its messages. Demo mode has no engine data.</p>
      </Card>
    );
  }
  return <LiveEngine token={token} />;
}

function LiveEngine({ token }: { token: string }) {
  const client = useGateway(token);
  const res = usePoll(async () => {
    try {
      return await client.call<Engine>({ method: 'GET', path: '/v1/engine' });
    } catch (e) {
      throw apiError(e);
    }
  }, ENGINE_REFRESH_MS);
  // A child's role has no monitoring:read: the panel is simply not there for them.
  if (res.error?.status === 403) return null;
  const e = res.data;
  if (!e) return <Card title="NATS server"><p className="om-hint" role="status">{res.error ? 'NATS could not be read: the hub did not answer.' : 'Loading…'}</p></Card>;
  return <>
    {res.error && <p className="om-note om-tone-warn" role="status">Could not refresh: showing the last reading, not live.</p>}
    <Server e={e} />
    <Storage js={e.jetstream} />
    {e.scope !== 'summary' && <Links nodes={e.nodes ?? []} token={token} />}
    {e.scope === 'all' && <Accounts e={e} />}
    <p className="fab-more"><Link to={partPath('live')}>See the messages go by in Live events</Link></p>
  </>;
}

const NOT = 'Not reported';
const Fact = ({ name, children }: { name: string; children: ReactNode }) => <div><dt>{name}</dt><dd>{children}</dd></div>;

function Server({ e }: { e: Engine }) {
  const up = e.monitor.state === 'up', running = up && e.health.status === 'ok';
  const joined = e.links.up + e.links.down;
  const s = e.server;
  return <Card title="NATS server" subtitle="The hub reads it every few seconds.">
    <p>
      <StatusPill tone={running ? 'ok' : 'warn'} label={running ? 'Running' : up ? 'Not healthy' : 'Not answering'} />{' '}
      {/* A server that does not answer says nothing about who is linked: 0 would read as "nobody". */}
      {joined === 0 ? (up ? 'No other computer is linked yet.' : 'It does not say which computers are linked.')
        : `${e.links.up} ${e.links.up === 1 ? 'computer' : 'computers'} linked${e.links.down ? `, ${e.links.down} not linked` : ''}.`}
    </p>
    {e.health.status === 'unavailable' && e.health.error && <p className="om-hint">NATS says: {e.health.error}</p>}
    {e.scope === 'all' && <>
      <dl className="om-facts">
        <Fact name="Running for">{s?.uptime ?? NOT}</Fact>
        <Fact name="Version">{s?.version ?? NOT}</Fact>
        <Fact name="Connections now">{count(s?.connections)}</Fact>
        <Fact name="Messages in">{count(s?.in_msgs)}</Fact>
        <Fact name="Messages out">{count(s?.out_msgs)}</Fact>
        <Fact name="Receivers too slow">{count(e.slow_consumers?.total)}</Fact>
      </dl>
      <p className="om-hint">Messages are counted since the server started. The hub does not keep how many there were each second.</p>
    </>}
  </Card>;
}

function Storage({ js }: { js: Engine['jetstream'] }) {
  return <Card title="Message storage" subtitle="What NATS keeps on the disk of the hub.">
    {js.state === 'refused' ? <p className="om-note om-tone-warn" role="status">The message store is switched off because it has no size limit. {js.reason}</p>
      : js.enabled && typeof js.used_bytes === 'number' && typeof js.cap_bytes === 'number' && js.cap_bytes > 0
        ? <Meter label="Message store" value={js.used_bytes} max={js.cap_bytes} valueText={`${mib(js.used_bytes)} of ${mib(js.cap_bytes)} used`} />
        : <p className="om-hint">Message store: {js.enabled === false ? 'off' : 'not reported'}.</p>}
    {js.enabled && js.state !== 'refused' && <dl className="om-facts"><Fact name="Streams">{count(js.streams)}</Fact><Fact name="Readers">{count(js.consumers)}</Fact></dl>}
  </Card>;
}

function Links({ nodes, token }: { nodes: EngineNode[]; token: string }) {
  // Only for the names. Without them the table shows the code each computer has.
  const fleet = useFleet(token);
  const names = new Map((fleet.data?.members ?? []).filter((m) => m.id.startsWith('node:')).map((m) => [m.id.slice('node:'.length), m.name]));
  return <Card title="The link of each computer">
    {nodes.length ? <Table caption="Computers and their link to the hub" columns={nodeColumns(names)} rows={nodes} rowKey={(n) => n.node_id} initialSort={{ key: 'node', dir: 'asc' }} empty={<p>No other computer has joined.</p>} />
      : <p>No other computer has joined. <Link to={partPath('add')}>Add one</Link></p>}
  </Card>;
}

function Accounts({ e }: { e: Engine }) {
  return <details className="dash-tech">
    <summary>Technical details</summary>
    <Table caption="Connections per NATS account" columns={ACCOUNT_COLUMNS} rows={e.accounts ?? []} rowKey={(a) => a.account} empty={<p>No connections.</p>} />
    {e.connections_truncated && <p className="om-hint">There are more connections than the hub reads at once, so these counts are too low.</p>}
    <p className="om-hint">Read from <code>GET /v1/engine</code>. On the box: <code>onemind nats status</code>.</p>
  </details>;
}
