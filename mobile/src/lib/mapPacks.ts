// SPDX-License-Identifier: Apache-2.0
// G2 offline map areas: the box's own PMTiles packs (`GET /v1/map/packs`, Protomaps schema) are downloaded to the phone's
// private document folder and drawn by MapLibre Native from the local file. No third-party tile server is ever asked.
import type { StyleSpecification } from '@maplibre/maplibre-react-native';
import type { OneMindApi } from '../api/client';
import type { MapPack } from '../api/types';
import { Directory, File, Paths } from '../device/files';
import { freshness, positionOf, type Asset, type Freshness } from './map';

const dir = () => new Directory(Paths.document, 'onemind-map-packs');
const fileOf = (id: string) => new File(dir(), `${id}.pmtiles`);
const partOf = (id: string) => new File(dir(), `${id}.part`);
const SAFE_ID = /^[a-z0-9][a-z0-9-]{0,63}$/;

export const bytesWord = (n: number): string =>
  n >= 1e9 ? `${(n / 1e9).toFixed(1)} GB` : n >= 1e6 ? `${Math.round(n / 1e6)} MB` : `${Math.max(1, Math.round(n / 1e3))} KB`;

/** Pack ids kept on this phone, with their size on disk. */
export function localPacks(): Record<string, number> {
  const out: Record<string, number> = {};
  try {
    const d = dir();
    if (!d.exists) return out;
    for (const item of d.list()) {
      if (item instanceof File && item.name.endsWith('.pmtiles')) out[item.name.slice(0, -'.pmtiles'.length)] = item.size;
    }
  } catch {
    // An unreadable folder means no kept areas, not a broken Map tab.
  }
  return out;
}

/**
 * Stream one pack from the box into `<id>.part`, accept it only when its size is exactly what the box listed, then
 * rename it into place so a half download is never drawn. (The sha256 the box lists is not re-hashed on the phone:
 * a 1 GB file would not fit in memory; the box itself refuses a pack whose hash differs from the signed catalogue.)
 */
export async function downloadPack(api: OneMindApi, pack: MapPack): Promise<void> {
  if (!SAFE_ID.test(pack.id)) throw new Error('The box sent a map area with an unusable name.');
  dir().create({ idempotent: true, intermediates: true });
  const part = partOf(pack.id);
  if (part.exists) part.delete();
  const req = api.mapPackRequest(pack.id);
  const got = await File.downloadFileAsync(req.url, part, { headers: req.headers, idempotent: true });
  if (got.size !== pack.bytes) {
    if (part.exists) part.delete();
    throw new Error(`The download stopped early (${bytesWord(got.size)} of ${bytesWord(pack.bytes)}). Try again on a steady connection.`);
  }
  const final = fileOf(pack.id);
  if (final.exists) final.delete();
  part.move(final);
}

export function removePack(id: string): void {
  if (!SAFE_ID.test(id)) return;
  const f = fileOf(id);
  if (f.exists) f.delete();
}

/** A style that reads only the phone's own copy of a pack. Layers follow the dashboard's StreetMap (Protomaps source layers). */
export function packStyle(id: string): StyleSpecification {
  return {
    version: 8,
    sources: {
      streets: {
        type: 'vector',
        url: `pmtiles://${fileOf(id).uri}`,
        attribution: '© OpenStreetMap contributors · Protomaps',
      },
    },
    layers: [
      { id: 'ground', type: 'background', paint: { 'background-color': '#edf0e8' } },
      { id: 'water', type: 'fill', source: 'streets', 'source-layer': 'water', paint: { 'fill-color': '#a9c9da' } },
      { id: 'buildings', type: 'fill', source: 'streets', 'source-layer': 'buildings', paint: { 'fill-color': '#cdc6b6' } },
      {
        id: 'roads',
        type: 'line',
        source: 'streets',
        'source-layer': 'roads',
        layout: { 'line-cap': 'round' },
        paint: { 'line-color': '#8b7659', 'line-width': ['interpolate', ['linear'], ['zoom'], 0, 0.75, 16, 3] },
      },
    ],
  } as StyleSpecification;
}

/** The live layer: one point per asset that reports a position, carrying its freshness so the map can colour it. */
export function assetPoints(assets: Asset[], now: number) {
  const features = assets.flatMap((a) => {
    const p = positionOf(a);
    if (!p) return [];
    const f: Freshness = freshness(a, now);
    return [{ type: 'Feature' as const, id: a.key, properties: { key: a.key, name: a.id, fresh: f }, geometry: { type: 'Point' as const, coordinates: [p.lon, p.lat] } }];
  });
  return { type: 'FeatureCollection' as const, features };
}
