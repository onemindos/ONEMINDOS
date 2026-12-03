// SPDX-License-Identifier: Apache-2.0
/** Unit tests for lib/expected.ts: a missing variable fails when the harness expects a hub (no hub, no browser). */
import { expect, test } from '@playwright/test';
import { expectedOutcome } from '../lib/expected';

test('nothing missing: run', () => {
  expect(expectedOutcome(false, {})).toBe('run');
  expect(expectedOutcome(false, { E2E_HUB_EXPECTED: '1' })).toBe('run');
});

test('missing without the flag: skip', () => {
  expect(expectedOutcome(true, {})).toBe('skip');
  expect(expectedOutcome(true, { E2E_HUB_EXPECTED: '0' })).toBe('skip');
});

test('missing with the flag: fail, not skip', () => {
  expect(expectedOutcome(true, { E2E_HUB_EXPECTED: '1' })).toBe('fail');
});
