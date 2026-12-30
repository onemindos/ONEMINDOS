// SPDX-License-Identifier: Apache-2.0
import { useId, useRef, useState, type FormEvent } from 'react';
import { uuid4, type components, type OneMind } from '@onemind/sdk';
import { Button, Card, Dialog, StatusPill } from '@onemind/ui';
import { Link } from 'react-router';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { useShell } from '../../shell/Shell';
import { href } from '../../shell/routes';
import { AccessColumns, TrustBadge, groupByMachine, machineOf } from './AgentAccess';
import { Load, TextField, useBusy, useRun } from '../parts';

type Schemas = components['schemas'];
type Agent = Schemas['AgentObservation'];
type Action = Schemas['Action'];
type Stop = Schemas['StopView'];
type Lobby = Schemas['AgentLobbyView'];
type Revocation = { id: string; registration?: string; confirmed: boolean };

const READ_SCOPES = [
  ['instance:read', 'Read hub information'], ['nodes:read', 'Read nodes'], ['apps:read', 'Read apps'],
  ['alerts:read', 'Read alerts'], ['actions:read:own', 'Read its own requests'], ['audit:read:own', 'Read its own activity'],
] as const;
const WRITE_SCOPES = [
  ['actions:request:app.install', 'Request app installation'], ['actions:request:app.start', 'Request starting apps'],
  ['actions:request:app.stop', 'Request stopping apps'], ['actions:request:app.restart', 'Request restarting apps'],
  ['actions:request:app.update', 'Request updating apps'], ['actions:request:app.remove', 'Request removing apps'],
] as const;
const labelFor = (id: string) => id.replace(/^agent:/, '');
const keyPath = (id: string) => `/v1/agents/${encodeURIComponent(id)}/nats-key`;
// MH-3: a key bound to harness subjects; the broker lets it use nothing else on the agent bus.
const subjectText = ({ harness, owner, instance }: NonNullable<Agent['binding']>) =>
  `Bus subjects agents.*.${harness}.${owner}.${instance}${instance === '*' ? ' (every session)' : ''}`;

export function useLegacyDiscovery(client: OneMind) {
  return usePoll(() => viaSdk(() => client.call<Schemas['AgentDiscoveryView']>({ method: 'GET', path: '/v1/agents/discovered' })));
}

export function LegacyAgentRoster({ client, onOpen }: { client: OneMind; onOpen: () => void }) {
  const discovery = useLegacyDiscovery(client);
  const report = discovery.error ? undefined : discovery.data;
  const joined = report?.agents.filter(agent => agent.state === 'joined') ?? [];
  return <Card title="Agents" aside={<Button size="sm" variant="ghost" onClick={onOpen}>Open Agents tab</Button>}>
    {discovery.error ? <p role="status">Agent discovery is unavailable.</p>
      : !report ? <p role="status">Reading agent discovery…</p>
      : report.connection !== 'live' ? <p role="status">{report.connection === 'off' ? 'Agent discovery is off on this hub.' : 'The hub is disconnected from the agent bus.'}</p>
      : !joined.length ? <p>No joined agents were seen recently.</p>
      : <><ul className="om-legacy-roster">{joined.slice(0, 4).map(agent => <li key={agent.id}>
        <span>{labelFor(agent.id)}</span><TrustBadge trust={agent.trust ?? 'claimed'} />
      </li>)}</ul>
        {joined.length > 4 && <p className="om-hint">{joined.length} joined agents seen recently.</p>}</>}
  </Card>;
}

export function LegacyAgents() {
  const { role } = useShell();
  const { token, mock } = useSignedIn();
  if (role !== 'owner' || mock) return <p className="om-hint">The hub owner manages agents on a connected hub.</p>;
  return <OwnerAgents token={token} />;
}

