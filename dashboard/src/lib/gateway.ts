// SPDX-License-Identifier: Apache-2.0
// One @onemind/sdk client per signed-in token, and the SDK's errors turned into the dashboard's ApiError, so a
// screen that calls the gateway through the generated client reads failures the same way as the rest of the app.
import { useMemo } from 'react';
import { OneMind, OneMindError, type components } from '@onemind/sdk';
import { ApiError } from '../api/types';
import { getPasskey } from './webauthn';
import { askBoxCode } from './boxcode';
import { askVerification } from './verification';
import { withProtocol } from './protocol';
import { withRateLimitRetry } from './rateLimit';
import { withReadCoalescing } from './coalesce';

// One wrapped transport for every screen: it declares this build's protocol (so a 'protocol too old' answer reaches
// useUpdateNeeded) and resends a read refused only for pace. fetch is looked up per call so tests can replace it.
const transport = withProtocol(withReadCoalescing(withRateLimitRetry((input: string, init?: RequestInit) => fetch(input, init))));

/** The same shared transport for a client that also sends raw requests (files/api.ts: uploads, thumbnails,
 *  downloads), so its reads wait out a short 429 like every other screen's instead of showing the error at once. */
export const gatewayFetch: typeof fetch = (input, init) => transport(input instanceof Request ? input.url : String(input), init);

// Older hubs reused the host action's result as the explanation in the read-only control list.
const legacyControlReason = /onemind-host\.socket|\/run\/onemind\/host\.sock|action did not run|approval is recorded/i;
const controlUnavailable = 'This box cannot receive this request right now. Check the box in person or use its rescue console.';
type SystemControls = components['schemas']['SystemControls'];

class DashboardGateway extends OneMind {
  override async call<T>(request: Parameters<OneMind['call']>[0]): Promise<T> {
    const reply = await super.call<T>(request);
    if (request.method !== 'GET' || request.path !== '/v1/system/controls') return reply;
    const controls = (reply as Partial<SystemControls> | null)?.controls;
    if (!Array.isArray(controls)) return reply;
    return {
      ...reply,
      controls: controls.map(control =>
        control?.available === false && legacyControlReason.test(control.unavailable_reason ?? '')
          ? { ...control, unavailable_reason: controlUnavailable }
          : control),
    };
  }
}

/** Confirm a change in place with the proof required by the hub (D-034). */
export function useGateway(token: string): OneMind {
  return useMemo(() => new DashboardGateway({ baseUrl: window.location.origin, token, retries: 1, fetch: (input, init) => transport(String(input), init), stepUp: getPasskey, stepUpVerification: askVerification, boxCode: askBoxCode }), [token]);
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
  return (e instanceof OneMindError || e instanceof ApiError) && e.status === 401 && !e.reason;
}
