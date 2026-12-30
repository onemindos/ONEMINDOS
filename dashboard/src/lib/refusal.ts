// SPDX-License-Identifier: Apache-2.0
// What a refusal means for somebody at the sign-in page: the hub did not answer at all, it wants the person to wait, or
// it looked and said no. Only the last one is about what was typed.
import { ApiError } from '../api/types';

/** No answer from the hub itself: no connection, or something in front of it that says 502 or 504. */
export function unanswered(e: unknown): boolean {
  return e instanceof ApiError && (e.code === 'network' || e.status === 0 || (e.status >= 500 && e.code === 'unknown'));
}

/** A 429, in which nothing typed was checked: seconds to wait after too many wrong tries (here, or from this address:
 *  auth_backoff), or 'busy' for too many requests at once, which is nobody's mistake. A 429 with another reason has its
 *  own words from the hub. */
export function toWait(e: ApiError): number | 'busy' | undefined {
  if (e.reason === 'rate' || e.reason === 'too_many_pending') return 'busy';
  if (e.reason === 'too_many_failures' || e.reason === 'auth_backoff' || (e.status === 429 && !e.reason)) return e.retryAfterS || 60;
  return undefined;
}

/** The hub's own sentence, without the status and code the SDK puts in front of it (sdk/ts errors.ts) for a log. */
export function hubWords(e: ApiError): string {
  return e.message.replace(/^HTTP \d{3} \w+: /, '');
}
