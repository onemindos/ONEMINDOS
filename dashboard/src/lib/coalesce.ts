// SPDX-License-Identifier: Apache-2.0
// One request for the same read asked for at the same moment (H-18, contract §12.1).
//
// A cold load of the desktop mounts the shell, the Spaces windows and their screens together, and each
// asks the hub for the same list (golden-path run 47028183001: GET /v1/instance twice, /v1/notifications/summary
// three times, /v1/alerts?state=open three times, /v1/apps/<id>/placement once per restored window, about 70
// reads per page load against a budget of 60 a second per person). Here a GET or HEAD that is already on
// its way is shared: every asker gets its own copy of the one answer. Only requests in flight are shared,
// never an answer after it arrived, so nothing is ever stale; a different address, token or header set is a
// different request; a request that carries an abort signal is left alone (one asker's cancel must not cancel
// another's read); a change (POST, PUT, PATCH, DELETE) is never shared, and it ends the sharing of the reads
// already on their way, when it is sent and again when it settles: a read asked for after a change is a new
// request, never the answer to one that left before the change (the same rule as the client's shared reads, #1500).

import { csrfToken } from './browserSession';

type FetchFn = (input: string, init?: RequestInit) => Promise<Response>;

const READ_METHODS = new Set(['GET', 'HEAD']);

function keyOf(input: string, init: RequestInit | undefined, method: string): string {
  const headers = [...new Headers(init?.headers).entries()].sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));
  // A browser sign-in is a cookie, not a header: its readable half keeps two people's reads apart.
  return JSON.stringify([method, input, headers, csrfToken(), init?.credentials ?? '', init?.cache ?? '']);
}

export function withReadCoalescing<F extends FetchFn>(fetchFn: F): F {
  const inflight = new Map<string, Promise<Response>>();
  return (async (input: string, init?: RequestInit) => {
    const method = (init?.method ?? 'GET').toUpperCase();
    if (!READ_METHODS.has(method)) {
      inflight.clear();
      return fetchFn(input, init).finally(() => inflight.clear());
    }
    if (init?.signal || init?.body != null) return fetchFn(input, init);
    const key = keyOf(input, init, method);
    let pending = inflight.get(key);
    if (!pending) {
      const mine: Promise<Response> = fetchFn(input, init).finally(() => {
        if (inflight.get(key) === mine) inflight.delete(key);
      });
      pending = mine;
      inflight.set(key, mine);
    }
    // Nobody is handed the original: each asker reads its own clone, so one reading the body never
    // starves another.
    const res = await pending;
    return typeof res.clone === 'function' ? res.clone() : res;
  }) as F;
}
