// SPDX-License-Identifier: Apache-2.0
// Shared plumbing for Settings > Permissions (gateway permissions design §3.5 to §3.8, §3.12).
// Every call goes through @onemind/sdk with the signed-in person's token. The gateway decides who may
// change what; this file only carries the request.
//
// Step-up: anything that loosens permissions (a looser mode, removing a "never" rule, widening or
// confirming a rule, a forever rule) is a body-bound L2 step-up: the gateway answers 401 step_up_required
// and the shared gateway client (useGateway) confirms it in place with the owner's proven key and sends the
// change once more. A person without such a key gets the gateway's refusal in words; nothing is faked here.
import { OneMindError, type OneMind } from '@onemind/sdk';
import { ApiError } from '../api/types';
import { useGateway } from './gateway';
import { useSignedIn } from '../session';

export const MODES = ['locked', 'ask', 'remember', 'auto', 'headless'] as const;
export type Mode = (typeof MODES)[number];

/** Plain names and one line each, for a first-time owner (design §3.5). */
export const MODE_TEXT: Record<string, { label: string; help: string }> = {
  locked: { label: 'Locked', help: 'Every request is refused at once. Requests already waiting are cancelled.' },
  ask: { label: 'Always ask', help: 'Every request waits for you. Rules are ignored. This is where everyone starts.' },
  remember: { label: 'Ask once, then remember', help: 'Requests wait for you, and you can approve and remember similar ones.' },
  auto: { label: 'Auto within rules', help: 'Requests your rules cover go through. Everything else waits for you.' },
  headless: { label: 'Headless', help: 'Requests your rules cover go through. Everything else is refused, never queued.' },
  bypass: { label: 'Bypass in a sandbox', help: 'Not available yet.' },
};

export const modeLabel = (mode: string) => MODE_TEXT[mode]?.label ?? mode;

/** One OneMind client per token (the shared one: it confirms a step-up in place). */
export function usePermSdk(): OneMind {
  const { token } = useSignedIn();
  return useGateway(token);
}

/** The SDK's error as the dashboard's ApiError, so usePoll and the toasts read it. */
export function asApiError(e: unknown): ApiError {
  if (e instanceof ApiError) return e;
  if (e instanceof OneMindError) return new ApiError(e.status, e.code as ApiError['code'], e.message.replace(/^HTTP \d+ [a-z_]+: /, ''), e.reason, e.details);
  return new ApiError(0, 'unknown', e instanceof Error ? e.message : String(e));
}

export async function read<T>(job: Promise<T>): Promise<T> {
  try {
    return await job;
  } catch (e) {
    throw asApiError(e);
  }
}

/** What went wrong, in words a first-time owner can act on. */
export function explain(e: unknown): string {
  const err = asApiError(e);
  switch (err.reason) {
    case 'no_owner_passkey':
      return 'Add a passkey first (Settings, Account). Nothing can be loosened before the owner has one.';
    case 'owner_exempt':
      return 'The owner’s own requests run directly and have no mode.';
    case 'step_up_required':
      return 'This needs your proven key (L2), and it was not completed. Nothing was changed.';
    case 'needs_proven_key':
      return 'A forever rule needs your proven key (L2): a security key that proves its make and model. Add one under Settings, Security, Sign-in keys, or choose a rule that ends.';
    case 'verification_level_unmet':
    case 'level_unmet':
      return 'This needs your proven key (L2): a security key that proves its make and model. None of your sign-in keys is one yet. Add one under Settings, Security, Sign-in keys. Nothing was changed.';
    case 'rule_changed':
      return 'The rule changed after you were shown it, so nothing was saved. Show the rule again.';
    case 'remember_refused':
      return err.message;
    case 'mode_ignores_rules':
      return 'This requester is on Locked or Always ask, which ignore rules. Change its mode first.';
    case 'passkey_other_account':
      return err.message;
    case 'bypass_not_built':
      return 'Bypass in a sandbox is not available yet.';
  }
  if (err.code === 'permission_denied') return 'You are not allowed to change this. Ask the owner.';
  return err.message || 'Something went wrong.';
}

/** "agent:notes" for an agent id the agents list returns ("notes" or "agent:notes"). */
export const agentKey = (id: string) => (id.startsWith('agent:') ? id : `agent:${id}`);
