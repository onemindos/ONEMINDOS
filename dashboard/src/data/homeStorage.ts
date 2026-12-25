// SPDX-License-Identifier: Apache-2.0
// Home's Storage widget, fed by GET /v1/storage (read-only; owner and admin screens only). Every
// field is checked here and nothing is invented: member capacity is a raw device value, so Home
// shows used data and the disk count, never a "free space" figure.
import type { HomeLoadable, StorageStatus } from '@onemind/ui';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';
import { useGateway, viaSdk } from '../lib/gateway';
import { loadable } from './loadable';

/** The widget's shape from the gateway's answer; throws when the answer is not a storage status. */
export function toStorageStatus(raw: unknown, observedAt: string): StorageStatus {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) throw new Error('The hub returned an invalid storage status.');
  const s = raw as Record<string, unknown>;
  if (typeof s.enabled !== 'boolean' || typeof s.available !== 'boolean') throw new Error('The hub returned an invalid storage status.');
  if (!s.enabled || !s.available) return NO_STORAGE(observedAt);
  const used = typeof s.used_bytes === 'number' && Number.isFinite(s.used_bytes) && s.used_bytes >= 0 ? s.used_bytes : null;
  return {
    state: typeof s.state === 'string' && s.state ? s.state : null,
    encrypted: typeof s.encrypted === 'boolean' ? s.encrypted : null,
    used_bytes: used,
    disks: Array.isArray(s.members) ? s.members.length : 0,
    observed_at: observedAt,
  };
}

/** An honest empty answer: demo mode, a disabled service, or nobody allowed to read it. */
export const NO_STORAGE = (observedAt: string): StorageStatus => ({ state: null, encrypted: null, used_bytes: null, disks: 0, observed_at: observedAt });

/** Polls storage every 30 s; `enabled` is false for people who may not read it. */
export function useHomeStorage(enabled: boolean): { value: HomeLoadable<StorageStatus>; reload: () => Promise<void> } {
  const { token, mock } = useSignedIn();
  const sdk = useGateway(token);
  const p = usePoll(async () => {
    if (mock || !enabled) return NO_STORAGE(new Date().toISOString());
    return toStorageStatus(await viaSdk(() => sdk.call<unknown>({ method: 'GET', path: '/v1/storage' })), new Date().toISOString());
  }, 30_000);
  return { value: loadable(p), reload: p.reload };
}
