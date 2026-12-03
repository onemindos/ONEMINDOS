// SPDX-License-Identifier: Apache-2.0
// MH-13: run history per agent, read from the hub's AGENT_RUNS ledger. Read only: nothing here sends or stops a run.
import { useState } from 'react';
import type { components } from '@onemind/sdk';
import { Button, Card, StatusPill } from '@onemind/ui';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { formatDate } from '../../i18n';
import { useSignedIn } from '../../session';
import { useShell } from '../../shell/Shell';
import { Load } from '../parts';

type Schemas = components['schemas'];
type Run = Schemas['AgentRun'];

const STATE = { running: ['warn', 'Running'], completed: ['ok', 'Completed'], failed: ['bad', 'Failed'] } as const;
const REASON: Record<string, string> = { gateway_restarted: 'The hub restarted while it ran. It was not retried.' };
const SIGNATURE = { verified: 'Signed by the hub', invalid: 'Signature does not match', unsigned: 'Not signed' } as const;

export function LegacyRuns() {
  const { role } = useShell();
  const { token, mock } = useSignedIn();
  if (role !== 'owner' || mock) return <p className="om-hint">The hub owner reads agent runs on a connected hub.</p>;
  return <OwnerRuns token={token} />;
}

function OwnerRuns({ token }: { token: string }) {
  const client = useGateway(token);
  const [agent, setAgent] = useState('legacy');
  const discovery = usePoll(() => viaSdk(() => client.call<Schemas['AgentDiscoveryView']>({ method: 'GET', path: '/v1/agents/discovered' })));
  const names = [...new Set(['legacy', ...(discovery.data?.agents ?? []).map(({ id }) => id.replace(/^agent:/, ''))])];

  return <div className="dash-stack">
    <label>Agent{' '}
      <select value={agent} onChange={(event) => setAgent(event.target.value)}>
        {names.map((name) => <option key={name} value={name}>{name}</option>)}
      </select>
    </label>
    <AgentHistory key={agent} agent={agent} token={token} />
  </div>;
}

function AgentHistory({ agent, token }: { agent: string; token: string }) {
  const client = useGateway(token);
  const history = usePoll(() => viaSdk(() => client.call<Schemas['AgentRunHistory']>({
    method: 'GET', path: `/v1/agents/${encodeURIComponent(agent)}/runs` })), 15_000);
  return <Card title={`Runs of ${agent}`} aside={<Button size="sm" variant="secondary" onClick={() => void history.reload()}>Refresh</Button>}>
    <Load res={history} what="Reading run history">{({ state, runs }) => <div className="dash-stack">
      {state === 'off' && <p role="status">The hub has no message bus, so there is no run history.</p>}
      {state === 'unavailable' && <p role="status">The run ledger cannot be read right now.</p>}
      {state === 'ready' && runs.length === 0 && <p>No runs recorded for {agent} yet.</p>}
      {runs.map((run) => <RunCard key={run.run_id} run={run} />)}
    </div>}</Load>
  </Card>;
}

function RunCard({ run }: { run: Run }) {
  const [tone, label] = STATE[run.state];
  const prompt = run.records.find((record) => record.kind === 'prompt');
  const chunks = run.records.find((record) => record.kind === 'chunk')?.detail as { chunks?: number } | undefined;
  const signatures = new Set(run.records.map((record) => record.signature));
  return <Card level={3} as="article" title={run.started_at ? formatDate(run.started_at, { dateStyle: 'medium', timeStyle: 'short' }) : 'Unknown start'}
    aside={<StatusPill tone={tone} label={label} />}>
    {run.reason && <p role="status">{REASON[run.reason] ?? run.reason}</p>}
    <p className="om-hint">
      {run.records.length} {run.records.length === 1 ? 'step' : 'steps'}
      {typeof chunks?.chunks === 'number' && `, ${chunks.chunks} reply ${chunks.chunks === 1 ? 'chunk' : 'chunks'}`}
      {prompt ? '' : ', prompt not in the ledger'}.{' '}
      {[...signatures].map((s) => SIGNATURE[s]).join(', ')}.
    </p>
  </Card>;
}
