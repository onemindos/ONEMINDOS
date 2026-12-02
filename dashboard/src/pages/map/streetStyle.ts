// SPDX-License-Identifier: Apache-2.0
import type { ExpressionSpecification, LayerSpecification, StyleSpecification } from 'maplibre-gl';

/**
 * Which layer names a vector pack uses. A style only works with the schema it was written for:
 * Protomaps names its layers `roads` and `buildings`, OpenMapTiles names them `transportation` and `building`.
 */
export type TileSchema = 'protomaps' | 'openmaptiles';

/** The one thing we need from a PMTiles archive; satisfied by `PMTiles` from the `pmtiles` package. */
export type MetadataSource = { getMetadata(): Promise<unknown> };

const PROTOMAPS_ATTRIBUTION = '<a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a> · Protomaps';
// OpenMapTiles requires its credit to be visible next to the OSM credit (CC-BY 4.0 design, BSD-3 code).
export const OPENMAPTILES_ATTRIBUTION =
  '<a href="https://openmaptiles.org/">© OpenMapTiles</a> <a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a>';

export const ATTRIBUTION: Record<TileSchema, string> = { protomaps: PROTOMAPS_ATTRIBUTION, openmaptiles: OPENMAPTILES_ATTRIBUTION };

/** Reads the layer ids a pack declares in its PMTiles metadata (`vector_layers`, per the TileJSON 3 spec). */
export function layerIds(metadata: unknown): string[] {
  const layers = (metadata as { vector_layers?: unknown } | null | undefined)?.vector_layers;
  if (!Array.isArray(layers)) return [];
  return layers.flatMap((layer) => (typeof (layer as { id?: unknown })?.id === 'string' ? [(layer as { id: string }).id] : []));
}

/** Picks the schema from the layer ids, or `undefined` when the pack is neither (the caller shows the site plan). */
export function detectSchema(ids: readonly string[]): TileSchema | undefined {
  const has = (name: string) => ids.includes(name);
  if (has('transportation') || has('building')) return 'openmaptiles';
  if (has('roads') || has('buildings')) return 'protomaps';
  return undefined;
}

const GROUND = '#edf0e8';
const WATER = '#a9c9da';
const BUILDING = '#cdc6b6';
const ROAD = '#8b7659';
const roadWidth = (): ExpressionSpecification => ['interpolate', ['linear'], ['zoom'], 0, 0.75, 16, 3];

export function streetStyle(key: string, schema: TileSchema): StyleSpecification {
  const layers: LayerSpecification[] = schema === 'openmaptiles'
    ? [
      { id: 'ground', type: 'background', paint: { 'background-color': GROUND } },
      { id: 'water', type: 'fill', source: 'streets', 'source-layer': 'water', paint: { 'fill-color': WATER } },
      { id: 'buildings', type: 'fill', source: 'streets', 'source-layer': 'building', paint: { 'fill-color': BUILDING } },
      // Rail, ferry and pier lines are not roads: only draw the road classes.
      { id: 'roads', type: 'line', source: 'streets', 'source-layer': 'transportation', layout: { 'line-cap': 'round' },
        filter: ['!', ['in', ['get', 'class'], ['literal', ['rail', 'transit', 'ferry', 'aerialway']]]],
        paint: { 'line-color': ROAD, 'line-width': roadWidth() } },
    ]
    : [
      { id: 'ground', type: 'background', paint: { 'background-color': GROUND } },
      { id: 'water', type: 'fill', source: 'streets', 'source-layer': 'water', paint: { 'fill-color': WATER } },
      { id: 'buildings', type: 'fill', source: 'streets', 'source-layer': 'buildings', paint: { 'fill-color': BUILDING } },
      { id: 'roads', type: 'line', source: 'streets', 'source-layer': 'roads', layout: { 'line-cap': 'round' },
        paint: { 'line-color': ROAD, 'line-width': roadWidth() } },
    ];
  return {
    version: 8,
    sources: { streets: { type: 'vector', url: `pmtiles://${key}`, attribution: ATTRIBUTION[schema] } },
    layers,
  };
}

/** Reads the archive metadata and builds the matching style; `undefined` means "unknown schema, show the site plan". */
export async function styleForArchive(archive: MetadataSource, key: string): Promise<StyleSpecification | undefined> {
  const schema = detectSchema(layerIds(await archive.getMetadata()));
  return schema ? streetStyle(key, schema) : undefined;
}
