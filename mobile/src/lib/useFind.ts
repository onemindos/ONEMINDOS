// SPDX-License-Identifier: Apache-2.0
// The Find layer's data: `GET /v1/find`, read when the Map opens and again every 30 s while it is in the foreground
// (Find has no event of its own; asset values arrive on the event stream and TAK rides on that). A failed read keeps the
// last good list and says so.
import { useEffect, useState } from 'react';
import { AppState } from 'react-native';
import type { components } from '@onemind/sdk';
import { OP, sdkOf } from '../api/client';
import { useSignedIn } from '../session';

type FindView = components['schemas']['FindView'];

export const FIND_POLL_MS = 30_000;

export interface FindFeed {
  view?: FindView;
  supported: boolean;
  /** The last read failed; `view` still holds the last good one. */
  failed: boolean;
  loading: boolean;
}

export function useFind(pollMs = FIND_POLL_MS): FindFeed {
  const { api, features } = useSignedIn();
  const sdk = sdkOf(api);
  const supported = features.has(OP.find) && !!sdk;
  const [state, setState] = useState<Omit<FindFeed, 'supported'>>({ failed: false, loading: supported });

  useEffect(() => {
    if (!supported) {
      setState({ failed: false, loading: false });
      return;
    }
    let alive = true;
    const read = () => {
      sdk!.call<FindView>({ method: 'GET', path: '/v1/find' }).then(
        (view) => { if (alive) setState({ view, failed: false, loading: false }); },
        () => { if (alive) setState((s) => ({ view: s.view, failed: true, loading: false })); },
      );
    };
    read();
    const timer = setInterval(() => { if (AppState.currentState !== 'background') read(); }, pollMs);
    return () => { alive = false; clearInterval(timer); };
  }, [sdk, supported, pollMs]);

  return { ...state, supported };
}