function OwnerAgents({ token }: { token: string }) {
  const client = useGateway(token);
  const discovery = useLegacyDiscovery(client);
  const stops = usePoll(() => viaSdk(() => client.call<Stop[]>({ method: 'GET', path: '/v1/stop' })));
  const approvals = usePoll(() => viaSdk(() => client.actions.listAll({ state: 'awaiting_approval' })));
  const run = useRun();
  const [busy, doBusy] = useBusy();
  const [scope, setScope] = useState<Agent>();
  const [selectedRevoke, setSelectedRevoke] = useState<{ id: string; registration?: string }>();
  const [revocations, setRevocations] = useState<Revocation[]>([]);
  const [notice, setNotice] = useState('');

  const activeStops = (stops.data ?? []).filter((stop) => stop.active);
  const broadStop = activeStops.some(({ scope }) => scope.kind === 'everything' || (scope.kind === 'category' && scope.id === 'agents'));
  const byAgent = new Map(activeStops.flatMap((stop) => stop.scope.kind === 'started_by' && stop.scope.id?.startsWith('agent:') ? [[stop.scope.id, stop] as const] : []));

  function pause(id: string) {
    const body: Schemas['StopRequest'] = { scope: { kind: 'started_by', id }, level: 'pause', duration: 'until_resumed' };
    return doBusy(() => run(async () => {
      setNotice('');
      await viaSdk(() => client.call<Stop>({ method: 'POST', path: '/v1/stop', body, headers: { 'Idempotency-Key': uuid4() } }));
      await stops.reload();
    }, `Could not pause ${labelFor(id)}`));
  }

  function resume(stop: Stop, id: string) {
    return doBusy(() => run(async () => {
      await viaSdk(() => client.call<Stop>({ method: 'DELETE', path: `/v1/stop/${encodeURIComponent(stop.id)}`, headers: { 'Idempotency-Key': uuid4() } }));
      setNotice(`Pause cleared for ${labelFor(id)}.`);
      await Promise.all([stops.reload(), discovery.reload()]);
    }, `Could not resume ${labelFor(id)}`));
  }

  function revoke(target: { id: string; registration?: string }) {
    return doBusy(() => run(async () => {
      setNotice('');
      const save = (confirmed: boolean) => setRevocations((rows) => [...rows.filter((r) => r.id !== target.id), { ...target, confirmed }]);
      save(false);
      const result = await viaSdk(() => client.call<Schemas['AgentNatsKey']>({ method: 'DELETE', path: keyPath(target.id) }));
      save(result.nkey === null && result.disconnect_confirmed === true);
      setSelectedRevoke(undefined);
      await discovery.reload();
    }, `Could not revoke ${labelFor(target.id)}`));
  }

  return <Card title="Agents plugged into Legacy" aside={<Button size="sm" variant="secondary" onClick={() => void discovery.reload()}>Discover agents</Button>}>
    {notice && <p role="status">{notice}</p>}
    {discovery.error && discovery.data && <p role="status">Agent discovery could not refresh. Showing the last report.</p>}
    {stops.error && <p role="status">Pause status is unavailable. <Button size="sm" variant="ghost" onClick={() => void stops.reload()}>Retry</Button></p>}
    <Load res={discovery} what="Discovering agents">{({ connection, agents }) => {
      const byId = new Map(agents.map((agent) => [agent.id, agent]));
      const ids = [...new Set([...byId.keys(), ...byAgent.keys(), ...revocations.map(({ id }) => id)])];
      return <div className="dash-stack">
        {connection !== 'live' && <p role="status">{connection === 'off' ? 'Agent discovery is off on this hub.' : 'The hub is disconnected from the agent bus.'}</p>}
        {(() => { const cards = ids.map((id) => {
          const agent = byId.get(id);
          const stop = byAgent.get(id);
          const revoked = revocations.find((row) => row.id === id && (!agent || !row.registration || agent.registration === row.registration));
          const waiting = approvals.data?.find((action) => action.type === 'agent.join' && action.state === 'awaiting_approval' && action.params.agent_id === id && action.params.registration === agent?.registration);
          const brokerStopped = stop?.targets.some((target) => target.kind === 'nats' && target.status === 'confirmed');
          const status = revoked ? (revoked.confirmed ? 'Revoked' : 'Broker cutoff unconfirmed')
            : stop || broadStop ? 'Paused' : agent?.state === 'asks_to_join' ? 'Asks to join' : 'Joined';
          const asking = !revoked && agent?.state === 'asks_to_join';
          const node = <Card key={id} level={3} as="article" title={labelFor(id)}
            variant={connection !== 'live' ? 'stale' : 'default'}
            aside={<><StatusPill tone={status === 'Joined' && connection === 'live' ? 'ok' : status === 'Revoked' ? 'neutral' : 'warn'} label={status} />{agent && <TrustBadge trust={agent.trust ?? 'claimed'} />}</>}>
            {agent?.binding && <p className="om-hint">{subjectText(agent.binding)}</p>}
            {agent && <p className="om-hint">Last signal <time dateTime={agent.last_seen}>{new Date(agent.last_seen).toLocaleString()}</time></p>}
            {agent?.state === 'joined' && !revoked && <>
              <AccessColumns granted={agent.scopes} read={READ_SCOPES} write={WRITE_SCOPES} />
              <p>Apps {scopeText(agent.apps)}. Places {scopeText(agent.places)}.</p></>}
            {stop && !brokerStopped && !revoked && <p role="status">The gateway is paused for this agent. The broker cutoff is unconfirmed.</p>}
            {broadStop && !stop && !revoked && <p>Paused by a hub-wide Stop.</p>}
            {revoked?.confirmed && <p role="status">The hub confirmed that the broker disconnected this agent.</p>}
            {revoked && !revoked.confirmed && <Button size="sm" variant="secondary" disabled={busy} onClick={() => void revoke(revoked)}>Retry broker cutoff for {labelFor(id)}</Button>}
            {!revoked && <div className="om-row">
              {agent?.state === 'asks_to_join' && (waiting
                ? <Link to={href.approval(waiting.id)}>Review approval for {labelFor(id)}</Link>
                : <Button size="sm" variant="secondary" disabled={busy || connection !== 'live' || !!discovery.error} onClick={() => setScope(agent)}>Review access for {labelFor(id)}</Button>)}
              {stop ? <Button size="sm" variant="ghost" disabled={busy || !!stops.error} onClick={() => void resume(stop, id)}>Resume {labelFor(id)}</Button>
                : agent?.state === 'joined' && !broadStop && !!stops.data && <Button size="sm" variant="ghost" disabled={busy || !!stops.error} onClick={() => void pause(id)}>Pause {labelFor(id)}</Button>}
              {agent && <Button size="sm" variant="ghost" disabled={busy} onClick={() => setSelectedRevoke({ id, registration: agent.registration })}>Revoke {labelFor(id)}</Button>}
            </div>}
          </Card>;
          return { id, agent, asking, node };
        });
        const asking = cards.filter((c) => c.asking);
        const joined = groupByMachine(cards.filter((c) => !c.asking), (c) => machineOf(c.agent?.binding));
        return <>
          <section aria-label="Asking to join" className="dash-stack">
            <h3>Asking to join</h3>
            {asking.map((c) => c.node)}
            <AgentLobby client={client} onApproved={() => void discovery.reload()} />
          </section>
          <section aria-label="Joined" className="dash-stack">
            <h3>Joined</h3>
            {joined.length === 0 && connection === 'live' && <p>No agent has joined yet.</p>}
            {joined.map(([machine, rows]) => <section key={machine} aria-label={`Machine ${machine}`} className="dash-stack">
              <h4>{machine}</h4>{rows.map((c) => c.node)}</section>)}
          </section></>; })()}
      </div>;
    }}</Load>
    <FoundOnMachines client={client} approvals={approvals.data ?? []} onFiled={() => void approvals.reload()} />
    {discovery.error && !discovery.data && <AgentLobby client={client} onApproved={() => void discovery.reload()} />}
    {scope && <ScopeReview agent={scope} client={client} onClose={() => { setScope(undefined); void approvals.reload(); }} />}
    {selectedRevoke && <Dialog open onClose={() => setSelectedRevoke(undefined)} role="alertdialog"
      title={`Revoke ${labelFor(selectedRevoke.id)}?`} description="The hub will remove the agent’s key and verify that the broker disconnected it."
      actions={<><Button variant="ghost" onClick={() => setSelectedRevoke(undefined)}>Keep access</Button>
        <Button variant="danger" disabled={busy} onClick={() => void revoke(selectedRevoke)}>Revoke access</Button></>} />}
  </Card>;
}

