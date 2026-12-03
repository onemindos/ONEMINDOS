// SPDX-License-Identifier: Apache-2.0
import type { operations } from '@onemind/sdk';
import { useBuiltinClient } from '../registry';
import { viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { Load } from '../../pages/parts';

type Proposal = operations['recorder.proposal']['responses'][200]['content']['application/json'];

export function RecorderProposal({ actionId }: { actionId: string }) {
  const client = useBuiltinClient();
  const data = usePoll(() => viaSdk(() => client.call<Proposal>({
    method: 'GET', path: `/v1/recorder/requests/${encodeURIComponent(actionId)}`,
  })), 0);
  return <Load res={data} what="Recorder proposal">{(proposal) =>
    <p>{proposal.transcribe ? 'Transcribe locally and attach' : 'Attach'} {proposal.filename} from your Files to the new note “{proposal.title}”.</p>
  }</Load>;
}
