// SPDX-License-Identifier: Apache-2.0
import { ApiError } from './types';

export function networkError(cause: unknown, timeoutMs?: number): ApiError {
  const error = new ApiError(
    0,
    'network',
    timeoutMs === undefined
      ? "Can't reach your box right now. Check your connection."
      : "Your box did not answer in time. Check your connection.",
  );
  error.cause = timeoutMs === undefined ? cause : new Error(`The request timed out after ${timeoutMs} ms.`, { cause });
  return error;
}

export function refreshMessage(error: ApiError, age?: string): string {
  const saved = age ? ` Showing what was saved, last updated ${age}.` : '';
  if (error.code === 'network') return `Can't reach your box right now.${saved} Check your connection and try again.`;
  if (error.code === 'permission_denied') return `Your sign-in can't refresh this information.${saved} Ask the box owner to check your access.`;
  return `Couldn't refresh from your box.${saved} Try again in a moment.`;
}

export function errorDetail(error: ApiError): string {
  const cause = error.cause;
  if (cause instanceof Error) return cause.message;
  if (typeof cause === 'string') return cause;
  return error.message;
}
