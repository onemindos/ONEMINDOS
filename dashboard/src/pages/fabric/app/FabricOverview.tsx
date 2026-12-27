// SPDX-License-Identifier: Apache-2.0
// Fabric's first page: a heading that is true, everything that joined around the hub, and how NATS is doing.
// Only what GET /v1/fleet and GET /v1/engine say; what they do not say is named, never filled in.
import { useState } from 'react';
import { Link, useLocation } from 'react-router';
import type { components } from '@onemind/sdk';
import { Button, Icon, PageHeader, formatAgo, formatBytes, type IconName } from '@onemind/ui';
import { useGateway } from '../../../lib/gateway';
import { useNow, usePoll } from '../../../lib/hooks';
import { useSignedIn } from '../../../session';
import { href } from '../../../shell/routes';
import { useShell } from '../../../shell/Shell';
import { FleetList, isHubsOwn, kindWord, reports, SOURCE_WORDS, useFleet, type FleetView, type Member } from '../../OneFleet';
import { mayOpen, PARTS, partPath, thingPath } from './parts';

type Engine = components['schemas']['EngineView'];
/** More than this around the hub cannot be read: the map then shows one bubble for each kind. */
export const MAP_LIMIT = 12;
export const ICON: Record<string, IconName> = { hub: 'hub', node: 'monitor', vm: 'layers', phone: 'phone', app_device: 'apps', mesh_device: 'network', integration_device: 'radio' };
const PLURAL: Record<string, string> = { node: 'Computers', vm: 'Virtual machines', phone: 'Phones', app_device: 'Apps and browsers', mesh_device: 'Mesh devices', integration_device: 'Devices' };
export const WORD: Record<string, string> = { online: 'online', stale: 'late to answer', offline: 'offline', unknown: 'not heard from yet' };
const stateWord = (m: Member) => (m.health === 'unknown' && !reports(m) ? kindWord(m) : WORD[m.health] ?? m.health);

/** A phone in a pocket or a machine somebody switched off is not online and still nobody's problem. A box that went
 *  silent is, and so is an update that failed. */
export const needsYou = (m: Member) => ((m.kind === 'hub' || m.kind === 'node') && (m.health === 'stale' || m.health === 'offline')) || m.rollout?.state === 'failed';

/** Never better than what is known: "all online" only when every list was read and everything in it is online. */
export function heading(fleet: FleetView | undefined, error: boolean): string {
  if (!fleet) return error ? 'What joined could not be read' : 'Reading what joined…';
  const members = fleet.members.filter(m => !isHubsOwn(m));
  const n = members.length, need = members.filter(needsYou).length;
  const calm = members.filter(m => !needsYou(m));
  const away = calm.filter(m => m.health === 'offline' || m.health === 'stale').length;
  const silent = calm.filter(m => m.health === 'unknown' && reports(m)).length;
  const unread = fleet.sources.some(s => s.state === 'unavailable' || s.state === 'not_allowed');
  const rest = [need && `${need} ${need === 1 ? 'needs' : 'need'} you`, away && `${away} not online`, silent && `${silent} not heard from yet`, unread && 'not everything could be read', error && 'not up to date'].filter(Boolean);
  if (!rest.length && n === 1 && members[0]!.kind === 'hub') return 'Only this hub so far';
  // An app or a browser that never says how it is does not make "all online" true.
  return [`${n} joined`, ...(rest.length ? rest : n && members.every(m => m.health === 'online') ? [n === 1 ? 'online' : 'all online'] : [])].join(', ');
}

export function FabricOverview() {
  const { mock, token, person } = useSignedIn();
  if (mock) return <><PageHeader title="Overview" /><p className="om-note">Fabric reads a real box. Sign in to one to see its machines and devices.</p></>;
  return <LiveOverview key={person} token={token} />;
}

function LiveOverview({ token }: { token: string }) {
  const { view: people, role } = useShell();
  const fleet = useFleet(token);
  // The address of the page this was before opens what it showed: the list.
  const [list, setList] = useState<string | undefined>(useLocation().pathname === '/onefleet' ? 'all' : undefined);
  const now = useNow(10_000);
  const f = fleet.data;
  const gaps = f?.sources.filter(s => s.state !== 'ok') ?? [];
  const need = f?.members.filter(needsYou) ?? [];
  return <>
    <PageHeader title={heading(f, !!fleet.error)} lede={need.length ? `Look at ${need.map(m => m.name).join(', ')}.` : 'Everything that joined this OneMind, around its hub.'} />
    {fleet.error && <p className="om-note om-tone-bad" role="alert">
      {f && fleet.fetchedAt ? `The hub does not answer. This is what it said ${formatAgo(Math.round((now - fleet.fetchedAt) / 1000))}.` : 'The hub did not say what joined.'}{' '}
      <Button size="sm" variant="ghost" onClick={() => void fleet.reload()}>Try again</Button>
    </p>}
    {f && <div className="fab-view" role="group" aria-label="Show as">
      <Button size="sm" variant={list ? 'ghost' : 'secondary'} aria-pressed={!list} onClick={() => setList(undefined)}>Map</Button>
      <Button size="sm" variant={list ? 'secondary' : 'ghost'} aria-pressed={!!list} onClick={() => setList('all')}>List</Button>
    </div>}
    {f && (list ? <FleetList key={list} fleet={fleet} first={list} /> : <FabricMap members={f.members.filter(m => !isHubsOwn(m))} old={!!fleet.error} onKind={setList} />)}
    {gaps.length > 0 && <p className="om-note">Not in this list: {gaps.map(s => `${s.name.replaceAll('_', ' ')} ${SOURCE_WORDS[s.state] ?? s.state}`).join('; ')}.</p>}
    {mayOpen(PARTS.find(p => p.id === 'messages')!, people, role) && <NatsLine token={token} />}
    <p className="fab-more"><Link to={href.network}>Network and mesh in Settings</Link></p>
  </>;
}

