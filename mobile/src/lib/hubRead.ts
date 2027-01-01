// SPDX-License-Identifier: Apache-2.0
// One honest read of a hub route for the screens that show a hub page as it is (Notifications, Security,
// Recovery, Standing approvals, Cameras, Projects, Vault, TAK, Fabric, Studio). It never invents data: the answer is
// `ready` with what the box said, or one of four plain reasons there is nothing to show.
import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError } from '../api/types';
import { useSignedIn } from '../session';

export type ReadState = 'loading' | 'ready' | 'forbidden' | 'absent' | 'error';

export interface HubRead {
  state: ReadState;
  data?: unknown;
  error?: ApiError;
  reload(): Promise<void>;
}

/** An object, or an empty one: hub answers are read defensively because a route may add fields later. */
export function obj(v: unknown): Record<string, unknown> {
  return v && typeof v === 'object' && !Array.isArray(v) ? (v as Record<string, unknown>) : {};
}
export function arr(v: unknown): unknown[] {
  return Array.isArray(v) ? v : [];
}
export function str(v: unknown): string | undefined {
  return typeof v === 'string' && v ? v : undefined;
}

/** Read `path` once the box lists `op` (an `OP` value). `op` undefined means "no feature check". */
export function useHubRead(path: string, op?: string): HubRead {
  const { api, features } = useSignedIn();
  const listed = op === undefined || features.has(op);
  const can = listed && typeof api.getJson === 'function';
  const [res, setRes] = useState<Pick<HubRead, 'state' | 'data' | 'error'>>({ state: 'loading' });
  const seq = useRef(0);
  const reload = useCallback(async () => {
    const mine = ++seq.current;
    if (!can) {
      setRes({ state: 'absent' });
      return;
    }
    try {
      const data = await api.getJson!(path);
      if (mine === seq.current) setRes({ state: 'ready', data });
    } catch (e) {
      if (mine !== seq.current) return;
      const err = e instanceof ApiError ? e : undefined;
      if (err?.status === 403) setRes({ state: 'forbidden' });
      else if (err?.status === 404) setRes({ state: 'absent' });
      else setRes({ state: 'error', error: err ?? new ApiError(0, 'unknown', String(e)) });
    }
  }, [api, can, path]);
  useEffect(() => {
    void reload();
    return () => {
      seq.current++;
    };
  }, [reload]);
  return { ...res, reload };
}
