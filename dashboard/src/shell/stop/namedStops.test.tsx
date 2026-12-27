// SPDX-License-Identifier: Apache-2.0
import { renderHook, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { forgetStopScopes, useNamedStopTargets } from './namedStops';

vi.mock('../../session', () => { const signOut = vi.fn(); return { useSignedIn: () => ({ token: 't', signOut, mock: false }), useSession: () => ({ signOut }) }; });
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); forgetStopScopes(); });

/** `refused`: how many times the hub first turns the API description down. */
function hub(refused = 0) {
  let asked = 0;
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const path = new URL(String(url), window.location.origin).pathname;
    if (path === '/openapi.json') {
      asked += 1;
      if (asked <= refused) return Response.json({ error: 'unavailable', message: 'busy' }, { status: 503 });
      return Response.json({ components: { schemas: { StopScope: { properties: { kind: { enum: ['category', 'app'] } } } } } });
    }
    return Response.json([{ id: 'whoami', installed: true }]);
  }));
  return () => asked;
}
const targets = () => renderHook(() => useNamedStopTargets(true));

it('reads the API description once for the bar and the Stop page, also when one of them opens again', async () => {
  const asked = hub();
  const bar = targets(), page = targets();
  await waitFor(() => expect(bar.result.current.app.ids).toEqual(['app:whoami']));
  await waitFor(() => expect(page.result.current.app.ids).toEqual(['app:whoami']));
  page.unmount();
  const again = targets();
  await waitFor(() => expect(again.result.current.app.supported).toBe(true));
  expect(again.result.current.machine.supported).toBe(false);
  expect(asked()).toBe(1);
});

it('asks again after a refusal, at the next look and without a new page', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const asked = hub(1);
  const bar = targets();
  await waitFor(() => expect(asked()).toBe(1));
  await waitFor(() => expect(bar.result.current.app.loading).toBe(false));
  expect(bar.result.current.app.supported).toBe(false);
  await vi.advanceTimersByTimeAsync(300_000);
  await waitFor(() => expect(bar.result.current.app.supported).toBe(true));
  await vi.advanceTimersByTimeAsync(600_000);
  expect(asked()).toBe(2);
});

it('asks nothing for a person who may not stop anything', () => {
  const asked = hub();
  renderHook(() => useNamedStopTargets(false));
  expect(asked()).toBe(0);
});
