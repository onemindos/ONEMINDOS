// SPDX-License-Identifier: Apache-2.0
/** Unit tests for lib/hub.ts paced(): only a pace 429 with a short Retry-After is sent again (no hub, no browser). */
import { expect, test } from '@playwright/test';
import { paced } from '../lib/hub';

const answer = (status: number, retryAfter?: string) =>
  new Response(null, { status, headers: retryAfter === undefined ? {} : { 'Retry-After': retryAfter } });

function sender(...answers: Response[]) {
  let calls = 0;
  return { send: async () => answers[Math.min(calls++, answers.length - 1)], calls: () => calls };
}

test('a 429 with a short Retry-After is sent again once the wait is over', async () => {
  const s = sender(answer(429, '1'), answer(204));
  expect((await paced(s.send)).status).toBe(204);
  expect(s.calls()).toBe(2);
});

test('a long wait (the wrong-token back-off) or a 429 without Retry-After is returned as is', async () => {
  for (const first of [answer(429, '900'), answer(429)]) {
    const s = sender(first, answer(200));
    expect((await paced(s.send)).status).toBe(429);
    expect(s.calls()).toBe(1);
  }
});

test('any other answer, refusals included, is never sent again', async () => {
  for (const status of [200, 401, 403, 409]) {
    const s = sender(answer(status, '1'), answer(200));
    expect((await paced(s.send)).status).toBe(status);
    expect(s.calls()).toBe(1);
  }
});
