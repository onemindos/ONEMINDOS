// SPDX-License-Identifier: Apache-2.0
// One @onemind/sdk client per signed-in token, and the SDK's errors turned into the dashboard's ApiError, so a
// screen that calls the gateway through the generated client reads failures the same way as the rest of the app.
import { useMemo } from 'react';
import { OneMind, OneMindError } from '@onemind/sdk';
import { ApiError } from '../api/types';
import { getPasskey } from './webauthn';
import { askBoxCode } from './boxcode';
import { askVerification } from './verification';
import { withProtocol } from './protocol';
import { withRateLimitRetry } from './rateLimit';
import { withReadCoalescing } from './coalesce';
import { csrfToken, isLocked, withBrowserSession } from './browserSession';

// One wrapped transport for every screen: it declares this build's protocol (so a 'protocol too old' answer reaches
// useUpdateNeeded) and resends a read refused only for pace. fetch is looked up per call so tests can replace it.
function makeTransport(checkResponse?: (signal: RequestInit['signal']) => void) {
  const browserFetch = withBrowserSession((input: string, init?: RequestInit) => fetch(input, init), checkResponse);
  return withProtocol(withReadCoalescing(withRateLimitRetry(browserFetch)), undefined, checkResponse);
}
const transport = makeTransport();
const optionalStatusTransport = makeTransport(signal => signal?.throwIfAborted());

/** The same shared transport for a client that also sends raw requests (files/api.ts: uploads, thumbnails,
 *  downloads), so its reads wait out a short 429 like every other screen's instead of showing the error at once. */
export const gatewayFetch: typeof fetch = (input, init) => transport(input instanceof Request ? input.url : String(input), init);

/** Optional Features owns this signal across headers and body. Only live checks may affect the session or protocol UI. */
export const optionalStatusFetch: typeof fetch = (input, init) =>
  optionalStatusTransport(input instanceof Request ? input.url : String(input), init);

/** Confirm a change in place with the proof required by the hub (D-034). '' is a browser sign-in: the cookie goes along
 *  by itself, and the tabs of one sign-in share one live feed, named by its CSRF value (never sent or shown). */
export function useGateway(token: string): OneMind {
  return useMemo(() => new OneMind({ baseUrl: window.location.origin, token, feedKey: token ? undefined : csrfToken(), retries: 1, fetch: (input, init) => transport(String(input), init), stepUp: getPasskey, stepUpVerification: askVerification, boxCode: askBoxCode }), [token]);
}

/** The dashboard code for an SDK error: no answer at all (status 0) is 'network', as api/client.ts says it. */
function codeOf(e: OneMindError): ApiError['code'] {
  if (e.status === 0) return 'network';
  if (e.status === 401) return 'unauthenticated';
  if (e.status === 403) return 'permission_denied';
  return 'unknown';
}

/** Run an SDK call; a OneMindError becomes an ApiError (no answer, 401, 403 and the gateway's reason are kept). */
export async function viaSdk<T>(call: () => Promise<T>): Promise<T> {
  try {
    return await call();
  } catch (e) {
    if (e instanceof OneMindError) throw new ApiError(e.status, codeOf(e), e.message, e.reason);
    throw e;
  }
}

/** True when the hub refused because the sign-in itself is gone (401 with no reason: an unknown or expired
 *  token), so a write signs out like every read does (usePoll). A 401 that names a reason (step_up_required,
 *  box_code_required, ...) is a check the screen explains instead. */
export function sessionLapsed(e: unknown): boolean {
  return (e instanceof OneMindError || e instanceof ApiError) && e.status === 401 && !e.reason && !isLocked(e);
}
