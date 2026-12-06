// SPDX-License-Identifier: Apache-2.0
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { Map, Marker, type GeoJSONSource, NavigationControl, ScaleControl, addProtocol, setWorkerUrl, type LineLayerSpecification, type StyleSpecification } from 'maplibre-gl';
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
import { EtagMismatch, PMTiles, Protocol, TileType, type Source } from 'pmtiles';
import type { OneMind } from '@onemind/sdk';
import 'maplibre-gl/dist/maplibre-gl.css';
import { GLYPHS_PATH, SPRITE_PATH, localStyle, placeLabelLayer } from './mapAssets';

export type Coordinate = [lon: number, lat: number];
type Point = { id: string; coordinate: Coordinate; label: ReactNode };

export const protocol = new Protocol();
let nextSource = 0;
export const nextArchiveKey = () => `onemind-archive/${++nextSource}`;
setWorkerUrl(workerUrl);
addProtocol('pmtiles', protocol.tile);

export function packSource(sdk: OneMind, packId: string, sha256: string, key: string, lifetime: AbortSignal): Source {
  return {
    getKey: () => key,
    async getBytes(offset, length, signal, etag) {
      const auth = await sdk.authHeader();
      const response = await sdk.fetchImpl(`${sdk.baseUrl}/v1/map/packs/${encodeURIComponent(packId)}/archive`, {
        method: 'GET',
        headers: { ...auth, Range: `bytes=${offset}-${offset + length - 1}` },
        signal: signal ? AbortSignal.any([signal, lifetime]) : lifetime,
        cache: 'no-store',
        redirect: 'error',
      });
      const nextTag = response.headers.get('etag');
      if (response.status === 416 || (etag && nextTag !== etag)) {
        await response.body?.cancel();
        throw new EtagMismatch('The map archive changed while reading it');
      }
      // Fail closed if a proxy strips Range, or a pack is replaced before the index refreshes.
      if (response.status !== 206 || nextTag !== `"${sha256}"`) {
        await response.body?.cancel();
        throw new Error('The installed map archive is unavailable');
      }
      return { data: await response.arrayBuffer(), etag: nextTag };
    },
  };
}

export type TileSchema = 'protomaps' | 'openmaptiles';

/**
 * Which layer vocabulary a vector pack uses, read from its own metadata (`vector_layers`). A pack that does not
 * list its layers is drawn as Protomaps, as before. A pack that lists layers we have no style for is `undefined`:
 * the screen then keeps the site plan instead of drawing a near-blank map.
 */
export function tileSchemaOf(layerIds: readonly string[] | undefined): TileSchema | undefined {
  if (layerIds === undefined) return 'protomaps';
  const has = (...ids: string[]) => ids.some((id) => layerIds.includes(id));
  if (has('roads', 'buildings')) return 'protomaps';
  if (has('transportation', 'building')) return 'openmaptiles';
  return undefined;
}

/** The `vector_layers` ids of a PMTiles metadata document, or undefined when it lists none. */
export function vectorLayerIds(metadata: unknown): string[] | undefined {
  const layers = (metadata as { vector_layers?: unknown } | null)?.vector_layers;
  if (!Array.isArray(layers)) return undefined;
  return layers.flatMap((l) => (typeof (l as { id?: unknown })?.id === 'string' ? [(l as { id: string }).id] : []));
}

const OSM = '<a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a>';

export function streetStyle(key: string, schema: TileSchema = 'protomaps'): StyleSpecification {
  const road = (): LineLayerSpecification['paint'] => ({ 'line-color': '#8b7659', 'line-width': ['interpolate', ['linear'], ['zoom'], 0, 0.75, 16, 3] });
  if (schema === 'openmaptiles') {
    // The OpenMapTiles schema names its layers water, building and transportation. Its licence requires the credit.
    return {
      version: 8,
      glyphs: GLYPHS_PATH,
      sprite: SPRITE_PATH,
      sources: {
        streets: { type: 'vector', url: `pmtiles://${key}`, attribution: `<a href="https://openmaptiles.org/">© OpenMapTiles</a> ${OSM}` },
      },
      layers: [
        { id: 'ground', type: 'background', paint: { 'background-color': '#edf0e8' } },
        { id: 'water', type: 'fill', source: 'streets', 'source-layer': 'water', paint: { 'fill-color': '#a9c9da' } },
        { id: 'buildings', type: 'fill', source: 'streets', 'source-layer': 'building', paint: { 'fill-color': '#cdc6b6' } },
        { id: 'roads', type: 'line', source: 'streets', 'source-layer': 'transportation', layout: { 'line-cap': 'round' }, paint: road() },
        placeLabelLayer('streets', 'omt'),
      ],
    };
  }
  return {
    version: 8,
    glyphs: GLYPHS_PATH,
    sprite: SPRITE_PATH,
    sources: { streets: { type: 'vector', url: `pmtiles://${key}`, attribution: `${OSM} · Protomaps` } },
    layers: [
      { id: 'ground', type: 'background', paint: { 'background-color': '#edf0e8' } },
      { id: 'water', type: 'fill', source: 'streets', 'source-layer': 'water', paint: { 'fill-color': '#a9c9da' } },
      { id: 'buildings', type: 'fill', source: 'streets', 'source-layer': 'buildings', paint: { 'fill-color': '#cdc6b6' } },
      { id: 'roads', type: 'line', source: 'streets', 'source-layer': 'roads', layout: { 'line-cap': 'round' }, paint: road() },
      placeLabelLayer('streets', 'protomaps'),
    ],
  };
}

