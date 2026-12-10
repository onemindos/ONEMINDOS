// SPDX-License-Identifier: Apache-2.0
/// <reference types="vitest/config" />
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { boardFonts } from './build/board-fonts';
import { devProxy } from './build/dev-hub';
import { readableAssets } from './build/readable-assets';

// @onemind/ui is consumed from source (../ui/src), so the dashboard needs no ui build step and
// ui/ needs no npm install of its own. Shared dependencies resolve from dashboard/node_modules.
const uiSrc = decodeURIComponent(new URL('../ui/src', import.meta.url).pathname);
const sdkSrc = decodeURIComponent(new URL('../sdk/ts/src', import.meta.url).pathname);
const openapiDir = decodeURIComponent(new URL('../sdk/openapi', import.meta.url).pathname); // read by the CI-08 drift test

// The gateway (core/) serves dist/ at "/" with SPA fallback (contract §3 "Static").
// In dev, /v1 and /healthz are proxied to a local gateway on :8080 (contract §1), or with ONEMIND_DEV_HUB=https://<box>
// to a real box whose CA is pinned on this computer (build/dev-hub.ts, docs/learning/lab-live-loop.md).
export default defineConfig({
  plugins: [react(), boardFonts(), readableAssets()],
  resolve: {
    alias: [{ find: /^@onemind\/ui$/, replacement: `${uiSrc}/index.ts` }, { find: /^@onemind\/sdk$/, replacement: `${sdkSrc}/index.ts` }],
    dedupe: ['react', 'react-dom', 'uqr', 'lucide-react', '@phosphor-icons/react'],
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
    // The gateway rate-limits every unauthenticated GET from one address (core guard.py: reads 20/s, burst 60), and the
    // dashboard's scripts and styles are such GETs. Left to split by import, a cold load fetched about 40 files, so a
    // second page load a few seconds after the first got 429 on lazy chunks (Market, systemApps, MarketSidebar) and
    // the screen fell to the error note (golden path, flow 01). Chunks under 20 kB merge into a neighbour: about 20 files.
    rollupOptions: { output: { experimentalMinChunkSize: 20_000 } },
  },
  server: {
    fs: { allow: ['.', uiSrc, sdkSrc, openapiDir, '../brand/logo/png/color'] },
    proxy: devProxy(),
  },
  test: {
    environment: 'jsdom',
    globals: true,
    // 5 s is vitest's default. The userEvent suites (locale, Control Hub secrets, screens, Usage, Agent stop, the
    // app store depth, Files) take 1.2 to 2.1 s on an idle 4-CPU machine and past 5 s when other test files share
    // it, while they pass on 16 CPUs. A timeout only decides when a hung test is given up: 15 s still catches a
    // hang. No test is skipped. (A few tests set their own, longer limit and keep it.)
    testTimeout: 15_000,
    hookTimeout: 15_000,
    setupFiles: ['./src/test/setup.ts'],
    // Styles are skipped, except the desktop frame's, which polish.test.ts reads with ?raw.
    css: { include: [/shell\/desktop\.css/] },
  },
});
