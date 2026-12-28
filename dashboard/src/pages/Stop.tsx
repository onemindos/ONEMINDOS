// SPDX-License-Identifier: Apache-2.0
import { useState } from 'react';
import { Button, Card, PageHeader, StatusPill } from '@onemind/ui';
import type { MachineRecord } from '../api/types';
import type { SessionInfo, TokenInfo } from '../api/wiring';
import { resumeCancelledMessage, STOP_NOT_TAKEN } from '../data/agentStop';
import { useHub } from '../data/hub';
import { useGateway } from '../lib/gateway';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';
import { useNamedStopTargets } from '../shell/stop/namedStops';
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
  const named = useNamedStopTargets(owner);
  const inventory = usePoll(async () => !owner ? undefined : Promise.allSettled([
    sdk.call<MachineRecord[]>({ method: 'GET', path: '/v1/machines' }),
    sdk.call<SessionInfo[]>({ method: 'GET', path: '/v1/auth/sessions' }),
    sdk.call<TokenInfo[]>({ method: 'GET', path: '/v1/tokens' }),
    sdk.network.view(),
  ] as const), owner ? 60_000 : 0);
  const [group, setGroup] = useState<Group | ''>('');
  const global = kill.error || pending === 'all' ? undefined : kill.data?.on;
  // A refused stop can be pressed again even while the state cannot be read: stopping only takes access away.
  const stopAgain = failed?.stopRefused === true && global !== true;
  const [machines, sessions, tokens, network] = inventory.data ?? [];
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
    Apps: (hub.apps.data ?? []).filter(item => item.installed && !named.app.ids.includes(`app:${item.id}`))
      .map(item => ({ key: item.id, title: item.name || item.id })),
    Machines: from(machines, item => ({ key: item.name, title: item.name })).filter(item => !named.machine.ids.includes(`machine:${item.key}`)),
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
  const available = GROUPS.map(name => ({ name, items: rows[name].filter(item => owner && item.change) }))
    .filter(section => section.items.length > 0);
  const selected = available.length > 1 && available.some(section => section.name === group) ? group : '';
  const unavailable = new Map<string, number>();
  for (const name of GROUPS) {
    for (const item of rows[name]) {
      if (owner && item.change) continue;
      const label = `${item.title} · ${name}`;
      unavailable.set(label, (unavailable.get(label) ?? 0) + 1);
    }
  }
  const unavailableCount = [...unavailable.values()].reduce((total, count) => total + count, 0);
  const unconfirmed = GROUPS.filter(name => sourceUnavailable[name]);

  return <div className="dash-stack">
    <PageHeader title="Stop" lede="Stop AI, apps, virtual machines or everything that moves. Stopping works at once. To go on, the box asks who you are." />
    <Card title="Stop all AI">
      <p>No AI agent can ask for or start anything new. Work already handed out may still finish.</p>
      <p>{pending === 'all' ? 'Waiting for confirmation…'
        : global === undefined ? (kill.loading ? 'Checking the hub…' : 'State unconfirmed')
        : global ? 'AI agents are stopped' : 'AI agents may work now'}</p>
      {!owner && <p>Only the hub owner can stop or resume items.</p>}
      {owner && <div className="dash-actions">
        <Button variant="danger" disabled={(global !== false && !stopAgain) || !!pending} onClick={() => setConfirm({ kind: 'all', stop: true })}>Stop all AI</Button>
        {global && <Button variant="secondary" disabled={!!pending} onClick={() => setConfirm({ kind: 'all', stop: false })}>Resume AI agents</Button>}
        <Button variant="ghost" disabled={!!pending} onClick={() => { void kill.reload(); void agents.reload(); void rules.reload(); void inventory.reload(); }}>Check hub state</Button>
      </div>}
      {failed?.resumeCancelled
        ? !pending && <p role="status">{resumeCancelledMessage(global)}</p>
        : failed && <p role="alert">Stop change unconfirmed. {stopAgain ? STOP_NOT_TAKEN : failed.message}</p>}
    </Card>
    {owner && <StopHolds named={named} />}
    {owner && <StopMotion />}
    {available.length > 1 && <div className="stop-filters">
      <label>Group <select value={selected} onChange={event => setGroup(event.currentTarget.value as Group | '')}>
        <option value="">All groups</option>{available.map(({ name }) => <option key={name}>{name}</option>)}
      </select></label>
    </div>}
    {available.filter(section => !selected || section.name === selected).map(({ name, items }) => <Card title={name} key={name}>
      <ul className="stop-rows">{items.map(({ key, title, stopped, change, status }) => change && <li key={key}>
        <strong>{title}</strong>
        <StatusPill dot={false} tone={stopped === true && pending !== key ? 'bad' : 'neutral'}
          label={pending === key ? 'Waiting for confirmation' : status ? `${status} · confirmed` : 'Unconfirmed'} />
        <Button size="sm" variant={change.stop ? 'danger' : 'secondary'} disabled={!!pending}
          onClick={() => setConfirm(change)} aria-label={`${change.stop ? (change.kind === 'agent' ? 'Cancel' : 'Pause') : 'Resume'} ${title}`}>
          {change.stop ? (change.kind === 'agent' ? 'Cancel agent' : 'Pause') : 'Resume'}
        </Button>
      </li>)}</ul>
    </Card>)}
    {unconfirmed.length > 0 && <p role="status">Hub state unconfirmed for {unconfirmed.join(', ')}.</p>}
    {unavailableCount > 0 && <details className="stop-targets">
      <summary>Stop not available yet ({unavailableCount})</summary>
      <ul>{[...unavailable].map(([label, count]) => <li key={label}>{label}{count > 1 && ` × ${count}`}</li>)}</ul>
    </details>}
  </div>;
}

export function Stop() {
  const state = useStopControls();
  return state ? <StopPanel state={state} /> : <><PageHeader title="Stop" /><p role="status">Stop is not connected yet.</p></>;
}
