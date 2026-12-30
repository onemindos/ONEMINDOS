// SPDX-License-Identifier: Apache-2.0
import type { OneMind, components } from '@onemind/sdk';
import { ApiError } from '../api/types';
import { viaSdk } from '../lib/gateway';

type KillSwitch = components['schemas']['KillSwitch'];
type KillSwitchBody = components['schemas']['KillSwitchBody'];

export async function agentKillSwitch(sdk: OneMind, method: 'GET' | 'PUT', body?: KillSwitchBody): Promise<KillSwitch> {
  const state = await viaSdk(() => sdk.call<KillSwitch>({ method, path: '/v1/agents/kill-switch', body }));
  if (!state || typeof state.on !== 'boolean') throw new Error('The hub returned an invalid kill switch state.');
  return state;
}

/** Said wherever a person stops every agent and the box did not confirm it. For a stop only, never for a resume. */
export const STOP_NOT_TAKEN = 'The agents are still running. The box did not take the stop. Try again.';

export function isResumeVerificationCancelled(error: unknown): boolean {
  return (error instanceof ApiError && error.reason === 'cancelled')
    || (error instanceof Error && error.name === 'NotAllowedError');
}

export function resumeCancelledMessage(stopped: boolean | undefined): string {
  if (stopped === true) return 'Resume cancelled. AI agents are still stopped.';
  if (stopped === false) return 'Resume cancelled. The hub reports that AI agents may work now.';
  return 'Resume cancelled. The hub has not confirmed the current AI stop state.';
}

/** Stop every agent, once: resolves only when the box answers that they are stopped. Never sent again by itself. */
export async function stopAllAgents(sdk: OneMind, reason?: string): Promise<void> {
  const body: KillSwitchBody = { on: true, ...(reason ? { reason } : {}) };
  const state = await viaSdk(() => sdk.call<KillSwitch>({ method: 'PUT', path: '/v1/agents/kill-switch', body }));
  if (state?.on !== true) throw new Error('The hub did not confirm the stop.');
}