export default function StreetMap({ sdk, packId, sha256, center, points, trails = [], fallback, unavailable, scrollZoom }: {
  sdk: OneMind;
  packId: string;
  sha256: string;
  center?: Coordinate;
  points: Point[];
  /** Where a device has been, oldest first, each a line on the map. */
  trails?: { id: string; line: Coordinate[] }[];
  fallback: ReactNode;
  /** Shown instead of the map when its tiles cannot be read: an intentional card with the way to fix it. */
  unavailable?: ReactNode;
  scrollZoom: boolean;
}) {
  const container = useRef<HTMLDivElement>(null);
  const [map, setMap] = useState<Map>();
  const [failed, setFailed] = useState(false);
  const [lon, lat] = center ?? [];

  useEffect(() => {
    const element = container.current;
    if (!element) return;
    const lifetime = new AbortController();
    const key = nextArchiveKey();
    const archive = new PMTiles(packSource(sdk, packId, sha256, key, lifetime.signal));
    protocol.add(archive);
    let instance: Map | undefined;
    const unavailable = () => { if (!lifetime.signal.aborted) setFailed(true); };

    void Promise.all([archive.getHeader(), archive.getMetadata().catch(() => undefined)]).then(([header, metadata]) => {
      if (lifetime.signal.aborted) return;
      if (header.tileType !== TileType.Mvt) throw new Error('The installed pack contains no vector tiles');
      const schema = tileSchemaOf(vectorLayerIds(metadata));
      if (!schema) throw new Error('The installed pack uses a map layout this screen cannot draw');
      const { minLon, minLat, maxLon, maxLat } = header;
      const siteInPack = lon !== undefined && lat !== undefined && lon >= minLon && lon <= maxLon && lat >= minLat && lat <= maxLat;
      instance = new Map({
        container: element,
        style: localStyle(streetStyle(key, schema), window.location.origin),
        ...(siteInPack ? { center: [lon, lat], zoom: Math.min(15, header.maxZoom + 2) } : { bounds: [minLon, minLat, maxLon, maxLat], fitBoundsOptions: { padding: 20 } }),
        renderWorldCopies: false,
        scrollZoom,
      });
      instance.addControl(new NavigationControl(), 'top-right');
      instance.addControl(new ScaleControl(), 'bottom-left');
      instance.once('load', () => setMap(instance));
      instance.on('error', unavailable);
    }).catch(unavailable);

    return () => {
      lifetime.abort();
      instance?.remove();
      protocol.tiles.delete(key);
    };
  }, [sdk, packId, sha256, lon, lat, scrollZoom]);

  const trailData = JSON.stringify(trails);
  useEffect(() => {
    if (!map) return;
    const data = { type: 'FeatureCollection', features: (JSON.parse(trailData) as typeof trails).map((t) => ({
      type: 'Feature', properties: { id: t.id }, geometry: { type: 'LineString', coordinates: t.line } })) } as const;
    const source = map.getSource<GeoJSONSource>('device-trails');
    if (source) { source.setData(data as never); return; }
    map.addSource('device-trails', { type: 'geojson', data: data as never });
    map.addLayer({ id: 'device-trails', type: 'line', source: 'device-trails',
      paint: { 'line-color': '#2f6f9f', 'line-width': 3, 'line-dasharray': [2, 1] } });
  }, [map, trailData]);

  return (
    <>
      {failed && (unavailable ?? <p className="om-note" role="status">Offline street map unavailable. Showing the site plan.</p>)}
      <div className="dash-map-streets" role="region" aria-label="Offline street map" ref={container} hidden={failed} />
      {!map && !failed && <p className="om-note" role="status">Reading the offline map…</p>}
      {((!map && !failed) || (failed && !unavailable)) && fallback}
      {map && !failed && points.map((point) => <MapPoint key={point.id} map={map} point={point} />)}
    </>
  );
}

function MapPoint({ map, point }: { map: Map; point: Point }) {
  const [element] = useState(() => document.createElement('div'));
  const [lon, lat] = point.coordinate;
  useEffect(() => {
    const marker = new Marker({ element }).setLngLat([lon, lat]).addTo(map);
    return () => { marker.remove(); };
  }, [map, element, lon, lat]);
  return createPortal(point.label, element);
}
