// SPDX-License-Identifier: Apache-2.0
// A read the hub refused only for pace is asked again once the hub says it may be (H-18, contract §12.1).
//
// The gateway gives each signed-in person a read budget (20 a second, burst 180, core guard.py) and
// answers past it with 429 rate_limited and Retry-After. A cold load of the desktop plus a deep link
// seconds later (sign in, then open /market/<app>) asks for more than that, and the screen that lost
// the race showed "Could not load app: rate_limited" until the person pressed Try again. Here a GET
// or HEAD answered 429 with a short Retry-After waits that long and is sent again, at most twice; the
// hub's limits stay exactly as they are. Never a change (POST, PUT, PATCH, DELETE): those carry
// their own idempotency keys and step-up rules. Never a long wait either: a 15-minute sign-in
// back-off, or a 429 without Retry-After (a box-code lock, a quota), goes straight to the screen.

type FetchFn = (input: string, init?: RequestInit) => Promise<Response>;

const READ_METHODS = new Set(['GET', 'HEAD']);
export const MAX_RETRY_AFTER_S = 3; // two waits stay under the SDK's 10 s per-call timeout
export const MAX_RETRIES = 2;

const pause = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

/** Seconds from a Retry-After header in delta-seconds form; null when absent, a date, or not a number. */
export function retryAfterSeconds(res: Response): number | null {
  const raw = res.headers?.get?.('Retry-After')?.trim();
  if (!raw || !/^\d+$/.test(raw)) return null;
  return Number(raw);
}

export function withRateLimitRetry<F extends FetchFn>(fetchFn: F, sleep: (ms: number) => Promise<void> = pause): F {
  return (async (input: string, init?: RequestInit) => {
    const method = (init?.method ?? 'GET').toUpperCase();
    let res = await fetchFn(input, init);
    if (!READ_METHODS.has(method)) return res;
    for (let attempt = 0; attempt < MAX_RETRIES && res.status === 429; attempt++) {
      const seconds = retryAfterSeconds(res);
      if (seconds === null || seconds > MAX_RETRY_AFTER_S || init?.signal?.aborted) return res;
      void res.body?.cancel().catch(() => undefined);
      await sleep(Math.max(1, seconds) * 1000);
      res = await fetchFn(input, init);
    }
    return res;
  }) as F;
}
