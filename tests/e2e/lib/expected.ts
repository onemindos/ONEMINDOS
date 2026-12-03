// SPDX-License-Identifier: Apache-2.0
/**
 * Skip or fail when the harness did not hand the specs what they need.
 *
 * A bare `test.skip` on a missing variable reports green with nothing run. The harness that brings up
 * a real hub (harness/run.sh) sets E2E_HUB_EXPECTED=1: there a missing variable means the harness is
 * broken, so the spec fails. Without the flag (a developer running one spec by hand) it still skips.
 */
import { test } from '@playwright/test';

/** What to do when `missing` is true: run on, skip with the reason, or fail with it. */
export function expectedOutcome(missing: boolean, env: NodeJS.ProcessEnv = process.env): 'run' | 'skip' | 'fail' {
  if (!missing) return 'run';
  return env.E2E_HUB_EXPECTED === '1' ? 'fail' : 'skip';
}

/** Call at file level or inside a test. Skips, or throws when the hub is expected. */
export function skipUnlessExpected(missing: boolean, reason: string): void {
  const outcome = expectedOutcome(missing);
  if (outcome === 'fail') throw new Error(`E2E_HUB_EXPECTED=1 but: ${reason}`);
  if (outcome === 'skip') test.skip(true, reason);
}
