// SPDX-License-Identifier: Apache-2.0
// Each golden spec signs in with its own owner token so the gateway's per-token pace budget is not shared
// across specs (run 48498073745: 429 on a UI write after earlier specs drained the one shared bucket).
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { expect, test } from '@playwright/test';
import { hubEnv, specOwnerToken, type HubEnv } from '../lib/env';

function withEnv(vars: Record<string, string | undefined>, body: () => void) {
  const saved = Object.fromEntries(Object.keys(vars).map((k) => [k, process.env[k]]));
  for (const [k, v] of Object.entries(vars)) if (v === undefined) delete process.env[k]; else process.env[k] = v;
  try { body(); } finally {
    for (const [k, v] of Object.entries(saved)) if (v === undefined) delete process.env[k]; else process.env[k] = v;
  }
}

test('a spec with its own token uses it; without one it falls back to the install owner token', () => {
  const dir = mkdtempSync(join(tmpdir(), 'e2e-env-'));
  try {
    writeFileSync(join(dir, 'install.token'), 'install-owner-token-0000\n');
    const vars = { E2E_HUB_URL: 'https://onemind.local:18080', E2E_OWNER_TOKEN_FILE: join(dir, 'install.token') };
    withEnv({ ...vars, E2E_OWNER_SPEC_TOKENS_DIR: undefined }, () => {
      expect((hubEnv() as HubEnv).ownerToken).toBe('install-owner-token-0000');
    });
    withEnv({ ...vars, E2E_OWNER_SPEC_TOKENS_DIR: dir }, () => {
      // No env.token yet: the install token.
      expect(specOwnerToken()).toBeUndefined();
      expect((hubEnv() as HubEnv).ownerToken).toBe('install-owner-token-0000');
      writeFileSync(join(dir, 'env.token'), 'spec-owner-token-env-0000\n');
      expect((hubEnv() as HubEnv).ownerToken).toBe('spec-owner-token-env-0000');
      expect(specOwnerToken(join(dir, 'missing'))).toBeUndefined();
    });
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});
