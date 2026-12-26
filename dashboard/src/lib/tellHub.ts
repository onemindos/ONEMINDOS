// SPDX-License-Identifier: Apache-2.0
import type { OneMindApi } from '../api/client';
import { ApiError } from '../api/types';
import { csrfToken } from './browserSession';

const ANSWER_MS = 10_000;
const LONGEST_WAIT_MS = 30_000;

/**
 * Tell the hub that this browser's sign-in is locked, or over, and keep trying until it has heard. The page has shown
 * its lock already; this makes the hub refuse the session too. `csrf` belongs to the session meant here: when somebody
 * signs in again meanwhile, a late try carries the old value and the hub refuses it, so it never touches the new one.
 */
export function tellHub(api: Pick<OneMindApi, 'lockSession' | 'logout'>, what: 'locked' | 'out', csrf: string, heard: () => void): () => void {
  let stopped = false;
  let timer: number | undefined;
  let wait = 1000;
  let lock = what === 'locked' && !!api.lockSession;
  async function say() {
    let quiet: number | undefined;
    const silence = new Promise<never>((_, reject) => { quiet = window.setTimeout(() => reject(new Error('no answer')), ANSWER_MS); });
    try {
      await Promise.race([lock ? api.lockSession!(csrf) : api.logout(csrf), silence]);
    } catch (e) {
      if (stopped) return;
      const refused = e instanceof ApiError ? e : undefined;
      // 401: that session is over already. A CSRF refusal after a new sign-in: it was replaced, there is nothing to lock.
      const over = refused?.status === 401 || (refused?.reason === 'csrf' && csrfToken() !== csrf);
      if (!over) {
        // A hub from before the page lock: ending the session is the strongest answer it has.
        if (refused?.status === 404) lock = false;
        timer = window.setTimeout(() => void say(), wait);
        wait = Math.min(LONGEST_WAIT_MS, wait * 2);
        return;
      }
    } finally {
      window.clearTimeout(quiet);
    }
    if (!stopped) heard();
  }
  void say();
  return () => {
    stopped = true;
    window.clearTimeout(timer);
  };
}
