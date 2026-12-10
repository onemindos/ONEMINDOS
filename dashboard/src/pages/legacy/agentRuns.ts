// SPDX-License-Identifier: Apache-2.0
import type { components, OneMind } from '@onemind/sdk';
import { viaSdk } from '../../lib/gateway';

export function readAgentRuns(client: OneMind, agent: string) {
  return viaSdk(() => client.call<components['schemas']['AgentRunHistory']>({
    method: 'GET', path: `/v1/agents/${encodeURIComponent(agent)}/runs`,
  }));
}
