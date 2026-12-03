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

test('expectedSkipReason: a listed skip has a reason, an unlisted one throws', async () => {
  const { expectedSkipReason } = await import('../lib/expected');
  expect(expectedSkipReason('03d-backup.spec.ts', 'owner approves a whole-box backup and the report references its Restic snapshot')).toMatch(/Restic destination/);
  expect(() => expectedSkipReason('nope.spec.ts', 'nothing')).toThrow(/not listed/);
});
