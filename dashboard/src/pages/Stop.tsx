// SPDX-License-Identifier: Apache-2.0
import { useState } from 'react';
import type { components } from '@onemind/sdk';
import { Button, Card, PageHeader, StatusPill } from '@onemind/ui';
import type { MachineRecord } from '../api/types';
import type { SessionInfo, TokenInfo } from '../api/wiring';
import { resumeCancelledMessage, STOP_NOT_TAKEN } from '../data/agentStop';
import { useHub } from '../data/hub';
import { useGateway } from '../lib/gateway';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';
import { useStopControls, type Change } from '../shell/stop/StopControls';
import { StopHolds } from './StopHolds';
import { StopMotion } from './StopMotion';

const GROUPS = ['AI agents', 'Apps', 'Machines', 'Automations', 'Sessions and tokens', 'Network'] as const;
type Group = (typeof GROUPS)[number];

type Row = { key: string; title: string; stopped?: boolean; change?: Change; status?: string };

function from<T>(source: PromiseSettledResult<T[]> | undefined, rows: (item: T) => Row): Row[] {
  return source?.status === 'fulfilled' && Array.isArray(source.value) ? source.value.map(rows) : [];
}

function StopPanel({ state }: { state: NonNullable<ReturnType<typeof useStopControls>> }) {
  const { owner, agents, rules, kill, failed, pending, setConfirm } = state;
  const { token } = useSignedIn();
  const sdk = useGateway(token);
  const hub = useHub();
  const inventory = usePoll(async () => !owner ? undefined : Promise.allSettled([
    sdk.call<components['schemas']['GeoSite'][]>({ method: 'GET', path: '/v1/sites' }),
    sdk.call<MachineRecord[]>({ method: 'GET', path: '/v1/machines' }),
    sdk.call<SessionInfo[]>({ method: 'GET', path: '/v1/auth/sessions' }),
    sdk.call<TokenInfo[]>({ method: 'GET', path: '/v1/tokens' }),
    sdk.network.view(),
  ] as const), owner ? 60_000 : 0);
  const [group, setGroup] = useState<Group | ''>('');
  const [place, setPlace] = useState('');
  const [legacy, setLegacy] = useState(false);
  const [duration, setDuration] = useState('resume');
  const timed = duration !== 'resume';
  const global = kill.error || pending === 'all' ? undefined : kill.data?.on;
  // A refused stop can be pressed again even while the state cannot be read: stopping only takes access away.
  const stopAgain = failed?.stopRefused === true && global !== true;
  const [sites, machines, sessions, tokens, network] = inventory.data ?? [];
  const siteChoices = sites?.status === 'fulfilled' && Array.isArray(sites.value) ? sites.value : [];
  const groups = group ? [group] : GROUPS;
  const rows: Record<Group, Row[]> = {
    'AI agents': (agents.data ?? []).map(item => {
      const known = typeof item.cancelled === 'boolean' && !agents.error;
      const blocked = known && global === true && !item.cancelled;
      return {
        key: `agent:${item.id}`, title: item.id,
        stopped: known ? item.cancelled || blocked : undefined,
        change: known ? { kind: 'agent', id: item.id, name: item.id, stop: !item.cancelled } : undefined,
        status: known ? item.cancelled ? 'Cancelled' : blocked ? 'Requests blocked' : 'Not cancelled' : undefined,
      };
    }),
    Apps: (hub.apps.data ?? []).filter(item => item.installed).map(item => ({ key: item.id, title: item.name || item.id })),
    Machines: from(machines, item => ({ key: item.name, title: item.name })),
    Automations: (rules.data ?? []).map(item => {
      const known = typeof item.enabled === 'boolean' && !rules.error;
      return {
        key: `rule:${item.id}`, title: item.name, stopped: known ? !item.enabled : undefined,
        change: known ? { kind: 'rule', id: item.id, name: item.name, stop: !!item.enabled } : undefined,
        status: known ? item.enabled ? 'Enabled' : 'Paused' : undefined,
      };
    }),
    'Sessions and tokens': [
      ...from(sessions, item => ({ key: `session:${item.id}`, title: `${item.client}${item.current ? ' (this session)' : ''}` })),
      ...from(tokens, item => ({ key: `token:${item.id}`, title: item.name })),
    ],
    Network: network?.status === 'fulfilled' && network.value.available === true
      ? network.value.interfaces.map(item => ({ key: item.name, title: item.name })) : [],
  };
  const sourceUnavailable: Record<Group, boolean> = {
    'AI agents': Boolean(agents.error),
    Apps: Boolean(hub.apps.error),
    Machines: machines?.status === 'rejected',
    Automations: Boolean(rules.error),
    'Sessions and tokens': sessions?.status === 'rejected' || tokens?.status === 'rejected',
    Network: network?.status === 'rejected' || (network?.status === 'fulfilled' && network.value.available !== true),
  };
  const unresolved = (name: Group) => name === 'AI agents' ? agents.loading
    : name === 'Automations' ? rules.loading
    : name === 'Apps' ? hub.apps.loading : owner && inventory.loading;

  return <div className="dash-stack">
    <PageHeader title="Stop" lede="Review what the hub can pause or block and what it confirms." />
    <Card title="Agent kill switch">
      <p>STOP EVERYTHING blocks AI agent requests and approvals. Already dispatched work may continue.</p>
      <p>{pending === 'all' ? 'Waiting for confirmation…'
        : global === undefined ? (kill.loading ? 'Checking the hub…' : 'State unconfirmed')
        : global ? 'AI agent requests blocked · confirmed' : 'AI agent requests available · confirmed'}</p>
      {!owner && <p>Only the hub owner can stop or resume items.</p>}
      {owner && <div className="dash-actions">
        <Button variant="danger" disabled={timed || (global !== false && !stopAgain) || !!pending} onClick={() => setConfirm({ kind: 'all', stop: true })}>STOP EVERYTHING</Button>
        {global && <Button variant="secondary" disabled={!!pending} onClick={() => setConfirm({ kind: 'all', stop: false })}>Resume AI agents</Button>}
        <Button variant="ghost" disabled={!!pending} onClick={() => { void kill.reload(); void agents.reload(); void rules.reload(); void inventory.reload(); }}>Check hub state</Button>
      </div>}
      {failed?.resumeCancelled
        ? !pending && <p role="status">{resumeCancelledMessage(global)}</p>
        : failed && <p role="alert">Stop change unconfirmed. {stopAgain ? STOP_NOT_TAKEN : failed.message}</p>}
    </Card>
    {owner && <StopHolds />}
    {owner && <StopMotion />}
    <div className="stop-filters">
      <label>Group <select value={group} onChange={event => setGroup(event.currentTarget.value as Group | '')}>
        <option value="">All groups</option>{GROUPS.map(item => <option key={item}>{item}</option>)}
      </select></label>
      <label>Place <select value={place} onChange={event => setPlace(event.currentTarget.value)}>
        <option value="">All places</option>{siteChoices.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select></label>
      <label>Duration <select value={duration} onChange={event => setDuration(event.currentTarget.value)}>
        <option value="15">15 minutes</option><option value="60">1 hour</option><option value="resume">Until resume</option>
      </select></label>
      <label><input type="checkbox" checked={legacy} onChange={event => setLegacy(event.currentTarget.checked)} /> Started by Legacy</label>
    </div>
    {timed && <p role="status">Timed stops are not available yet. Choose Until resume to use Stop.</p>}
    {/* TODO(spaces): Use hub-verified place and Legacy provenance once the gateway reports them for these resources. */}
    {legacy || place
      ? <p role="status">{legacy ? 'No items are confirmed as started by Legacy.' : 'No Stop items have a confirmed association with this place.'}</p>
      : groups.map(name => <Card title={name} key={name}>
        {sourceUnavailable[name] && <p role="status">Hub state unconfirmed for this group.</p>}
        {rows[name].length === 0 ? <p>{unresolved(name) ? 'Checking the hub…' : 'No items reported. Stop controls are not available yet.'}</p>
          : <ul className="stop-rows">{rows[name].map(item => <li key={item.key}>
            <strong>{item.title}</strong>
            <StatusPill dot={false} tone={item.stopped === true && pending !== item.key ? 'bad' : 'neutral'}
              label={pending === item.key ? 'Waiting for confirmation' : item.status ? `${item.status} · confirmed` : 'Unconfirmed'} />
            {owner && item.change
              ? <Button size="sm" variant={item.change.stop ? 'danger' : 'secondary'} disabled={!!pending || (timed && item.change.stop)}
                onClick={() => setConfirm(item.change)} aria-label={`${item.change.stop ? (item.change.kind === 'agent' ? 'Cancel' : 'Pause') : 'Resume'} ${item.title}`}>
                {item.change.stop ? (item.change.kind === 'agent' ? 'Cancel agent' : 'Pause') : 'Resume'}
              </Button>
              : <span className="om-hint">Stop not available yet</span>}
          </li>)}</ul>}
      </Card>)}
  </div>;
}

export function Stop() {
  const state = useStopControls();
  return state ? <StopPanel state={state} /> : <><PageHeader title="Stop" /><p role="status">Stop is not connected yet.</p></>;
}
