// SPDX-License-Identifier: Apache-2.0
/// <reference types="node" />
import { chmodSync, lstatSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import type { Plugin } from 'vite';

function normalize(path: string) {
  const entry = lstatSync(path);
  if (entry.isFile()) {
    chmodSync(path, 0o644);
    return;
  }
  if (!entry.isDirectory()) throw new Error(`Unexpected entry in dashboard output: ${path}`);
  chmodSync(path, 0o755);
  for (const name of readdirSync(path)) normalize(join(path, name));
}

// Vite's public-directory copy can retain private checkout modes. The image copies dist as root and
// serves it from an unprivileged gateway, so every output file and containing directory must be readable there.
export function readableAssets() {
  return {
    name: 'onemind-readable-assets',
    apply: 'build',
    writeBundle: {
      order: 'post',
      sequential: true,
      handler: ({ dir }: { dir?: string }) => {
        if (dir && process.platform !== 'win32') normalize(dir);
      },
    },
  } satisfies Plugin;
}
