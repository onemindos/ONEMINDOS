// SPDX-License-Identifier: Apache-2.0
// The map twin and scenes, as plain functions (tests need no browser).
// - GET /v1/map/twin: where the owner put the box, a node or a machine (never measured). PUT/DELETE
//   /v1/map/twin/places/{key} is the owner's word for one thing.
// - GET /v1/system/position: the box's own GNSS fix, which wins over the owner's word for the box.
// - GET/PUT /v1/me/map-scenes: one person's saved views of the Map (place, view, layers, states).
import type { components, OneMind } from '@onemind/sdk';
import type { BoxPosition } from '../../api/client';
import { viaSdk } from '../../lib/gateway';
import type { BoxFix, TwinPlace } from './model';

export type Scene = components['schemas']['Scene'];
export type SceneDocument = components['schemas']['SceneDocument'];
export const MAX_SCENES = 24;

export const readTwin = (sdk: OneMind) => viaSdk(() => sdk.call<components['schemas']['MapTwin']>({ method: 'GET', path: '/v1/map/twin' })).then((t) => t.places as TwinPlace[]);
export function placeThing(sdk: OneMind, key: string, lat: number, lon: number, { createOnly = false } = {}) {
  const position = { lat, lon };
  const body = createOnly ? { ...position, create_only: true } satisfies components['schemas']['PlaceBody'] : position;
  return viaSdk(() => sdk.call<TwinPlace>({ method: 'PUT', path: `/v1/map/twin/places/${encodeURIComponent(key)}`, body }));
}
export const unplaceThing = (sdk: OneMind, key: string) =>
  viaSdk(() => sdk.call<void>({ method: 'DELETE', path: `/v1/map/twin/places/${encodeURIComponent(key)}` }));
export const readScenes = (sdk: OneMind) => viaSdk(() => sdk.call<SceneDocument>({ method: 'GET', path: '/v1/me/map-scenes' })).then((d) => d.scenes);
export const saveScenes = (sdk: OneMind, scenes: Scene[]) =>
  viaSdk(() => sdk.call<SceneDocument>({ method: 'PUT', path: '/v1/me/map-scenes', body: { scenes } })).then((d) => d.scenes);

/** A fix is usable only when the receiver says it has one and gave both numbers. */
export function boxFix(p: BoxPosition | undefined): BoxFix | undefined {
  if (!p || p.fix === 'none' || p.latitude == null || p.longitude == null) return undefined;
  return { lat: p.latitude, lon: p.longitude, ...(p.accuracy_m != null ? { accuracyM: p.accuracy_m } : {}), ...(p.time ? { at: p.time } : {}) };
}

/** What a typed latitude and longitude mean: finite degrees in range, or undefined (never a guess). */
export function parseLatLon(lat: string, lon: string): { lat: number; lon: number } | undefined {
  const la = Number(lat.trim().replace(',', '.')), lo = Number(lon.trim().replace(',', '.'));
  if (lat.trim() === '' || lon.trim() === '' || !Number.isFinite(la) || !Number.isFinite(lo)) return undefined;
  if (Math.abs(la) > 90 || Math.abs(lo) > 180) return undefined;
  return { lat: la, lon: lo };
}

const slug = (name: string) => name.toLowerCase().normalize('NFKD').replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 56) || 'scene';

/** A scene id from its name that no saved scene already has. */
export function sceneId(name: string, taken: readonly string[]): string {
  const base = slug(name);
  let id = base, n = 2;
  while (taken.includes(id)) id = `${base}-${n++}`;
  return id;
}

export interface View {
  siteId?: string; floor?: string; view: 'street' | 'plan' | 'list'; packId?: string;
  hidden: ReadonlySet<string>; states: ReadonlySet<string>; showSites: boolean;
}

/** What the Map is showing now, as a scene to save. Layers and states are sorted so the same view saves the same way. */
export function captureScene(name: string, taken: readonly string[], v: View): Scene {
  return {
    id: sceneId(name, taken), name: name.trim(), view: v.view, site_id: v.siteId ?? null, floor_id: v.floor ?? null, pack_id: v.packId ?? null,
    hidden_layers: [...v.hidden].sort(), states: [...v.states].sort() as Scene['states'], show_sites: v.showSites,
  };
}
