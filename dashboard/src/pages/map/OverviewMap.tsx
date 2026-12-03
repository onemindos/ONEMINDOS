// SPDX-License-Identifier: Apache-2.0
// The setup pane's real map: MapLibre GL over the offline pack this box serves (GET /v1/map/packs, the
// world overview when one is installed). The place the owner names flies the map there; the box, the first
// Space and a paired phone are pins on it. With no pack, or a pack that cannot be read, the drawn map
// passed in as the fallback stays, and the setup says it is a stand-in. Pins are plain DOM markers.
import { useEffect, useRef, useState } from 'react';
import { Map, Marker } from 'maplibre-gl';
import { PMTiles, TileType } from 'pmtiles';
import type { OneMind } from '@onemind/sdk';
import type { SetupBasemapProps } from '@onemind/ui';
import { nextArchiveKey, packSource, protocol, streetStyle } from './StreetMap';
import { localStyle } from './mapAssets';
import 'maplibre-gl/dist/maplibre-gl.css';

export interface PackRef { id: string; region: string; sha256: string }

/** The pack to draw: a world overview when one is installed, otherwise the first installed pack. */
export function pickPack<T extends PackRef>(packs: T[] | undefined): T | undefined {
  return packs?.find((p) => /world|overview/i.test(`${p.id} ${p.region}`)) ?? packs?.[0];
}

const OFFSETS: Record<string, [number, number]> = { box: [0, 0], space: [0, 0], phone: [26, -22] };

export default function OverviewMap({ sdk, pack, location, pins, reduced, fallback, onStatus }: SetupBasemapProps & { sdk: OneMind; pack: PackRef }) {
  const container = useRef<HTMLDivElement>(null);
  const [map, setMap] = useState<Map>();
  const [failed, setFailed] = useState(false);
  const bounds = useRef<[number, number, number, number] | undefined>(undefined);
  const maxZoom = useRef(6);

  useEffect(() => {
    const element = container.current;
    if (!element) return;
    const lifetime = new AbortController();
    const key = nextArchiveKey();
    const archive = new PMTiles(packSource(sdk, pack.id, pack.sha256, key, lifetime.signal));
    protocol.add(archive);
    let instance: Map | undefined;
    const fail = () => { if (!lifetime.signal.aborted) { setFailed(true); onStatus('stand-in'); } };
    void archive.getHeader().then((h) => {
      if (lifetime.signal.aborted) return;
      if (h.tileType !== TileType.Mvt) throw new Error('The installed pack contains no vector tiles');
      bounds.current = [h.minLon, h.minLat, h.maxLon, h.maxLat];
      maxZoom.current = h.maxZoom;
      instance = new Map({ container: element, style: localStyle(streetStyle(key), window.location.origin), bounds: bounds.current, fitBoundsOptions: { padding: 8 }, renderWorldCopies: false, interactive: false, attributionControl: { compact: true } });
      instance.once('load', () => { setMap(instance); onStatus('real'); });
      instance.on('error', fail);
    }).catch(fail);
    return () => { lifetime.abort(); instance?.remove(); protocol.tiles.delete(key); setMap(undefined); };
  }, [sdk, pack.id, pack.sha256, onStatus]);

  const lat = location?.lat;
  const lon = location?.lon;
  // The place flies the map there; with reduced motion it jumps. A place outside the pack stays at the overview.
  useEffect(() => {
    if (!map || lat === undefined || lon === undefined || !bounds.current) return;
    const [w, s, e, n] = bounds.current;
    if (lon < w || lon > e || lat < s || lat > n) return;
    const view = { center: [lon, lat] as [number, number], zoom: Math.min(11, maxZoom.current) };
    if (reduced) map.jumpTo(view); else map.flyTo({ ...view, duration: 1400, essential: false });
  }, [map, lat, lon, reduced]);

  const wanted = location ? pins.map((p) => p.kind + ':' + p.label).join('|') : '';
  useEffect(() => {
    if (!map || lat === undefined || lon === undefined) return;
    const markers = pins.map((p) => {
      const el = document.createElement('span');
      el.className = `oms-setup-pin oms-setup-pin-${p.kind}`;
      el.title = p.label;
      el.setAttribute('aria-hidden', 'true');
      return new Marker({ element: el, offset: OFFSETS[p.kind] ?? [0, 0] }).setLngLat([lon, lat]).addTo(map);
    });
    return () => markers.forEach((m) => m.remove());
    // eslint-disable-next-line react-hooks/exhaustive-deps -- pins are summarised by `wanted`
  }, [map, lat, lon, wanted]);

  return (
    <>
      <div className="oms-setup-map-canvas" role="img" aria-label="Offline world map" ref={container} hidden={failed} />
      {(!map || failed) && fallback}
    </>
  );
}
