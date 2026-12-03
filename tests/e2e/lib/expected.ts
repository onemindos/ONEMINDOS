// SPDX-License-Identifier: Apache-2.0
/**
 * Skip or fail when the harness did not hand the specs what they need.
 *
 * A bare `test.skip` on a missing variable reports green with nothing run. The harness that brings up
 * a real hub (harness/run.sh) sets E2E_HUB_EXPECTED=1: there a missing variable means the harness is
 * broken, so the spec fails. Without the flag (a developer running one spec by hand) it still skips.
 */
import { readFileSync } from 'node:fs';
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

interface ListedSkip { project: string; file: string; title: string; reason: string }

/**
 * The reason a spec may skip on the harness run, read from lib/expected-skips.json. The harness fails the run on any
 * skipped test that is not listed there (harness/check-skips.mjs), so a spec cannot skip without being named. A
 * spec whose file/title is not listed throws, which makes the skip a failure instead of a quiet pass.
 */
export function expectedSkipReason(file: string, title: string): string {
  const list = (JSON.parse(readFileSync(new URL('./expected-skips.json', import.meta.url), 'utf8')) as { skips: ListedSkip[] }).skips;
  const hit = list.find((e) => e.file === file && e.title === title);
  if (!hit) throw new Error(`${file} > ${title} skips but is not listed in lib/expected-skips.json`);
  return hit.reason;
}
