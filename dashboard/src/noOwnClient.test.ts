// SPDX-License-Identifier: Apache-2.0
// A screen must not build its own @onemind/sdk client: only the shared one (lib/gateway.ts, api/client.ts) carries
// the step-up, verification and box-code handlers, so a private client leaves the owner stuck at an identity check.
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { expect, it } from 'vitest';

const SRC = __dirname;
// files/api.ts wraps its own transport (uploads) and sets the same three handlers; the test below checks that.
const OWNERS = new Set(['lib/gateway.ts', 'api/client.ts', 'files/api.ts']);

function sources(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    const p = join(dir, e.name);
    if (e.isDirectory()) return sources(p);
    return /\.(ts|tsx)$/.test(e.name) && !/\.test\.tsx?$/.test(e.name) ? [p] : [];
  });
}

it('no screen or hook constructs its own OneMind client', () => {
  const offenders = sources(SRC).map((p) => p.slice(SRC.length + 1)).filter((rel) => !OWNERS.has(rel))
    .filter((rel) => /new OneMind\(/.test(readFileSync(join(SRC, rel), 'utf8')));
  expect(offenders).toEqual([]);
});

it('every allowed owner of a client sets the step-up, verification and box-code handlers', () => {
  for (const rel of OWNERS) {
    const text = readFileSync(join(SRC, rel), 'utf8');
    for (const h of ['stepUp:', 'stepUpVerification:', 'boxCode:']) expect(text, rel + ' ' + h).toContain(h);
  }
});

it('no screen tells the owner to sign out and in again to finish a step-up', () => {
  const offenders = sources(join(SRC, 'pages')).filter((p) => readFileSync(p, 'utf8').split('\n')
    .some((line) => /step_up_required/.test(line) && /Sign out(,| and) sign in|sign out, sign in/i.test(line)));
  expect(offenders).toEqual([]);
});
