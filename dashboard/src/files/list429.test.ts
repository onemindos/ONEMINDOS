// SPDX-License-Identifier: Apache-2.0
// Golden path 03a-files (run 47290194896): the Files window's first list read got 429 rate_limited on a
// busy desktop and the window stayed on the error, because FilesApi sent its reads through plain fetch
// instead of the shared transport that waits out a short pace limit. Its default transport is now the shared one.
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { FilesApi } from './api';
import { ApiError } from '../api/types';

const limited = () => new Response(JSON.stringify({ error: 'rate_limited', message: 'too many requests', reason: 'rate' }),
  { status: 429, headers: { 'Content-Type': 'application/json', 'Retry-After': '1' } });
const roots = () => new Response(JSON.stringify([{ root: 'home:owner', name: 'Home' }]),
  { status: 200, headers: { 'Content-Type': 'application/json' } });

beforeEach(() => vi.useFakeTimers());
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

it('a list read refused for pace waits for Retry-After, asks again and shows the list', async () => {
  const fetchMock = vi.fn().mockResolvedValueOnce(limited()).mockResolvedValueOnce(roots());
  vi.stubGlobal('fetch', fetchMock);
  const done = new FilesApi('test-only').roots();
  await vi.advanceTimersByTimeAsync(1000);
  await expect(done).resolves.toEqual([{ root: 'home:owner', name: 'Home' }]);
  expect(fetchMock).toHaveBeenCalledTimes(2);
  for (const [url, init] of fetchMock.mock.calls) {
    expect(String(url)).toContain('/v1/files/roots');
    expect((init?.method ?? 'GET').toUpperCase()).toBe('GET');
  }
});

it('a pace limit that persists still reaches the window as the hub error, after a bounded number of tries', async () => {
  const fetchMock = vi.fn(async () => limited());
  vi.stubGlobal('fetch', fetchMock);
  const done = new FilesApi('test-only').roots();
  const settled = expect(done).rejects.toSatisfy((e: unknown) => e instanceof ApiError && e.status === 429);
  await vi.advanceTimersByTimeAsync(5000);
  await settled;
  expect(fetchMock).toHaveBeenCalledTimes(3); // the first try and two waits (lib/rateLimit.ts MAX_RETRIES)
});

it('a change is never resent by the transport', async () => {
  const fetchMock = vi.fn(async () => limited());
  vi.stubGlobal('fetch', fetchMock);
  const done = new FilesApi('test-only').mkdir('home:owner', '/new');
  const settled = expect(done).rejects.toBeTruthy();
  await vi.advanceTimersByTimeAsync(5000);
  await settled;
  expect(fetchMock).toHaveBeenCalledTimes(1);
});
