// SPDX-License-Identifier: Apache-2.0
// @vitest-environment node
import { chmodSync, copyFileSync, mkdirSync, mkdtempSync, readFileSync, rmSync, statSync, symlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterEach, beforeEach, expect, it } from 'vitest';
import { readableAssets } from './readable-assets';

let root: string;

beforeEach(() => { root = mkdtempSync(join(tmpdir(), 'onemind-assets-')); });
afterEach(() => { rmSync(root, { recursive: true, force: true }); });

const mode = (path: string) => statSync(path).mode & 0o777;

it.skipIf(process.platform === 'win32')('makes private copied public assets and nested directories readable to the gateway', () => {
  const source = join(root, 'favicon-64.png');
  copyFileSync(new URL('../public/brand/favicon-64.png', import.meta.url), source);
  chmodSync(source, 0o600);
  const dist = join(root, 'dist');
  const brand = join(dist, 'brand');
  mkdirSync(dist, { mode: 0o700 });
  mkdirSync(brand, { mode: 0o700 });
  const png = join(brand, 'favicon-64.png');
  copyFileSync(source, png);
  const index = join(dist, 'index.html');
  writeFileSync(index, '<!doctype html>', { mode: 0o700 });
  expect(mode(png)).toBe(0o600);

  readableAssets().writeBundle.handler({ dir: dist });

  expect(mode(dist)).toBe(0o755);
  expect(mode(brand)).toBe(0o755);
  expect(mode(png)).toBe(0o644);
  expect(mode(index)).toBe(0o644);
  expect(mode(source)).toBe(0o600);
  expect(readFileSync(png)).toEqual(readFileSync(source));
});

it.skipIf(process.platform === 'win32')('fails before changing a symlink target outside the build output', () => {
  const dist = join(root, 'dist');
  mkdirSync(dist);
  const privateFile = join(root, 'private');
  writeFileSync(privateFile, 'private', { mode: 0o600 });
  symlinkSync(privateFile, join(dist, 'unexpected'));

  expect(() => readableAssets().writeBundle.handler({ dir: dist })).toThrow('Unexpected entry in dashboard output');
  expect(mode(privateFile)).toBe(0o600);
});
