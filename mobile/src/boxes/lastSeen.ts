// SPDX-License-Identifier: Apache-2.0
import { useCallback, useEffect, useState } from 'react';
import type { OneMindApi } from '../api/client';
import type { LiveConnection } from '../storage';
import { readBoxLastSeen, rememberBoxLastSeen } from './boxes';

export interface LastSeenBox {
  name: string;
  at: number;
}

const forgotten = new WeakSet<OneMindApi>();

export function stopLastSeenUpdates(api: OneMindApi): void {
  forgotten.add(api);
}

export function useLastSeenBox(api: OneMindApi, { hubUrl, localAccount }: LiveConnection) {
  const [lastSeenBox, setLastSeenBox] = useState<LastSeenBox>();
  useEffect(() => {
    let active = true;
    void readBoxLastSeen({ hubUrl, localAccount }).then(saved => {
      if (active && !forgotten.has(api)) setLastSeenBox(box => box ?? saved);
    });
    return () => { active = false; };
  }, [api, hubUrl, localAccount]);

  const rememberSeen = useCallback((name: string) => {
    if (forgotten.has(api)) return;
    const box = { name, at: Date.now() };
    setLastSeenBox(box);
    void rememberBoxLastSeen({ hubUrl, localAccount }, box).catch(() => undefined);
  }, [api, hubUrl, localAccount]);

  return { lastSeenBox, rememberSeen };
}
