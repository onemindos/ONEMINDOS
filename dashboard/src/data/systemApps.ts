// SPDX-License-Identifier: Apache-2.0
import type { OneMind, components } from '@onemind/sdk';
import { ApiError } from '../api/types';
import { viaSdk } from '../lib/gateway';

export type SystemAppRow = components['schemas']['SystemAppRow'];

/** GET /v1/system-apps, checked row by row: a malformed answer is an error, never a half-drawn list. */
export async function readSystemApps(client: OneMind): Promise<SystemAppRow[]> {
  const value = await viaSdk(() => client.call<unknown>({ method: 'GET', path: '/v1/system-apps' }));
  const ok = (r: unknown): r is SystemAppRow => {
    const x = r as Record<string, unknown> | null;
    return !!x && typeof x.id === 'string' && typeof x.name === 'string' && (x.kind === 'container' || x.kind === 'native')
      && (x.disable === 'allowed' || x.disable === 'never') && typeof x.enabled === 'boolean' && typeof x.can_disable === 'boolean';
  };
  if (!Array.isArray(value) || !value.every(ok)) throw new ApiError(200, 'unknown', 'The hub returned an invalid list of built-in apps.');
  return value;
}

