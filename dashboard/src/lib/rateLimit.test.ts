// SPDX-License-Identifier: Apache-2.0
// Golden path run 46860954026: the owner's second page load (sign in, then /market/ntfy) went past the
// gateway's per-person read budget, GET /v1/apps answered 429 rate_limited (Retry-After: 1) and the
// Market showed "Could not load app" instead of the Install button. Reads refused for pace wait and go again.
import { afterEach, describe, expect, it, vi } from 'vitest';
import { HttpApi } from '../api/client';
import { MAX_RETRIES, MAX_RETRY_AFTER_S, retryAfterSeconds, withRateLimitRetry } from './rateLimit';

const limited = (retryAfter?: string) => Response.json(
  { error: 'rate_limited', message: 'too many requests', reason: 'rate' },
  { status: 429, headers: retryAfter === undefined ? {} : { 'Retry-After': retryAfter } },
);
const ok = (body: unknown = { ok: true }) => Response.json(body);

type Fetch = (input: string, init?: RequestInit) => Promise<Response>;

function scripted(...answers: (() => Response)[]) {
  return vi.fn<Fetch>(async () => (answers.shift() ?? (() => ok()))());
}

afterEach(() => vi.useRealTimers());

describe('withRateLimitRetry (H-18 read budget, Retry-After)', () => {
  it('waits Retry-After and asks again when a GET is refused for pace', async () => {
    const f = scripted(() => limited('1'), () => ok({ apps: 1 }));
    const sleep = vi.fn(async () => undefined);
    const res = await withRateLimitRetry(f, sleep)('/v1/apps', { method: 'GET' });
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ apps: 1 });
    expect(f).toHaveBeenCalledTimes(2);
    expect(sleep).toHaveBeenCalledWith(1000);
  });

  it('treats a request without a method as a GET, and HEAD as a read', async () => {
    const f = scripted(() => limited('1'), () => ok(), () => limited('2'), () => ok());
    const sleep = vi.fn(async () => undefined);
    expect((await withRateLimitRetry(f, sleep)('/v1/me')).status).toBe(200);
    expect((await withRateLimitRetry(f, sleep)('/v1/me', { method: 'head' })).status).toBe(200);
    expect(sleep.mock.calls).toEqual([[1000], [2000]]);
  });

  it('gives up after two more tries and hands the last 429 to the screen', async () => {
    const f = scripted(() => limited('1'), () => limited('1'), () => limited('1'), () => ok());
    const sleep = vi.fn(async () => undefined);
    const res = await withRateLimitRetry(f, sleep)('/v1/apps');
    expect(res.status).toBe(429);
    expect(f).toHaveBeenCalledTimes(1 + MAX_RETRIES);
  });

  it('never sends a change twice: POST, PUT, PATCH and DELETE are returned as refused', async () => {
    for (const method of ['POST', 'PUT', 'PATCH', 'DELETE']) {
      const f = scripted(() => limited('1'), () => ok());
      const sleep = vi.fn(async () => undefined);
      const res = await withRateLimitRetry(f, sleep)('/v1/actions', { method, body: '{}' });
      expect(res.status).toBe(429);
      expect(f).toHaveBeenCalledTimes(1);
      expect(sleep).not.toHaveBeenCalled();
    }
  });

  it('does not wait out a long back-off, a 429 without Retry-After, or an HTTP-date', async () => {
    for (const header of [String(MAX_RETRY_AFTER_S + 1), '900', undefined, 'Wed, 02 Dec 2026 10:31:00 GMT', '-1', '1.5']) {
      const f = scripted(() => limited(header), () => ok());
      const sleep = vi.fn(async () => undefined);
      expect((await withRateLimitRetry(f, sleep)('/v1/me')).status).toBe(429);
      expect(f).toHaveBeenCalledTimes(1);
      expect(sleep).not.toHaveBeenCalled();
    }
  });

  it('does not retry an aborted read, nor touch answers that are not 429', async () => {
    const ctrl = new AbortController();
    ctrl.abort();
    const f = scripted(() => limited('1'), () => ok());
    expect((await withRateLimitRetry(f, vi.fn(async () => undefined))('/v1/me', { signal: ctrl.signal })).status).toBe(429);
    expect(f).toHaveBeenCalledTimes(1);
    for (const status of [401, 403, 404, 500, 503]) {
      const g = vi.fn<Fetch>(async () => new Response(null, { status, headers: { 'Retry-After': '1' } }));
      expect((await withRateLimitRetry(g, vi.fn(async () => undefined))('/v1/me')).status).toBe(status);
      expect(g).toHaveBeenCalledTimes(1);
    }
  });

  it('reads only delta-seconds from Retry-After', () => {
    expect(retryAfterSeconds(limited('3'))).toBe(3);
    expect(retryAfterSeconds(limited(' 2 '))).toBe(2);
    expect(retryAfterSeconds(limited())).toBeNull();
    expect(retryAfterSeconds(limited('soon'))).toBeNull();
  });
});

describe('HttpApi reads ride out a pace refusal', () => {
  it('debounces Market catalogue and source reads and fetches fresh data after a write or expiry', async () => {
    vi.useFakeTimers();
    const fetchFn = vi.fn(async (_input: string, init?: RequestInit) => ok(init?.method === 'PUT' ? {} : []));
    const api = new HttpApi({ token: 'owner', fetchFn });
    await Promise.all([api.apps(), api.sources()]);
    await Promise.all([api.apps(), api.sources()]);
    expect(fetchFn).toHaveBeenCalledTimes(2);

    await api.renameInstance('box');
    await Promise.all([api.apps(), api.sources()]);
    expect(fetchFn).toHaveBeenCalledTimes(5);

    await vi.advanceTimersByTimeAsync(1000);
    await Promise.all([api.apps(), api.sources()]);
    expect(fetchFn).toHaveBeenCalledTimes(7);
  });

  it('apps() (the Market app page) succeeds after one 429 with Retry-After: 1', async () => {
    vi.useFakeTimers();
    const f = scripted(() => limited('1'), () => ok([]));
    const api = new HttpApi({ token: 'owner', fetchFn: f });
    const apps = api.apps();
    await vi.advanceTimersByTimeAsync(1000);
    await expect(apps).resolves.toEqual([]);
    expect(f).toHaveBeenCalledTimes(2);
  });

  it('an SDK-routed GET retries the same way, and a refused change is not resent', async () => {
    vi.useFakeTimers();
    const f = scripted(() => limited('1'), () => ok({ mesh: true }));
    const api = new HttpApi({ token: 'owner', fetchFn: f });
    const mesh = api.meshView();
    await vi.advanceTimersByTimeAsync(1000);
    await expect(mesh).resolves.toEqual({ mesh: true });
    expect(f).toHaveBeenCalledTimes(2);

    const g = scripted(() => limited('1'), () => ok());
    const renamed = new HttpApi({ token: 'owner', fetchFn: g }).renameInstance('box').catch((e: unknown) => e);
    await vi.advanceTimersByTimeAsync(1000);
    expect(await renamed).toMatchObject({ status: 429 });
    expect(g).toHaveBeenCalledTimes(1);
  });
});
