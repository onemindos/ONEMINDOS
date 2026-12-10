// SPDX-License-Identifier: Apache-2.0
import { Link } from 'react-router';
import { Button, Card, StatusPill, type FabricNode, type FabricSummary } from '@onemind/ui';
import type { AuditRecord } from '@onemind/sdk';
import { formatDate } from '../../i18n';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { Load } from '../parts';

const NODE_STATES = new Map([['online', 'Online'], ['stale', 'Stale'], ['offline', 'Offline']]);
const EVENT_LABELS = new Map([
  ['node.joined', 'Joined'], ['node.online', 'Back online'], ['node.stale', 'Stale'], ['node.offline', 'Offline'],
]);
const AUDIT_WINDOW = 250;

function linkState(node: FabricNode) {
  if (node.state !== 'online' || node.leaf_link === 'none') return 'Bus link unconfirmed';
  return node.leaf_link === 'up' ? 'Bus link up' : 'Bus link down';
}

export function NodeTopology() {
  const { token, mock } = useSignedIn();
  return <Card title="Joined-node topology">{mock ? <p>Connect to a hub to see its nodes.</p> : <LiveTopology key={token} token={token} />}</Card>;
}

function LiveTopology({ token }: { token: string }) {
  const sdk = useGateway(token);
  const fabric = usePoll(() => viaSdk(() => sdk.call<FabricSummary>({ method: 'GET', path: '/v1/fabric' })), 30_000);
  return <Load res={fabric.error ? { ...fabric, data: undefined } : fabric} what="joined-node topology">{summary => {
    const nodes = summary.nodes.filter(node => NODE_STATES.has(node.state));
    return <>
      <p>{summary.hub_node_id ? <>Hub <strong>{summary.hub_node_id}</strong></> : 'Hub identity unavailable.'}</p>
      {nodes.length ? <ul className="dash-stack" aria-label="Joined nodes">{nodes.map(node =>
        <li key={node.node_id}>
          <strong>{node.hostname || node.node_id}</strong> · {node.role}{' '}
          <StatusPill tone={node.state === 'online' ? 'ok' : 'warn'} label={NODE_STATES.get(node.state) ?? ''} />
          <div>{linkState(node)}</div>
        </li>
      )}</ul> : <p>No joined workers or leaves reported.</p>}
    </>;
  }}</Load>;
}

function eventSubject(event: AuditRecord) {
  const payload: unknown = event.data.payload;
  if (!payload || typeof payload !== 'object' || !('node_id' in payload) || typeof payload.node_id !== 'string') return;
  const name = 'hostname' in payload && typeof payload.hostname === 'string' ? payload.hostname : undefined;
  return name || payload.node_id;
}

export function NodeEvents() {
  const { token, mock } = useSignedIn();
  return <Card title="Recent node events">{mock ? <p>Connect to a hub to see its node events.</p> : <LiveNodeEvents key={token} token={token} />}</Card>;
}

function LiveNodeEvents({ token }: { token: string }) {
  const sdk = useGateway(token);
  const audit = usePoll(async () => {
    const { head } = await viaSdk(sdk.audit.verify);
    if (!head) return [];
    const { records } = await viaSdk(() => sdk.audit.list({
      event: [...EVENT_LABELS.keys()].join(','), afterSeq: Math.max(0, head.seq - AUDIT_WINDOW), limit: AUDIT_WINDOW,
    }));
    return records.flatMap(record => {
      const node = eventSubject(record);
      const event = EVENT_LABELS.get(record.event);
      return node && event ? [{ ...record, node, event }] : [];
    }).slice(-20).reverse();
  }, 0);
  return <Load res={audit.error ? { ...audit, data: undefined } : audit} what="node events">{rows => <>
    {rows.length ? <ol aria-label="Recorded node events" className="dash-stack">{rows.map(row =>
      <li key={row.seq}>
        <strong>{row.node}</strong> · {row.event}{' '}
        <Link to={`/activity?entry=${row.seq}`} aria-label={`Open ${row.node} audit entry ${row.seq}`}>
          <time dateTime={row.ts}>{formatDate(row.ts)}</time>
        </Link>
      </li>
    )}</ol> : <p>No node events in the latest {AUDIT_WINDOW} audit entries.</p>}
    <Button size="sm" variant="secondary" onClick={() => void audit.reload()}>Refresh node events</Button>
  </>}</Load>;
}