// MH-11: agent programs onemindd found installed on a machine (heartbeat agents_found, names only).
// Connect files an owner approval card (agent.connect); nothing is set up until the owner approves.
function FoundOnMachines({ client, approvals, onFiled }: { client: OneMind; approvals: Action[]; onFiled: () => void }) {
  const nodes = usePoll(() => viaSdk(() => client.nodes.list()));
  const run = useRun();
  const [busy, doBusy] = useBusy();
  const [filed, setFiled] = useState<Record<string, Action>>({});
  const waiting = (node: string, harness: string) => filed[node + '/' + harness] ?? approvals.find((a) => a.type === 'agent.connect'
    && a.state === 'awaiting_approval' && a.params.node_id === node && a.params.harness === harness);

  function connect(node: string, harness: string) {
    return doBusy(() => run(async () => {
      await viaSdk(() => client.instance.get());
      const body = { type: 'agent.connect', params: { node_id: node, harness }, idempotency_key: uuid4(), expires_at: new Date(client.hubNow() + 24 * 3600_000).toISOString() };
      const action = await viaSdk(() => client.call<Action>({ method: 'POST', path: '/v1/actions', body, retry: true }));
      setFiled((rows) => ({ ...rows, [node + '/' + harness]: action }));
      onFiled();
    }, 'Could not ask to connect ' + harness));
  }

  return <Card level={3} as="section" title="Found on machines">
    <Load res={nodes} what="Reading the machines">{(list) => {
      const rows = list.filter((n) => (n.agents_found ?? []).length > 0);
      return rows.length === 0 ? <p>No agent program was found on your machines.</p> : <div className="dash-stack">
        {rows.map((n) => <div key={n.node_id}>
          <p><strong>{n.hostname ?? n.node_id}</strong>{n.presence === 'online' ? '' : ' (offline)'}</p>
          {(n.agents_found ?? []).map((f) => {
            const pending = waiting(n.node_id, f.harness);
            return <div key={f.harness} className="om-row">
              <span>{f.harness}: found, not connected{f.via === 'login_shell' ? ' (on the login shell path)' : ''}</span>
              {pending ? <Link to={href.approval(pending.id)}>Review approval for {f.harness} on {n.hostname ?? n.node_id}</Link>
                : <Button size="sm" variant="secondary" disabled={busy || n.presence !== 'online'} onClick={() => void connect(n.node_id, f.harness)}>Connect {f.harness} on {n.hostname ?? n.node_id}</Button>}
            </div>;
          })}
        </div>)}
      </div>;
    }}</Load>
  </Card>;
}

