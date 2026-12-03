// SPDX-License-Identifier: Apache-2.0
// Map labels without a network (I3, MAP-2). The box serves the pinned Noto Sans glyphs and the sprites at /map-assets/
// (the image build fetches protomaps/basemaps-assets at a pinned commit, sha256-checked: os/rootfs/fetch-onemind.sh),
// so no map style ever points at a CDN. MapLibre needs absolute URLs for glyphs and sprites (its worker has no page
// to resolve them against), so styles carry the root-relative path and `localStyle` adds this origin.
import type { StyleSpecification, SymbolLayerSpecification } from 'maplibre-gl';

export const GLYPHS_PATH = '/map-assets/fonts/{fontstack}/{range}.pbf';
export const SPRITE_PATH = '/map-assets/sprites/v3/light';
/** The font stacks the pinned glyph set has (Noto Sans Regular, Medium, Italic). */
export const FONT_REGULAR = ['Noto Sans Regular'];
export const FONT_MEDIUM = ['Noto Sans Medium'];

export type Schema = 'protomaps' | 'omt';

/** Place names for a tile schema: Protomaps `places` (kind) or OpenMapTiles `place` (class). */
export function placeLabelLayer(source: string, schema: Schema): SymbolLayerSpecification {
  const layout: SymbolLayerSpecification['layout'] = {
    'text-field': ['get', 'name'], 'text-font': FONT_MEDIUM, 'text-max-width': 8,
    'text-size': ['interpolate', ['linear'], ['zoom'], 3, 11, 10, 14, 15, 17],
  };
  const paint = { 'text-color': '#33302b', 'text-halo-color': '#edf0e8', 'text-halo-width': 1.5 };
  return schema === 'omt'
    ? { id: 'place-labels', type: 'symbol', source, 'source-layer': 'place', minzoom: 3, layout, paint,
        filter: ['in', ['get', 'class'], ['literal', ['country', 'state', 'city', 'town', 'village', 'suburb']]] }
    : { id: 'place-labels', type: 'symbol', source, 'source-layer': 'places', minzoom: 3, layout, paint,
        filter: ['in', ['get', 'kind'], ['literal', ['country', 'region', 'locality', 'neighbourhood', 'macrohood']]] };
}

/** The style with `glyphs` and `sprite` made absolute for this box (a style from this app carries root-relative paths). */
export function localStyle(style: StyleSpecification, origin: string): StyleSpecification {
  const absolute = (path?: string) => (path?.startsWith('/') ? new URL(path, origin).toString().replace(/%7B/g, '{').replace(/%7D/g, '}') : path);
  return { ...style, glyphs: absolute(style.glyphs), sprite: typeof style.sprite === 'string' ? absolute(style.sprite) : style.sprite };
}

/** Every URL a style would make the browser fetch: glyphs, sprite, and each source's url or tiles. */
export function fetchedUrls(style: StyleSpecification): string[] {
  const urls: string[] = [];
  if (style.glyphs) urls.push(style.glyphs);
  if (typeof style.sprite === 'string') urls.push(style.sprite);
  else if (Array.isArray(style.sprite)) urls.push(...style.sprite.map((entry) => entry.url));
  for (const source of Object.values(style.sources)) {
    if ('url' in source && source.url) urls.push(source.url);
    if ('tiles' in source && source.tiles) urls.push(...source.tiles);
  }
  return urls;
}
