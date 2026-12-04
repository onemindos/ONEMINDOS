// SPDX-License-Identifier: Apache-2.0
// G2b: the two live layers that sit on the map next to the box's own devices.
//  - Find: the devices of this person that chose to share their location (`GET /v1/find`, consent per device).
//  - TAK: positions the box's TAK service reports, which arrive on `GET /v1/events` like every other asset value,
//    under an asset class that starts with `tak`. Nothing is invented: no reports means an empty layer that says why.
// Pure functions, tested directly. Freshness uses the same thresholds as the asset tiles.
import type { components } from '@onemind/sdk';
import { ageSeconds, positionOf, type Asset, type Freshness } from './map';
import { OFFLINE_AFTER_S, STALE_AFTER_S } from './time';

type FindView = components['schemas']['FindView'];

export type LayerId = 'devices' | 'find' | 'tak';

export const LAYER_WORD: Record<LayerId, string> = { devices: 'Devices', find: 'Find', tak: 'TAK' };

/** True for an asset the TAK service reports (`tak`, `tak.unit`, `tak-marker`). */
export const isTak = (a: Asset): boolean => /^tak([._-]|$)/i.test(a.cls);

export interface FindPin {
  id: string;
  label: string;
  kind: string;
  lat: number;
  lon: number;
  recordedAt: string;
  current: boolean;
  fresh: Freshness;
}

/** Freshness of a position by its own recording time. */
export function positionFreshness(recordedAt: string, now: number): Freshness {
  const age = ageSeconds(recordedAt, now);
  if (age === null || age >= OFFLINE_AFTER_S) return 'offline';
  return age >= STALE_AFTER_S ? 'stale' : 'fresh';
}

/** Devices that have a position the person agreed to share. A device with sharing off or no fix is not a pin. */
export function findPins(view: FindView | undefined, now: number): FindPin[] {
  return (view?.devices ?? []).flatMap((d) => {
    if (!d.location_enabled || !d.location) return [];
    const { latitude: lat, longitude: lon, recorded_at: recordedAt } = d.location;
    if (!Number.isFinite(lat) || !Number.isFinite(lon)) return [];
    return [{ id: d.id, label: d.label, kind: d.kind, lat, lon, recordedAt, current: d.current, fresh: positionFreshness(recordedAt, now) }];
  });
}

/** Devices in the Find list that are not on the map, with the reason in words. */
export function findHidden(view: FindView | undefined): Array<{ id: string; label: string; why: string }> {
  return (view?.devices ?? []).flatMap((d) => {
    if (!d.location_enabled) return [{ id: d.id, label: d.label, why: 'Location sharing is off on this device.' }];
    if (!d.location) return [{ id: d.id, label: d.label, why: 'No position reported yet.' }];
    return [];
  });
}

export function pointsOf(pins: FindPin[]) {
  return {
    type: 'FeatureCollection' as const,
    features: pins.map((p) => ({ type: 'Feature' as const, id: p.id, properties: { key: `find.${p.id}`, name: p.label, fresh: p.fresh }, geometry: { type: 'Point' as const, coordinates: [p.lon, p.lat] } })),
  };
}

/** Which assets the Devices layer and the TAK layer hold. Each asset is in exactly one. */
export function splitAssets(assets: Asset[]): { devices: Asset[]; tak: Asset[] } {
  return { devices: assets.filter((a) => !isTak(a)), tak: assets.filter(isTak) };
}

/** What a layer with nothing on it means, in words, so an empty layer is never mistaken for a broken one. */
export function emptyLayerNote(layer: 'find' | 'tak', opts: { feedOpen: boolean; findSupported: boolean; findFailed: boolean }): string {
  if (layer === 'find') {
    if (!opts.findSupported) return 'This box does not offer Find yet.';
    if (opts.findFailed) return 'Find could not be read from the box. Pull to refresh.';
    return 'No device is sharing its location. Turn on location sharing for a device in Find.';
  }
  return opts.feedOpen
    ? 'TAK is not sending positions to your box. Install or start TAK from Apps, then connect a TAK client.'
    : 'Waiting for the box. TAK positions appear here when the live connection is open.';
}

/** The TAK assets that carry a position, so the layer says how many are placed. */
export const takPlaced = (tak: Asset[]): number => tak.filter((a) => !!positionOf(a)).length;