// MH-6: unknown keys that signed in to the bus wait here with heartbeat-only rights until approved or expired.
function AgentLobby({ client, onApproved }: { client: OneMind; onApproved: () => void }) {
  const lobby = usePoll(() => viaSdk(() => client.call<Lobby>({ method: 'GET', path: '/v1/agents/lobby' })));
  const [picked, setPicked] = useState<Lobby['candidates'][number]>();
  return <div className="dash-stack">
    <Load res={lobby} what="Reading the agent lobby">{(view) => !view.enabled
      ? <p className="om-hint">Unknown agent keys are refused on this hub (the lobby needs the NATS auth callout).</p>
      : <div className="dash-stack">
        {!view.open && <p role="status">The lobby is closed while agents are stopped.</p>}
        {view.candidates.length === 0 && <p>No unknown agent is waiting.</p>}
        {view.candidates.map((c) => <div key={c.nkey} className="om-row">
          <span><TrustBadge trust="unknown" /> Code {c.pairing_code}, key {c.nkey.slice(0, 12)}…, {c.last_heartbeat ? 'heartbeat heard' : 'no heartbeat yet'}, waits until <time dateTime={c.expires_at}>{new Date(c.expires_at).toLocaleTimeString()}</time></span>
          <Button size="sm" variant="secondary" onClick={() => setPicked(c)}>Approve {c.pairing_code}</Button>
        </div>)}
      </div>}</Load>
    {picked && <LobbyApprove client={client} onClose={(done) => {
      setPicked(undefined);
      void lobby.reload();
      if (done) onApproved();
    }} />}
  </div>;
}

function LobbyApprove({ client, onClose }: { client: OneMind; onClose: (done: boolean) => void }) {
  const id = useId();
  const run = useRun();
  const [busy, doBusy] = useBusy();
  const [code, setCode] = useState('');
  const [name, setName] = useState('');
  const valid = /^[a-z0-9_-]{1,63}$/.test(name) && code.trim().length > 0;

  function submit(event: FormEvent) {
    event.preventDefault();
    if (busy || !valid) return;
    void doBusy(() => run(async () => {
      await viaSdk(() => client.call<Schemas['AgentNatsKey']>({ method: 'POST', path: '/v1/agents/lobby/approve', body: { pairing_code: code.trim(), name: `agent:${name}` } }));
      onClose(true);
    }, 'Could not approve this agent'));
  }

  return <Dialog open onClose={() => onClose(false)} title="Approve an unknown agent">
    <form className="dash-form" onSubmit={submit}>
      <p>Type the pairing code your agent shows. The hub registers its key under the name you choose; scopes still need an approval.</p>
      <TextField id={`${id}-code`} label="Pairing code from the agent" value={code} onChange={setCode} />
      <TextField id={`${id}-name`} label="Agent name (a-z, 0-9, _ and -)" value={name} onChange={setName} />
      <Button type="submit" disabled={busy || !valid}>Approve</Button>
    </form>
  </Dialog>;
}

