// SPDX-License-Identifier: Apache-2.0
import { expect, it, vi } from 'vitest';
import { lookupPlace, newestPhonePosition } from './places';

vi.mock('../../lib/gateway', () => ({ viaSdk: async (f: () => unknown) => f() }));

const device = (over: Record<string, unknown>) => ({ id: 'mdv_1', label: 'Phone', kind: 'phone', last_seen_at: null, current: false,
  location: null, location_enabled: true, ring_available: false, ...over });

it('asks the box, never an outside service, for a typed place', async () => {
  const call = vi.fn(async () => ({ state: 'ready', places: [] }));
  await lookupPlace({ call } as never, '12 Orchard Lane, Springfield');
  expect(call).toHaveBeenCalledWith({ method: 'GET', path: '/v1/map/places?q=12%20Orchard%20Lane%2C%20Springfield&limit=5' });
});

it('takes the newest position a phone shared, ignores this browser and devices that shared none', () => {
  const at = (lat: number, t: string) => ({ latitude: lat, longitude: -0.1, recorded_at: t });
  expect(newestPhonePosition(undefined)).toBeUndefined();
  expect(newestPhonePosition({ current: null, devices: [device({}), device({ kind: 'browser', location: at(1, '2026-12-06T10:00:00Z') })] } as never)).toBeUndefined();
  expect(newestPhonePosition({ current: null, devices: [
    device({ id: 'a', location: at(51.4, '2026-12-06T09:00:00Z') }),
    device({ id: 'b', location: at(51.5, '2026-12-06T10:00:00Z') }),
    device({ id: 'c', current: true, location: at(52, '2026-12-06T11:00:00Z') }),
  ] } as never)).toEqual({ lat: 51.5, lon: -0.1 });
});
