// SPDX-License-Identifier: Apache-2.0
import type { OneMind, components } from '@onemind/sdk';
import { viaSdk } from '../lib/gateway';

type KillSwitch = components['schemas']['KillSwitch'];
type KillSwitchBody = components['schemas']['KillSwitchBody'];

export async function agentKillSwitch(sdk: OneMind, method: 'GET' | 'PUT', body?: KillSwitchBody): Promise<KillSwitch> {
  const state = await viaSdk(() => sdk.call<KillSwitch>({ method, path: '/v1/agents/kill-switch', body }));
  if (!state || typeof state.on !== 'boolean') throw new Error('The hub returned an invalid kill switch state.');
  return state;
}
