// SPDX-License-Identifier: Apache-2.0
// One page for everything that joined, whatever it is: what it is, how it is and since when, what runs on it, its link,
// where it is, what happened with it lately, and only what the hub offers for it. What the hub does not say is named.
import { useRef, useState, type ReactNode } from 'react';
import { Link } from 'react-router';
import type { components } from '@onemind/sdk';
import { Button, Card, PageHeader, StatusPill, formatAgo, secondsSince } from '@onemind/ui';
import type { MachineRecord } from '../../../api/types';
import { useHub } from '../../../data/hub';
import { toAuditEntry } from '../../../data/audit';
import { formatDate } from '../../../i18n';
import { useGateway, viaSdk } from '../../../lib/gateway';
import { usePoll, type Polled } from '../../../lib/hooks';
import { useSignedIn } from '../../../session';
import { useShell } from '../../../shell/Shell';
import { FleetActions, HEALTH_TONE, KIND_WORDS, kindWord, reports, ROLLOUT_WORDS, useFleet, type Member } from '../../OneFleet';
import { WakeControls } from '../../Nodes';
import { NodeMetrics } from '../../nodes/NodeMetrics';
import { WORD } from './FabricOverview';
import { mayOpen, PARTS, partPath, thingPath, type Part } from './parts';

type Engine = components['schemas']['EngineView'];
type Audit = components['schemas']['AuditRecord'];
const Fact = ({ name, children }: { name: string; children: ReactNode }) => <div><dt>{name}</dt><dd>{children}</dd></div>;

export function FabricThing({ id, from }: { id: string; from: Part }) {
  const { token, mock } = useSignedIn();
  const back = <p className="fab-more"><Link to={partPath(from.id)}>All {from.label.toLowerCase()}</Link></p>;
  if (mock) return <><PageHeader title="Not here" />{back}<p className="om-note">Fabric reads a real box. Sign in to one to see its machines and devices.</p></>;
  return <>{back}<LiveThing token={token} id={id} /></>;
}

function LiveThing({ token, id }: { token: string; id: string }) {
  const fleet = useFleet(token);
  const hub = useHub();
  const { view, role } = useShell();
  const [done, setDone] = useState('');
  const m = fleet.data?.members.find(one => one.id === id);
  const said = done && <p role="status">{done}</p>;
  if (!m) {
    if (!fleet.data && !fleet.error) return <><PageHeader title="Reading…" /></>;
    const unread = !fleet.data || fleet.data.sources.some(s => s.state === 'unavailable' || s.state === 'not_allowed');
    return <><PageHeader title={unread ? 'This could not be read' : 'Not joined any more'} lede={unread ? 'The hub did not say whether this is still a part of your OneMind.' : 'Nothing with this address belongs to your OneMind now.'} />{said}
      {unread && <p><Button size="sm" onClick={() => void fleet.reload()}>Try again</Button></p>}</>;
  }
  const computer = m.kind === 'hub' || m.kind === 'node';
  const nodeId = computer ? m.id.slice('node:'.length) : undefined;
  const old = !!fleet.error;
  return <>
    <PageHeader title={m.name} lede={[kindWord(m), m.role && !['hub', 'vm', 'mesh', m.kind].includes(m.role) ? m.role : '', m.detail].filter(Boolean).join(' · ')} />
    {old && <p className="om-note om-tone-warn" role="status">The hub does not answer now. This is the last it said.</p>}
    {said}
    <Card title="How it is">
      <p><StatusPill tone={old ? 'neutral' : HEALTH_TONE[m.health] ?? 'neutral'} label={m.health === 'unknown' && !reports(m) ? 'the hub does not hear how it is' : WORD[m.health] ?? m.health} detail={m.last_seen ? `last heard ${formatAgo(secondsSince(m.last_seen, hub.now))}` : 'the hub does not say since when'} /></p>
      <dl className="om-facts">
        <Fact name="Version">{m.os?.version ?? 'Not reported'}{m.os?.available_version && m.os.available_version !== m.os.version ? `, ${m.os.available_version} on offer` : ''}</Fact>
        {m.rollout && <Fact name="Update">{[m.rollout.version, ROLLOUT_WORDS[m.rollout.state] ?? m.rollout.state].filter(Boolean).join(' · ')}</Fact>}
        <Fact name="Place">{m.location ? <><Link to="/map">On OneMap</Link>, from the {m.location.source}{typeof m.location.accuracy_m === 'number' ? `, within ${Math.round(m.location.accuracy_m)} m` : ''}</> : 'Not reported'}</Fact>
      </dl>
      {nodeId && <div className="dash-actions"><NodeMetrics nodeId={nodeId} label={m.name} /></div>}
    </Card>
    {nodeId && <Runs token={token} nodeId={nodeId} />}
    {nodeId && mayOpen(PARTS.find(p => p.id === 'messages')!, view, role) && <LinkCard token={token} nodeId={nodeId} hub={m.kind === 'hub'} />}
    <Card title="Lately">{nodeId ? <Lately key={nodeId} token={token} nodeId={nodeId} /> : <p>The hub keeps no events for a single {(KIND_WORDS[m.kind] ?? 'thing').toLowerCase()} yet. <Link to="/activity">Everything that happened</Link></p>}</Card>
    <Card title="What you can do">
      <div className="dash-actions"><FleetActions member={m} reload={fleet.reload} onDone={setDone} />{own(m)}</div>
      {!m.actions?.length && !(m.kind === 'node' && m.health === 'offline') && <p className="om-hint">{role === 'owner' ? 'The hub offers no action of its own for this one.' : 'Only an owner is offered actions here.'}</p>}
      {m.kind === 'node' && m.health === 'offline' && nodeId && <WakeControls nodeId={nodeId} disabled={old || hub.freshness !== 'live' || hub.canRequest === 'no'} />}
    </Card>
  </>;
}

