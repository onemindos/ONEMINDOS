// SPDX-License-Identifier: Apache-2.0
import { Link } from 'react-router';
import { usePoll } from '../lib/hooks';
import { Load } from '../pages/parts';
import { getRecordRequest, useBuiltinClient } from './registry';

export function BuiltinRecordProposal({ app, actionId }: { app: string; actionId: string }) {
  const client = useBuiltinClient();
  const res = usePoll(() => getRecordRequest(client, app, actionId), 0);
  return <Load res={res} what="Record proposal">{(proposal) => {
    const current = proposal.change === 'create' ? undefined : (
      <Link to={`/apps/${encodeURIComponent(app)}/records/${encodeURIComponent(proposal.record_id)}`}>Open current record</Link>
    );
    if (proposal.change === 'delete') return <p>Delete version {proposal.version}. {current}</p>;
    if (proposal.change === 'restore') return proposal.from_version
      ? <p>Make version {proposal.from_version} the newest version. {current}</p>
      : <p>Bring this deleted item back as it was.</p>;
    const record = proposal.record;
    return <>
      <p>{proposal.change === 'create' ? 'Create a record.' : `Update version ${proposal.record.version}.`} {current}</p>
      <dl className="om-facts">
        <div><dt>Kind</dt><dd>{record.kind}</dd></div>
        <div><dt>Title</dt><dd>{record.title}</dd></div>
        {record.body && <div><dt>Body</dt><dd style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{record.body}</dd></div>}
        {!!record.tags?.length && <div><dt>Tags</dt><dd>{record.tags.join(', ')}</dd></div>}
        {record.place_id && <div><dt>Place</dt><dd>{record.place_id}</dd></div>}
        {record.node_id && <div><dt>Node</dt><dd>{record.node_id}</dd></div>}
        <div><dt>Shared roles</dt><dd>{record.shared_roles?.join(', ') || 'None'}</dd></div>
        <div><dt>Shared agents</dt><dd>{record.shared_agents?.join(', ') || 'None'}</dd></div>
      </dl>
    </>;
  }}</Load>;
}
