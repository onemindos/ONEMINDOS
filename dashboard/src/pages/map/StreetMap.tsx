// SPDX-License-Identifier: Apache-2.0
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { Map, Marker, type GeoJSONSource, NavigationControl, ScaleControl, addProtocol, setWorkerUrl, type StyleSpecification } from 'maplibre-gl';
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
import { EtagMismatch, PMTiles, Protocol, TileType, type Source } from 'pmtiles';
import type { OneMind } from '@onemind/sdk';
import 'maplibre-gl/dist/maplibre-gl.css';

export type Coordinate = [lon: number, lat: number];
type Point = { id: string; coordinate: Coordinate; label: ReactNode };

const protocol = new Protocol();
let nextSource = 0;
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

function streetStyle(key: string): StyleSpecification {
  return {
    version: 8,
    sources: {
      streets: {
        type: 'vector', url: `pmtiles://${key}`,
        attribution: '<a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a> · Protomaps',
      },
    },
    layers: [
      { id: 'ground', type: 'background', paint: { 'background-color': '#edf0e8' } },
      { id: 'water', type: 'fill', source: 'streets', 'source-layer': 'water', paint: { 'fill-color': '#a9c9da' } },
      { id: 'buildings', type: 'fill', source: 'streets', 'source-layer': 'buildings', paint: { 'fill-color': '#cdc6b6' } },
      { id: 'roads', type: 'line', source: 'streets', 'source-layer': 'roads', layout: { 'line-cap': 'round' },
        paint: { 'line-color': '#8b7659', 'line-width': ['interpolate', ['linear'], ['zoom'], 0, 0.75, 16, 3] } },
    ],
  };
}

export default function StreetMap({ sdk, packId, sha256, center, points, trails = [], fallback, scrollZoom }: {
  sdk: OneMind;
  packId: string;
  sha256: string;
  center?: Coordinate;
  points: Point[];
  /** Where a device has been, oldest first, each a line on the map. */
  trails?: { id: string; line: Coordinate[] }[];
  fallback: ReactNode;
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
    const key = `onemind-archive/${++nextSource}`;
    const archive = new PMTiles(packSource(sdk, packId, sha256, key, lifetime.signal));
    protocol.add(archive);
    let instance: Map | undefined;
    const unavailable = () => { if (!lifetime.signal.aborted) setFailed(true); };

    void archive.getHeader().then((header) => {
      if (lifetime.signal.aborted) return;
      if (header.tileType !== TileType.Mvt) throw new Error('The installed pack contains no vector tiles');
      const { minLon, minLat, maxLon, maxLat } = header;
      const siteInPack = lon !== undefined && lat !== undefined && lon >= minLon && lon <= maxLon && lat >= minLat && lat <= maxLat;
      instance = new Map({
        container: element,
        style: streetStyle(key),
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
      {failed && <p className="om-note" role="status">Offline street map unavailable. Showing the site plan.</p>}
      <div className="dash-map-streets" role="region" aria-label="Offline street map" ref={container} hidden={failed} />
      {!map && !failed && <p className="om-note" role="status">Reading the offline map…</p>}
      {(!map || failed) && fallback}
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