/** The page of its own that this kind had already. */
function own(m: Member) {
  if (m.kind === 'vm') return <Link to={`/machines/${encodeURIComponent(m.name)}`}>Open its screen</Link>;
  if (m.kind === 'phone') return <Link to={partPath('phones')}>What it lends</Link>;
  if (m.kind === 'integration_device') return <Link to={partPath('devices')}>Its integration</Link>;
  return null;
}

/** What a source says, or in words that it does not. */
function Said<T>({ res, children }: { res: Polled<T>; children: (data: T) => ReactNode }) {
  if (res.data !== undefined && !res.error) return children(res.data);
  if (res.error?.status === 403) return <p>This is not shown to you.</p>;
  return <p role="status">{res.error ? 'This could not be read now.' : 'Reading…'}</p>;
}

function Runs({ token, nodeId }: { token: string; nodeId: string }) {
  const sdk = useGateway(token);
  const machines = usePoll(() => viaSdk(() => sdk.call<MachineRecord[]>({ method: 'GET', path: '/v1/machines' })), 30_000);
  return <Card title="What runs on it">
    <Said res={machines}>{all => {
      const mine = all.filter(one => one.node_id === nodeId);
      return mine.length ? <ul aria-label="Virtual machines on it">{mine.map(one => <li key={one.name}><Link to={thingPath(`vm:${one.name}`)}>{one.name}</Link>, virtual machine, {one.state}</li>)}</ul> : <p>No virtual machine.</p>;
    }}</Said>
    <p className="om-hint">The hub does not say yet which app runs on which computer. <Link to={partPath('services')}>All apps and services</Link></p>
  </Card>;
}

function LinkCard({ token, nodeId, hub }: { token: string; nodeId: string; hub: boolean }) {
  const sdk = useGateway(token);
  const engine = usePoll(() => viaSdk(() => sdk.call<Engine>({ method: 'GET', path: '/v1/engine' })), 15_000);
  return <Card title="Its link">
    <Said res={engine}>{e => {
      const n = (e.nodes ?? []).find(one => one.node_id === nodeId);
      if (hub && !n) return <p>{e.monitor.state === 'up' ? 'NATS runs here. The other computers link to it.' : 'NATS runs here, but it does not answer.'}</p>;
      if (!n || e.monitor.state !== 'up') return <p>NATS says nothing about this computer.</p>;
      return <dl className="om-facts">
        <Fact name="To the hub">{n.link === 'up' ? 'Linked' : n.link === 'down' ? 'Not linked' : 'Not known'}</Fact>
        <Fact name="Delay">{n.rtt ?? 'Not reported'}</Fact>
        <Fact name="Messages waiting">{typeof n.outbox?.lag === 'number' ? n.outbox.lag : 'Not reported'}</Fact>
      </dl>;
    }}</Said>
    <p className="fab-more"><Link to={partPath('messages')}>Messages</Link></p>
  </Card>;
}

const PAGE = 500, LATEST = 6;
function Lately({ token, nodeId }: { token: string; nodeId: string }) {
  const sdk = useGateway(token);
  // Read so far: the newest events, and the number of the last one. After the first time only newer ones are asked for.
  const read = useRef<{ last: Audit[]; after: number }>({ last: [], after: 0 });
  const events = usePoll(async () => {
    // The hub answers oldest first: read the last week to its end, so what is shown is really the newest.
    const since = new Date(Date.now() - 7 * 86_400_000).toISOString();
    for (let page = 0; page < 6; page++) {
      const rows = await viaSdk(() => sdk.call<Audit[]>({ method: 'GET', path: `/v1/audit/events?${new URLSearchParams({ node_id: nodeId, since, limit: String(PAGE), after_seq: String(read.current.after) })}` }));
      const last = [...read.current.last, ...rows.filter(row => row.seq > read.current.after)].slice(-LATEST);
      read.current = { last, after: Math.max(read.current.after, rows.at(-1)?.seq ?? 0) };
      if (rows.length < PAGE) return last.filter(row => Date.parse(row.ts) >= Date.parse(since)).reverse().map(toAuditEntry);
    }
    return null;
  }, 60_000);
  return <Said res={events}>{rows => !rows ? <p>There is too much to show here. <Link to="/activity">See Activity</Link></p>
    : rows.length ? <ul aria-label="Recent events">{rows.map(row => <li key={row.seq}><Link to={`/activity?entry=${row.seq}`}>{row.text}</Link> <small className="om-hint">{formatDate(row.at, { dateStyle: 'medium', timeStyle: 'short' })}</small></li>)}</ul>
    : <p>Nothing in the last seven days.</p>}</Said>;
}
