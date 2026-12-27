// SPDX-License-Identifier: Apache-2.0
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { steadyNow, wallTime } from './steadyClock';

beforeEach(() => void vi.useFakeTimers({ now: Date.parse('2026-12-25T12:00:00Z') }));
afterEach(() => void vi.useRealTimers());

it('runs on when the clock is set back, also when nobody looked in between', () => {
  const a = steadyNow();
  vi.advanceTimersByTime(60_000);
  vi.setSystemTime(Date.now() - 300_000);
  expect(steadyNow() - a).toBe(60_000);
  vi.advanceTimersByTime(2000);
  expect(steadyNow() - a).toBe(62_000);
});

it('gives back the time of an earlier moment on the clock as it is set now', () => {
  const a = steadyNow();
  expect(wallTime(a)).toBe(Date.now());
  vi.advanceTimersByTime(5000);
  vi.setSystemTime(Date.now() - 300_000);
  expect(Date.now() - wallTime(a)).toBe(5000);
});

it('follows the clock forward: time that passed in a sleep counts', () => {
  const a = steadyNow();
  vi.setSystemTime(Date.now() + 3600_000);
  expect(steadyNow() - a).toBe(3600_000);
});
