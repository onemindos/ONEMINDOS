// SPDX-License-Identifier: Apache-2.0
import type { components } from '@onemind/sdk';
import { ApiError } from '../../api/types';
import { viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useBuiltinClient } from '../registry';

const AGAIN_MS = 2000;
const passing = (e: unknown) => e instanceof ApiError && (e.status === 0 || e.status === 429 || e.status >= 500);

/**
 * The places of this hub, for their names. The shared client sends a read once, so one lost answer used to leave
 * "Could not load places" standing until somebody pressed Retry. Here it is asked again at once, and every minute.
 */
export function useSites() {
  const client = useBuiltinClient();
  const read = () => viaSdk(() => client.call<components['schemas']['GeoSite'][]>({ method: 'GET', path: '/v1/sites' }));
  const res = usePoll(async () => {
    try { return await read(); } catch (e) {
      if (!passing(e)) throw e;
      await new Promise((resolve) => setTimeout(resolve, AGAIN_MS));
      return read();
    }
  }, 60_000);
  // Names that are already here stay good, and who may not see places has nothing to try again.
  return { ...res, failed: !!res.error && !res.data && res.error.status !== 403 };
}
