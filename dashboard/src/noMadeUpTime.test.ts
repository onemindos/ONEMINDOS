// SPDX-License-Identifier: Apache-2.0
// A time that is not known is missing. Written as January 1, 1970 it once told people "20812 days ago".
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { expect, it } from 'vitest';

it('no code outside tests makes up a time with new Date(0)', () => {
  // vitest runs in dashboard/; @onemind/ui is its neighbour.
  const files = ['src', '../ui/src'].flatMap((dir) => readdirSync(dir, { recursive: true, encoding: 'utf8' }).map((f) => join(dir, f)))
    .filter((f) => /\.tsx?$/.test(f) && !/\.test\.tsx?$/.test(f));
  expect(files.length).toBeGreaterThan(500);
  expect(files.filter((f) => /new Date\(\s*0\s*\)/.test(readFileSync(f, 'utf8')))).toEqual([]);
});
