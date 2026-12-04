// SPDX-License-Identifier: Apache-2.0
// Golden path 03a-files: the upload create step got 429 "too many requests" on a busy desktop and the
// person's upload failed. The gateway refuses over-pace requests before doing any work, so it is asked again.
import { afterEach, expect, it, vi } from 'vitest';
import { FilesApi } from './api';

afterEach(() => vi.useRealTimers());

it('asks again when creating the upload is refused for pace, then uploads', async () => {
  vi.useFakeTimers();
  let creates = 0;
  const fetchFile = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
    if (init?.method === 'POST') {
      return ++creates === 1
        ? new Response('{}', { status: 429, headers: { 'Retry-After': '1' } })
        : new Response(null, { status: 201, headers: { Location: '/v1/files/uploads/upl_1', 'Upload-Offset': '0' } });
    }
    return new Response(null, { status: 204, headers: { 'Upload-Offset': '4' } });
  });
  const done = new FilesApi('test-only', fetchFile).upload(new File(['four'], 'a.txt'), 'home:test-owner', '/', () => {});
  await vi.advanceTimersByTimeAsync(1000);
  await expect(done).resolves.toBe('/v1/files/uploads/upl_1');
  expect(creates).toBe(2);
});

it('gives up with the hub error after three refusals', async () => {
  vi.useFakeTimers();
  const fetchFile = vi.fn(async () => new Response('{}', { status: 429, headers: { 'Retry-After': '1' } }));
  const done = new FilesApi('test-only', fetchFile).upload(new File(['four'], 'a.txt'), 'home:test-owner', '/', () => {});
  const settled = expect(done).rejects.toBeTruthy();
  await vi.advanceTimersByTimeAsync(3000);
  await settled;
  expect(fetchFile).toHaveBeenCalledTimes(4);
});
