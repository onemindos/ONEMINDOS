// SPDX-License-Identifier: Apache-2.0
import { useEffect, useState } from 'react';
import { OneMindError, type OneMind } from '@onemind/sdk';
import { wireEvent, type WireEvent } from './model';

export const WIRE_LIMIT = 48;
const FLUSH_MS = 250;
type StreamState = 'waiting' | 'received' | 'reconnecting' | 'denied' | 'unavailable' | 'off';

interface FabricWire {
  stream: StreamState;
  rows: WireEvent[];
  count: number;
  gap: boolean;
}

const empty = (enabled: boolean): FabricWire => ({ stream: enabled ? 'waiting' : 'off', rows: [], count: 0, gap: false });

export function useFabricWire(sdk: OneMind, enabled: boolean): FabricWire {
  const [wire, setWire] = useState(() => empty(enabled));

  useEffect(() => {
    setWire(empty(enabled));
    if (!enabled) return;

    const controller = new AbortController();
    let pending: WireEvent[] = [];
    let newCount = 0;
    let timer: number | undefined;

    function flush() {
      timer = undefined;
      const batch = pending.reverse();
      const count = newCount;
      pending = [];
      newCount = 0;
      setWire(current => ({
        ...current,
        rows: [...batch, ...current.rows].slice(0, WIRE_LIMIT),
        count: current.count + count,
      }));
    }

    // A server-side wildcard includes permitted asset events. The initial asset snapshot describes
    // existing values and is excluded from the traffic count. The SDK handles replay and reconnects.
    void sdk.events.subscribe({
      types: ['*'], signal: controller.signal,
      onConnectionState: state => {
        setWire(current => ({ ...current, stream: state === 'connected' ? 'received' : 'reconnecting' }));
      },
    }, event => {
      if (controller.signal.aborted) return;
      if (event.type === 'stream.snapshot') return;
      if (event.type === 'stream.reset') {
        setWire(current => ({ ...current, gap: true }));
        return;
      }
      const row = wireEvent(event);
      if (!row) return;
      newCount += 1;
      if (pending.length === WIRE_LIMIT) pending.shift();
      pending.push(row);
      timer ??= window.setTimeout(flush, FLUSH_MS);
    }).catch((error: unknown) => {
      if (controller.signal.aborted) return;
      const denied = error instanceof OneMindError && (error.status === 401 || error.status === 403);
      if (denied && timer !== undefined) window.clearTimeout(timer);
      setWire(current => denied ? { ...empty(enabled), stream: 'denied' } : { ...current, stream: 'unavailable' });
    });

    return () => {
      controller.abort();
      if (timer !== undefined) window.clearTimeout(timer);
    };
  }, [sdk, enabled]);

  return wire;
}
