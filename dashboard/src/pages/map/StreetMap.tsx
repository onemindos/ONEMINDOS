// SPDX-License-Identifier: Apache-2.0
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { Map, Marker, NavigationControl, ScaleControl, addProtocol, setWorkerUrl } from 'maplibre-gl';
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
import { EtagMismatch, PMTiles, Protocol, TileType, type Source } from 'pmtiles';
import type { OneMind } from '@onemind/sdk';
import { styleForArchive } from './streetStyle';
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

export default function StreetMap({ sdk, packId, sha256, center, points, fallback, scrollZoom }: {
  sdk: OneMind;
  packId: string;
  sha256: string;
  center?: Coordinate;
  points: Point[];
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

    void archive.getHeader().then(async (header) => {
      if (header.tileType !== TileType.Mvt) throw new Error('The installed pack contains no vector tiles');
      // The pack's metadata says which layer names it uses (OpenMapTiles or Protomaps); an unknown schema shows the site plan.
      const style = await styleForArchive(archive, key);
      if (lifetime.signal.aborted) return;
      if (!style) throw new Error('The installed pack uses an unknown map schema');
      const { minLon, minLat, maxLon, maxLat } = header;
      const siteInPack = lon !== undefined && lat !== undefined && lon >= minLon && lon <= maxLon && lat >= minLat && lat <= maxLat;
      instance = new Map({
        container: element,
        style,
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
