// SPDX-License-Identifier: Apache-2.0
// The honest list of small surfaces. Every entry says what exists today; none is shown to a person while its
// state is "planned" (surfaceVisible), so there are no fake screens. When a surface ships, its state changes
// here, in the same PR as its first real screen.
import type { SurfaceId } from './rules';

export type SurfaceState = 'planned' | 'scaffold' | 'live';

export interface SurfaceInfo {
  id: SurfaceId;
  name: string;
  platform: 'android' | 'ios';
  state: SurfaceState;
  gives: string;
  /** The "coming" note: what is missing, in plain words. */
  coming: string;
}

export const SURFACES: readonly SurfaceInfo[] = [
  { id: 'wear-os', name: 'Wear OS watch', platform: 'android', state: 'scaffold',
    gives: 'Needs you, Stop (hold), push-to-talk on the wrist',
    coming: 'Coming: the watch app is not built yet. Only the box API, this client and the build switch exist.' },
  { id: 'apple-watch', name: 'Apple Watch', platform: 'ios', state: 'scaffold',
    gives: 'Needs you, Stop (hold), push-to-talk on the wrist',
    coming: 'Coming: the watchOS target is not built yet. Only the box API, this client and the build switch exist.' },
  { id: 'android-auto', name: 'Android Auto', platform: 'android', state: 'scaffold',
    gives: 'Read-only brief and voice',
    coming: 'Coming: the Car App Library screens are not built yet. Only the box API, this client and the build switch exist.' },
  { id: 'carplay', name: 'CarPlay', platform: 'ios', state: 'scaffold',
    gives: 'Read-only brief and voice',
    coming: 'Coming: the CarPlay templates are not built yet, and CarPlay needs an Apple entitlement request first (UNVERIFIED category).' },
];

/** A person sees a surface only once it is live. Scaffolds and plans never show. */
export function surfaceVisible(s: SurfaceInfo): boolean {
  return s.state === 'live';
}

/**
 * The build switch. EXPO_PUBLIC_ONEMIND_SURFACES (and the config plugin's ONEMIND_SURFACES) is a comma list of
 * surface ids; unset or empty means none, which is the shipping default.
 */
export function enabledSurfaces(raw: string | undefined = process.env.EXPO_PUBLIC_ONEMIND_SURFACES): SurfaceId[] {
  const known = new Set<string>(SURFACES.map((s) => s.id));
  return (raw ?? '').split(',').map((s) => s.trim()).filter((s): s is SurfaceId => known.has(s));
}
