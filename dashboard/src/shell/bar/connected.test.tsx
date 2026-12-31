// SPDX-License-Identifier: Apache-2.0
// Restart and Shut down stand side by side in the OneMind menu: one question to the hub answers both.
import { renderHook, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { useRestart, useShutdown } from './connected';

const me = vi.hoisted(() => ({ token: 'one' }));
vi.mock('../../session', () => ({ useSignedIn: () => ({ token: me.token, person: 'owner', mock: false }), useSession: () => ({}) }));
afterEach(() => vi.unstubAllGlobals());

const both = () => renderHook(() => [useRestart(), useShutdown()] as const);
const found = { controls: [{ type: 'system.restart', available: true }, { type: 'system.shutdown', available: false, unavailable_reason: 'Not on this box' }] };

it('asks once for both, and again the next time and for another person', async () => {
  const asked = vi.fn(async () => Response.json(found));
  vi.stubGlobal('fetch', asked);
  const first = both();
  await waitFor(() => expect(first.result.current.map(one => one.off)).toEqual([undefined, 'Not on this box']));
  expect(asked).toHaveBeenCalledTimes(1);
  first.unmount();
  me.token = 'two';
  const second = both();
  await waitFor(() => expect(second.result.current[0].off).toBeUndefined());
  expect(asked).toHaveBeenCalledTimes(2);
});

it('says Unknown for both when that one question fails, and asks again later', async () => {
  const asked = vi.fn(async () => Response.json({ error: 'unavailable' }, { status: 503 }));
  vi.stubGlobal('fetch', asked);
  const failed = both();
  await waitFor(() => expect(failed.result.current.map(one => one.off)).toEqual(['Unknown', 'Unknown']));
  failed.unmount();
  vi.stubGlobal('fetch', vi.fn(async () => Response.json(found)));
  const later = both();
  await waitFor(() => expect(later.result.current[0].off).toBeUndefined());
});
