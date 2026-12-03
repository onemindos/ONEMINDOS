// SPDX-License-Identifier: Apache-2.0
/// <reference types="node" />
import { readdirSync, readFileSync } from 'node:fs';
import type { Plugin } from 'vite';

const directory = new URL('../node_modules/@excalidraw/excalidraw/dist/prod/fonts/', import.meta.url);

function fontFiles() {
  const files = new Map<string, URL>();
  for (const family of readdirSync(directory, { withFileTypes: true })) {
    if (!family.isDirectory() || family.name === "Liberation") continue;
    const folder = new URL(`${family.name}/`, directory);
    for (const file of readdirSync(folder)) {
      if (file.endsWith('.woff2')) files.set(`boards-assets/fonts/${family.name}/${file}`, new URL(file, folder));
    }
  }
  // The packaged Liberation is legacy 1.05. Use the verified Nunito face for older scenes instead.
  const fallback = new URL('Nunito/Nunito-Regular-XRXI3I6Li01BKofiOc5wtlZ2di8HDIkhdTQ3j6zbXWjgeg.woff2', directory);
  files.set('boards-assets/fonts/Liberation/LiberationSans-Regular.woff2', fallback);
  return files;
}

export function boardFonts(): Plugin {
  return {
    name: 'onemind-board-fonts',
    configureServer(server) {
      const fonts = fontFiles();
      server.middlewares.use((request, response, next) => {
        const name = request.url?.split('?')[0]?.slice(1);
        const file = name && fonts.get(name);
        if (!file) return next();
        response.setHeader('Content-Type', 'font/woff2');
        response.end(readFileSync(file));
      });
    },
    generateBundle() {
      for (const [fileName, file] of fontFiles()) {
        this.emitFile({ type: 'asset', fileName, source: readFileSync(file) });
      }
    },
  };
}
