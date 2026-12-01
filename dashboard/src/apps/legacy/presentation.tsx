// SPDX-License-Identifier: Apache-2.0
import type { components } from '@onemind/sdk';
import { Card } from '@onemind/ui';
import { Link } from 'react-router';
import { viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { Load } from '../../pages/parts';
import { useSignedIn } from '../../session';
import { BuiltinRecordList, type BuiltinRecordPresentation } from '../BuiltinAppScreen';
import { useBuiltinClient, type BuiltinApp } from '../registry';

type Agent = components['schemas']['AgentView'];

function RegisteredAgents() {
  const client = useBuiltinClient();
  const agents = usePoll(() => viaSdk(() => client.call<Agent[]>({ method: 'GET', path: '/v1/agents' })), 30_000);
  return <Card title="Registered agents">
    <Load res={agents} what="Agents">{(rows) => rows.length ? <ul>
      {rows.map((agent) => <li key={agent.id}>{agent.id} · {agent.cancelled ? 'Revoked' : 'Registered'}</li>)}
    </ul> : <p role="status">No agents are registered on this box.</p>}</Load>
    <Link to="/agents">Open agent settings</Link>
  </Card>;
}

function LegacyConversations({ app }: { app: BuiltinApp }) {
  const { canDecide } = useSignedIn();
  return <>
    <p>Save conversations here. Model chat is unavailable from this screen.</p>
    {canDecide === 'yes' && <RegisteredAgents />}
    <BuiltinRecordList app={app} label="conversation" />
  </>;
}

const presentation: BuiltinRecordPresentation = { label: 'conversation', List: LegacyConversations };
export default presentation;
