// SPDX-License-Identifier: Apache-2.0
// AI & Agents > Agents on this box: each agent's state, its daily budget, stop and resume, and its NATS key.
// GET /v1/agents (list), GET /v1/agents/{name}, PUT .../budget, POST .../cancel, POST .../resume, and
// GET, PUT, DELETE .../nats-key. Raising a budget, resuming a stopped agent and setting or removing a key ask for an
// identity check (the client handles it); stopping needs none. The key shown is only its first and last characters.
import { useState } from 'react';
import { Button, Card, Dialog, StatusPill, Table, type Column } from '@onemind/ui';
import type { AgentNatsKey, AgentView, OneMindApi } from '../api/client';
import { agentName, maskKey, NoteLine, useOp } from '../lib/ownerOp';
import { usePoll } from '../lib/hooks';

export type AgentsApi = Pick<OneMindApi, 'agents' | 'agent' | 'setAgentBudget' | 'cancelAgent' | 'resumeAgent' | 'agentNatsKey' | 'setAgentNatsKey' | 'removeAgentNatsKey'>;

const state = (a: AgentView) => (a.cancelled ? <StatusPill tone="bad" label="Stopped" glyph="bad" /> : <StatusPill tone="ok" label="Allowed to work" glyph="ok" />);

export function AgentsOnBox({ api }: { api: AgentsApi }) {
  const list = usePoll(() => api.agents(), 15_000);
  const [pick, setPick] = useState<string>();
  const cols: Column<AgentView>[] = [
    { key: 'name', header: 'Agent', render: (a) => <Button size="sm" variant="ghost" aria-label={`Open ${agentName(a.id)}`} onClick={() => setPick(a.id)}>{agentName(a.id)}</Button>, sortValue: (a) => a.id },
    { key: 'state', header: 'State', render: state },
    { key: 'used', header: 'Used today', render: (a) => `${a.used_24h} of ${a.budget_per_day}`, align: 'end' },
    { key: 'wait', header: 'Waiting for a decision', render: (a) => String(a.pending_approvals), align: 'end' },
  ];
  return <Card title="Agents on this box" variant="sunken">
    {list.error && !list.data ? <p role="alert" className="om-note om-tone-bad">Could not read the agents: {list.error.message}</p>
      : !list.data ? <p role="status">Loading agents…</p>
      : <Table caption="Agents on this box" hideCaption columns={cols} rows={list.data} rowKey={(a) => a.id} empty="No agent has joined this box yet. An agent that connects shows up here." />}
    {pick && <AgentDetail key={pick} api={api} id={pick} onChanged={() => void list.reload()} />}
  </Card>;
}