/** The spots around the hub, in percent, from the top and clockwise. */
const spot = (i: number, n: number) => { const turn = (i / n) * 2 * Math.PI - Math.PI / 2; return { left: 50 + 39 * Math.cos(turn), top: 50 + 38 * Math.sin(turn) }; };

function FabricMap({ members, old, onKind }: { members: Member[]; /** The hub no longer answers: nothing here is known to be so now. */ old: boolean; onKind: (kind: string) => void }) {
  const hub = members.find(m => m.kind === 'hub'), around = members.filter(m => m !== hub);
  const grouped = around.length > MAP_LIMIT;
  const kinds = [...new Set(around.map(m => m.kind))];
  const n = grouped ? kinds.length : around.length;
  const good = (list: Member[]) => !old && list.every(m => m.health === 'online');
  const lines = grouped ? kinds.map(k => good(around.filter(m => m.kind === k))) : around.map(m => good([m]));
  return <div className="fab-map" data-old={old || undefined}>
    <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
      {lines.map((on, i) => { const to = spot(i, n); return <line key={i} x1="50" y1="50" x2={to.left} y2={to.top} data-on={on || undefined} vectorEffect="non-scaling-stroke" />; })}
    </svg>
    <ul aria-label="Everything that joined">
      <li className="fab-hub" style={{ left: '50%', top: '50%' }}>{hub ? <Thing m={hub} /> : <span className="fab-thing"><span className="fab-dot"><Icon name="hub" size={26} /></span><strong>Hub</strong><small>not reported</small></span>}</li>
      {grouped ? kinds.map((k, i) => {
        const all = around.filter(m => m.kind === k), on = all.filter(m => m.health === 'online').length, need = all.filter(needsYou).length;
        const at = spot(i, n);
        return <li key={k} style={{ left: `${at.left}%`, top: `${at.top}%` }}><button type="button" className="fab-thing" data-health={need ? 'offline' : on === all.length ? 'online' : 'unknown'} onClick={() => onKind(k)}>
          <span className="fab-dot"><Icon name={ICON[k] ?? 'info'} size={20} /><b>{all.length}</b></span><strong>{PLURAL[k] ?? k}</strong><small>{on} online{need ? `, ${need} ${need === 1 ? 'needs' : 'need'} you` : ''}</small>
        </button></li>;
      }) : around.map((m, i) => { const at = spot(i, n); return <li key={m.id} style={{ left: `${at.left}%`, top: `${at.top}%` }}><Thing m={m} /></li>; })}
    </ul>
    {!around.length && <p className="fab-alone">Nothing else has joined yet. <Link to={partPath('add')}>Add something</Link></p>}
  </div>;
}

function Thing({ m }: { m: Member }) {
  const mark = needsYou(m) ? 'alert' : m.health === 'online' ? undefined : m.health === 'unknown' ? (reports(m) ? 'info' : undefined) : 'x';
  return <Link className="fab-thing" to={thingPath(m.id)} data-health={needsYou(m) ? 'offline' : m.health} title={m.name} aria-label={`${m.name}, ${[...new Set([kindWord(m), stateWord(m)])].join(', ')}${needsYou(m) ? ', needs you' : ''}`}>
    <span className="fab-dot"><Icon name={ICON[m.kind] ?? 'info'} size={m.kind === 'hub' ? 26 : 20} />{mark && <i><Icon name={mark} size={12} /></i>}</span>
    <strong>{m.name}</strong><small>{stateWord(m)}</small>
  </Link>;
}

/** NATS in one line. A number the hub does not give is "not reported", never 0. */
function NatsLine({ token }: { token: string }) {
  const sdk = useGateway(token);
  const engine = usePoll(() => sdk.call<Engine>({ method: 'GET', path: '/v1/engine' }), 15_000);
  const e = engine.data;
  // Older hubs may leave the list out.
  const nodes = e?.nodes ?? [];
  const lags = nodes.map(n => n.outbox?.lag);
  const waiting = lags.length && lags.every(l => typeof l === 'number') ? lags.reduce<number>((sum, l) => sum + (l ?? 0), 0) : undefined;
  const js = e?.jetstream;
  const state = !e || engine.error ? (engine.loading ? 'Reading…' : 'Could not be read') : e.monitor.state !== 'up' ? 'Does not answer' : e.health.status === 'ok' ? 'Working' : 'Not healthy';
  const facts: [string, string][] = e && !engine.error && e.monitor.state === 'up' ? [
    ['Computers linked', e.links.up + e.links.down ? `${e.links.up} of ${e.links.up + e.links.down}` : nodes.length ? 'not reported' : 'none joined yet'],
    ['Messages waiting', waiting === undefined ? (nodes.length ? 'not reported' : 'none') : String(waiting)],
    ['Message storage', typeof js?.used_bytes === 'number' ? `${formatBytes(js.used_bytes)}${js.cap_bytes ? ` of ${formatBytes(js.cap_bytes)}` : ''}` : js?.enabled === false ? 'off' : 'not reported'],
  ] : [];
  return <Link className="fab-nats" to={partPath('messages')} data-ok={state === 'Working' || undefined}>
    <Icon name={state === 'Working' ? 'check' : state === 'Reading…' ? 'clock' : 'alert'} size={18} />
    <span><strong>NATS</strong> <small>{state}</small></span>
    {facts.map(([name, value]) => <span key={name}><small>{name}</small> <strong>{value}</strong></span>)}
    <Icon name="chevron" size={14} />
  </Link>;
}
