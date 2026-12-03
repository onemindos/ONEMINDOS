// SPDX-License-Identifier: Apache-2.0
import type { StyleSpecification } from 'maplibre-gl';
import { describe, expect, it, vi } from 'vitest';
import omtBright from './onemind-omt-bright.json';
import { FONT_MEDIUM, fetchedUrls, localStyle, placeLabelLayer } from './mapAssets';

vi.mock('maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url', () => ({ default: '' }));
vi.mock('maplibre-gl', () => ({ Map: class {}, Marker: class {}, NavigationControl: class {}, ScaleControl: class {}, addProtocol: () => undefined, setWorkerUrl: () => undefined }));
vi.mock('maplibre-gl/dist/maplibre-gl.css', () => ({}));

const origin = 'https://box.example';
const fonts = new Set(['Noto Sans Regular', 'Noto Sans Medium', 'Noto Sans Italic']);
const local = (url: string) => url.startsWith('/map-assets/') || url.startsWith('pmtiles://') || url.startsWith(`${origin}/map-assets/`);

describe('the street map style', () => {
  it('fetches nothing from outside the box and labels places in the pinned Noto fonts', async () => {
    const { streetStyle } = await import('./StreetMap');
    const style = localStyle(streetStyle('onemind-archive/1'), origin);
    const urls = fetchedUrls(style);
    expect(urls).toEqual([`${origin}/map-assets/fonts/{fontstack}/{range}.pbf`, `${origin}/map-assets/sprites/v3/light`, 'pmtiles://onemind-archive/1']);
    expect(urls.every(local)).toBe(true);
    const labels = style.layers.find((layer) => layer.id === 'place-labels');
    expect(labels).toMatchObject({ type: 'symbol', 'source-layer': 'places' });
    expect(JSON.stringify(style)).not.toMatch(/https?:\/\/(?!box\.example|www\.openstreetmap\.org)/);
  });
});

describe('place labels', () => {
  it.each([['protomaps', 'places', 'kind'], ['omt', 'place', 'class']] as const)('reads %s names from %s', (schema, layer, property) => {
    const label = placeLabelLayer('streets', schema);
    expect(label).toMatchObject({ type: 'symbol', source: 'streets', 'source-layer': layer });
    expect(JSON.stringify(label.filter)).toContain(`"${property}"`);
    expect(label.layout?.['text-field']).toEqual(['get', 'name']);
    expect((label.layout?.['text-font'] as string[]).every((font) => fonts.has(font))).toBe(true);
  });
  it('keeps root-relative paths for other hosts untouched', () => {
    const style: StyleSpecification = { version: 8, sources: {}, layers: [], glyphs: 'https://elsewhere.test/{fontstack}/{range}.pbf' };
    expect(localStyle(style, origin).glyphs).toBe(style.glyphs);
    expect(FONT_MEDIUM).toEqual(['Noto Sans Medium']);
  });
});

describe('onemind-omt-bright.json', () => {
  const style = omtBright as unknown as StyleSpecification;
  it('is served locally: no remote glyphs, sprite or tile URLs', () => {
    expect(fetchedUrls(style)).toEqual(['/map-assets/fonts/{fontstack}/{range}.pbf', '/map-assets/sprites/v3/light', 'pmtiles://PACK']);
    expect(fetchedUrls(style).every(local)).toBe(true);
    const text = JSON.stringify(style);
    expect(text).not.toContain('maptiler');
    expect([...text.matchAll(/https?:\/\/[^"\\]+/g)].map((m) => m[0])).toEqual(['https://openmaptiles.org/', 'https://www.openstreetmap.org/copyright']);
  });
  it('uses only the fonts in the pinned glyph set and credits OpenMapTiles and OpenStreetMap', () => {
    const used = new Set(style.layers.flatMap((layer) => (layer.type === 'symbol' ? (layer.layout?.['text-font'] as string[] | undefined) ?? [] : [])));
    expect(used.size).toBeGreaterThan(0);
    for (const font of used) expect(fonts.has(font)).toBe(true);
    const source = style.sources.openmaptiles as { attribution?: string };
    expect(source.attribution).toContain('© OpenMapTiles');
    expect(source.attribution).toContain('© OpenStreetMap contributors');
  });
});
