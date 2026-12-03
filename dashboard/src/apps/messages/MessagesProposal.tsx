// SPDX-License-Identifier: Apache-2.0
import type { operations } from '@onemind/sdk';
import { useBuiltinClient } from '../registry';
import { viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { Load } from '../../pages/parts';

type Proposal = operations['messages.chat.proposal']['responses'][200]['content']['application/json'];

export function MessagesProposal({ actionId }: { actionId: string }) {
  const client = useBuiltinClient();
  const data = usePoll(() => viaSdk(() => client.call<Proposal>({
    method: 'GET', path: `/v1/messages/chat/requests/${encodeURIComponent(actionId)}`,
  })), 0);
  return <Load res={data} what="Messages proposal">{(proposal) => {
    if (proposal.action === 'activate') return <p>Activate Messages for your account.</p>;
    if (proposal.action === 'join') return <p>Join this conversation: {proposal.room_id}</p>;
    if (proposal.action === 'create') return <p>Create {proposal.name} and invite {proposal.invite.join(', ')}.</p>;
    return <div>
      <p>Send this message to {proposal.room_id}</p>
      <p style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{proposal.text}</p>
    </div>;
  }}</Load>;
}
