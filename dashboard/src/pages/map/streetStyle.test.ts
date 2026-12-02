// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it } from 'vitest';
import { OPENMAPTILES_ATTRIBUTION, detectSchema, layerIds, streetStyle, styleForArchive } from './streetStyle';

const omt = { vector_layers: [{ id: 'water' }, { id: 'transportation' }, { id: 'building' }, { id: 'place' }] };
const protomaps = { vector_layers: [{ id: 'earth' }, { id: 'water' }, { id: 'roads' }, { id: 'buildings' }, { id: 'places' }] };

const sourceLayers = (style: ReturnType<typeof streetStyle>) =>
  style.layers.flatMap((layer) => ('source-layer' in layer && layer['source-layer'] ? [layer['source-layer']] : []));

describe('street map schema', () => {
  it('reads layer ids and tolerates missing or malformed metadata', () => {
    expect(layerIds(omt)).toEqual(['water', 'transportation', 'building', 'place']);
    expect(layerIds(undefined)).toEqual([]);
    expect(layerIds({ vector_layers: 'x' })).toEqual([]);
    expect(layerIds({ vector_layers: [{ id: 3 }, null, { id: 'roads' }] })).toEqual(['roads']);
  });

  it('detects OpenMapTiles, Protomaps and unknown packs', () => {
    expect(detectSchema(layerIds(omt))).toBe('openmaptiles');
    expect(detectSchema(layerIds(protomaps))).toBe('protomaps');
    expect(detectSchema(['water', 'landuse'])).toBeUndefined();
    expect(detectSchema([])).toBeUndefined();
  });

  it('draws OpenMapTiles roads and buildings from the OpenMapTiles layer names with the required credit', async () => {
    const style = await styleForArchive({ getMetadata: async () => omt }, 'k/1');
    expect(style).toBeDefined();
    expect(sourceLayers(style!)).toEqual(['water', 'building', 'transportation']);
    expect(style!.sources.streets).toMatchObject({ url: 'pmtiles://k/1' });
    const attribution = (style!.sources.streets as { attribution: string }).attribution;
    expect(attribution).toBe(OPENMAPTILES_ATTRIBUTION);
    expect(attribution).toContain('© OpenMapTiles');
    expect(attribution).toContain('© OpenStreetMap contributors');
  });

  it('keeps the Protomaps layers and credit for Protomaps packs', async () => {
    const style = await styleForArchive({ getMetadata: async () => protomaps }, 'k/2');
    expect(sourceLayers(style!)).toEqual(['water', 'buildings', 'roads']);
    const attribution = (style!.sources.streets as { attribution: string }).attribution;
    expect(attribution).toContain('Protomaps');
    expect(attribution).not.toContain('OpenMapTiles');
  });

  it('returns no style for an unknown schema so the site plan is shown', async () => {
    expect(await styleForArchive({ getMetadata: async () => ({ vector_layers: [{ id: 'foo' }] }) }, 'k/3')).toBeUndefined();
    expect(await styleForArchive({ getMetadata: async () => ({}) }, 'k/4')).toBeUndefined();
  });
});
