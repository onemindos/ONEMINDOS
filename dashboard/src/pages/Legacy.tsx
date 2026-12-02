// SPDX-License-Identifier: Apache-2.0
import { useState } from 'react';
import { useLocation } from 'react-router';
import type { components } from '@onemind/sdk';
import { Button, Card, Dialog, LegacyMark, PageHeader } from '@onemind/ui';
import { useGateway, viaSdk } from '../lib/gateway';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';
import { useShell } from '../shell/Shell';

type Agent = components['schemas']['AgentView'];

function RegisteredAgents() {
  const { token } = useSignedIn();
  const gateway = useGateway(token);
  const agents = usePoll(() => viaSdk(() => gateway.call<Agent[]>({ method: 'GET', path: '/v1/agents' })));
  if (agents.error) return <p role="status">Could not load the hub’s agents. <Button onClick={() => void agents.reload()}>Retry</Button></p>;
  if (!agents.data) return <p role="status">Loading the hub’s agents…</p>;
  if (agents.data.length === 0) return <p>No agents are registered on this hub.</p>;
  return <>
    <p className="om-hint">Registered on this hub. Connection to Legacy is not available yet.</p>
    <ul>{agents.data.map(agent => <li key={agent.id}><strong>{agent.id}</strong> · {agent.cancelled ? 'Cancelled' : 'Registered'}</li>)}</ul>
  </>;
}

export function Legacy() {
  const { mock } = useSignedIn();
  const { role } = useShell();
  const [discover, setDiscover] = useState(false);
  const { state } = useLocation();
  const draft = typeof state?.askDraft === 'string' ? state.askDraft : '';
  return <div className="dash-stack">
    <LegacyMark size={40} />
    <PageHeader title="Legacy" />
    <Card title="Chat">
      {/* TODO(spaces): Connect this chat when the gateway exposes Legacy's request and reply API. */}
      <p role="status">Legacy is not connected yet.</p>
      {draft && <div><h3>Draft from Ask</h3><p>{draft}</p></div>}
    </Card>
    <Card title="Agents plugged into Legacy">
      {mock ? <p>Hub agent discovery is not connected yet.</p>
        : role === 'owner' ? <RegisteredAgents /> : <p>The hub owner can view registered agents.</p>}
      <Button variant="secondary" onClick={() => setDiscover(true)}>Discover agents</Button>
    </Card>
    <Dialog open={discover} onClose={() => setDiscover(false)} title="Discover agents">
      <p>The hub owner reviews each agent before it is allowed to connect. Agents can request actions, and physical actions always need a person’s approval.</p>
      {role === 'owner' && <a href="/settings/agents" onClick={() => setDiscover(false)}>Open agent settings</a>}
    </Dialog>
  </div>;
}