function scopeText(ids: string[] | null | undefined) {
  return ids == null ? 'any' : ids.length ? ids.join(', ') : 'none';
}

function ScopeReview({ agent, client, onClose }: { agent: Agent; client: OneMind; onClose: () => void }) {
  const id = useId();
  const run = useRun();
  const [busy, doBusy] = useBusy();
  const [scopes, setScopes] = useState(['instance:read']);
  const [apps, setApps] = useState('');
  const [places, setPlaces] = useState('');
  const [anyApps, setAnyApps] = useState(false);
  const [anyPlaces, setAnyPlaces] = useState(false);
  const [filed, setFiled] = useState<Action>();
  const attempt = useRef<{ fingerprint: string; body: Schemas['FeatureActionRequest'] } | undefined>(undefined);
  const appIds = idList(apps);
  const placeIds = idList(places);
  const valid = (anyApps || validIds(appIds, /^[a-z0-9][a-z0-9-]{0,62}$/)) && (anyPlaces || validIds(placeIds, /^[a-z0-9][a-z0-9_-]{0,63}$/));

  function submit(event: FormEvent) {
    event.preventDefault();
    if (busy || !valid || scopes.length === 0) return;
    void doBusy(() => run(async () => {
      const params = { agent_id: agent.id, registration: agent.registration, scopes: [...scopes].sort(), apps: anyApps ? null : appIds, places: anyPlaces ? null : placeIds };
      const fingerprint = JSON.stringify(params);
      if (attempt.current?.fingerprint !== fingerprint) {
        await viaSdk(() => client.instance.get());
        attempt.current = { fingerprint, body: { type: 'agent.join', params, idempotency_key: uuid4(), expires_at: new Date(client.hubNow() + 24 * 3600_000).toISOString() } };
      }
      const body = attempt.current.body;
      setFiled(await viaSdk(() => client.call<Action>({ method: 'POST', path: '/v1/actions', body, retry: true })));
    }, 'Could not file agent access for approval'));
  }

  function choices(items: ReadonlyArray<readonly [string, string]>) {
    return items.map(([value, label]) => <label key={value}>
      <input type="checkbox" checked={scopes.includes(value)} onChange={(event) => setScopes((current) => event.target.checked ? [...current, value] : current.filter((item) => item !== value))} /> {label}
    </label>);
  }

  return <Dialog open onClose={onClose} title={`Access for ${labelFor(agent.id)}`}>
    {filed ? <p role="status">Request filed. <Link to={href.approval(filed.id)} onClick={onClose}>Review in Approvals</Link></p>
      : <form className="dash-form" onSubmit={submit}>
        {agent.binding && <p>{subjectText(agent.binding)}. This approval covers only this key on these subjects.</p>}
        <fieldset className="dash-form"><legend>Read</legend>{choices(READ_SCOPES)}</fieldset>
        <fieldset className="dash-form"><legend>Request changes</legend>{choices(WRITE_SCOPES)}</fieldset>
        <p className="om-hint">Blank lists grant access to no apps or places. Physical actions still require a person’s approval.</p>
        <label><input type="checkbox" checked={anyApps} onChange={(e) => setAnyApps(e.target.checked)} /> Any app</label>
        {!anyApps && <TextField id={`${id}-apps`} label="App IDs (comma separated)" value={apps} onChange={setApps} />}
        <label><input type="checkbox" checked={anyPlaces} onChange={(e) => setAnyPlaces(e.target.checked)} /> Any place</label>
        {!anyPlaces && <TextField id={`${id}-places`} label="Place IDs (comma separated)" value={places} onChange={setPlaces} />}
        {!valid && <p role="status">Use up to 64 valid IDs in each list.</p>}
        <Button type="submit" disabled={busy || !valid || scopes.length === 0}>Send to Approvals</Button>
      </form>}
  </Dialog>;
}

const idList = (value: string) => [...new Set(value.split(',').map((id) => id.trim()).filter(Boolean))].sort();
const validIds = (values: string[], pattern: RegExp) => values.length <= 64 && values.every((value) => pattern.test(value));
