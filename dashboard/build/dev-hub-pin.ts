// SPDX-License-Identifier: Apache-2.0
// `npm run dev:hub-pin`: pin a box's CA once for the dev server (build/dev-hub.ts, docs/learning/lab-live-loop.md).
import { pinHubCa } from './dev-hub.ts';

pinHubCa().catch((err: unknown) => {
  console.error(`dev:hub-pin: ${err instanceof Error ? err.message : String(err)}`);
  process.exit(1);
});
