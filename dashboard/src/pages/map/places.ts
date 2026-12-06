// SPDX-License-Identifier: Apache-2.0
// Offline place lookup and the paired phone's shared position, for the setup map (founder 2026-12-06: the
// onboarding finds the owner's town offline and shows the phone on the map as it builds).
// - GET /v1/map/places: the GeoNames town and city index in the image (core geo/places.py). City-centre precision;
//   the box has no street index yet. Nothing leaves the box.
// - GET /v1/find: positions a phone shared voluntarily through the Find app (owner only). No position, no pin there.
import type { components, OneMind } from '@onemind/sdk';
import type { PlaceLookup } from '@onemind/ui';
import { viaSdk } from '../../lib/gateway';

type FindView = components['schemas']['FindView'];

export function lookupPlace(sdk: OneMind, query: string, limit = 5): Promise<PlaceLookup> {
  return viaSdk(() => sdk.call<PlaceLookup>({ method: 'GET', path: `/v1/map/places?q=${encodeURIComponent(query)}&limit=${limit}` }));
}

/** The newest position a phone (not this browser) shared, or undefined when none has. */
export function newestPhonePosition(view: FindView | undefined): { lat: number; lon: number } | undefined {
  const shared = (view?.devices ?? []).filter((d) => d.kind === 'phone' && !d.current && d.location)
    .sort((a, b) => Date.parse(b.location!.recorded_at) - Date.parse(a.location!.recorded_at));
  const loc = shared[0]?.location;
  return loc ? { lat: loc.latitude, lon: loc.longitude } : undefined;
}

export async function phonePosition(sdk: OneMind): Promise<{ lat: number; lon: number } | undefined> {
  return newestPhonePosition(await viaSdk(() => sdk.call<FindView>({ method: 'GET', path: '/v1/find' })));
}