function AgentDetail({ api, id, onChanged }: { api: AgentsApi; id: string; onChanged: () => void }) {
  const name = agentName(id);
  const one = usePoll(() => (api.agent ? api.agent(id) : Promise.reject(new Error('This gateway cannot show one agent.'))), 10_000);
  const op = useOp();
  const [budget, setBudget] = useState<string>();
  const [confirmStop, setConfirmStop] = useState(false);
  const a = one.data;
  if (!a) return <p role={one.error ? 'alert' : 'status'}>{one.error ? `Could not read ${name}: ${one.error.message}` : `Loading ${name}…`}</p>;
  const n = Number(budget ?? a.budget_per_day);
  const valid = Number.isInteger(n) && n >= 0;
  const done = async (job: () => Promise<unknown>, text: string) => { if (await op.run(job, text) !== undefined) { await one.reload(); onChanged(); } };
  return <section aria-label={`Agent ${name}`} className="dash-stack">
    <h3>{name} {state(a)}</h3>
    <p>Used {a.used_24h} of {a.budget_per_day} requests in the last day. {a.pending_approvals} waiting for a decision in Approvals.{a.cancelled && a.cancelled_at ? ` Stopped ${new Date(a.cancelled_at).toLocaleString()}.` : ''}</p>
    <form onSubmit={(e) => { e.preventDefault(); if (valid && api.setAgentBudget) void done(() => api.setAgentBudget!(id, n), `Daily budget for ${name} is now ${n}.`); }}>
      <label>Daily budget (requests a day)<input type="number" min={0} step={1} value={budget ?? String(a.budget_per_day)} onChange={(e) => setBudget(e.target.value)} /></label>{' '}
      <Button type="submit" disabled={op.busy || !valid || n === a.budget_per_day}>Save budget</Button>
      <p className="om-hint">Raising a budget asks you to confirm it is you.</p>
    </form>
    <div className="dash-actions">
      {a.cancelled
        ? <Button variant="primary" disabled={op.busy} onClick={() => void done(() => api.resumeAgent!(id), `${name} may work again.`)}>Let {name} work again</Button>
        : <Button variant="danger" disabled={op.busy} onClick={() => setConfirmStop(true)}>Stop {name}</Button>}
    </div>
    <NoteLine note={op.note} />
    <NatsKey api={api} id={id} name={name} />
    <Dialog open={confirmStop} onClose={() => setConfirmStop(false)} title={`Stop ${name}?`}
      description="This cancels its waiting requests, revokes its sign-in tokens and cuts its connection. You can let it work again afterwards."
      actions={<><Button onClick={() => setConfirmStop(false)}>Keep it running</Button><Button variant="danger" onClick={() => { setConfirmStop(false); void done(() => api.cancelAgent!(id), `${name} is stopped.`); }}>Stop {name}</Button></>} />
  </section>;
}

function NatsKey({ api, id, name }: { api: AgentsApi; id: string; name: string }) {
  const key = usePoll<AgentNatsKey>(() => (api.agentNatsKey ? api.agentNatsKey(id) : Promise.reject(new Error('This gateway cannot show the key.'))), 0);
  const op = useOp();
  const [value, setValue] = useState('');
  const [confirmRemove, setConfirmRemove] = useState(false);
  const k = key.data;
  const done = async (job: () => Promise<unknown>, text: string) => { if (await op.run(job, text) !== undefined) { setValue(''); await key.reload(); } };
  return <Card title="Connection key" level={3}>
    {!k ? <p role={key.error ? 'alert' : 'status'}>{key.error ? `Could not read the key: ${key.error.message}` : 'Loading the key…'}</p> : <>
      <p>{k.nkey ? <>Registered key <code>{maskKey(k.nkey)}</code>{k.added_at ? `, added ${new Date(k.added_at).toLocaleDateString()}` : ''}.</> : `${name} has no connection key yet, so it cannot join the message bus.`}
        {k.disconnect_confirmed === false ? ' The bus has not confirmed it cut this agent off yet.' : ''}</p>
      <p className="om-hint">Only the public key is kept here, and only its first and last characters are shown. The agent keeps its private seed.</p>
      <form onSubmit={(e) => { e.preventDefault(); if (value.trim() && api.setAgentNatsKey) void done(() => api.setAgentNatsKey!(id, value.trim()), `Key saved for ${name}.`); }}>
        <label>{k.nkey ? 'Replace the key' : 'Register a key'} (starts with U)<input type="password" autoComplete="off" value={value} onChange={(e) => setValue(e.target.value)} /></label>{' '}
        <Button type="submit" disabled={op.busy || !value.trim()}>Save key</Button>{' '}
        {k.nkey && <Button type="button" variant="danger" disabled={op.busy} onClick={() => setConfirmRemove(true)}>Remove key</Button>}
      </form>
      <NoteLine note={op.note} />
    </>}
    <Dialog open={confirmRemove} onClose={() => setConfirmRemove(false)} title={`Remove the key for ${name}?`} description={`${name} is disconnected and loses its identity on the bus until a key is registered again.`}
      actions={<><Button onClick={() => setConfirmRemove(false)}>Keep the key</Button><Button variant="danger" onClick={() => { setConfirmRemove(false); void done(() => api.removeAgentNatsKey!(id), `Key removed for ${name}.`); }}>Remove key</Button></>} />
  </Card>;
}
