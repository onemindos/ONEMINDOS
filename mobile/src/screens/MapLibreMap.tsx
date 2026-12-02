// SPDX-License-Identifier: Apache-2.0
// G2: MapLibre Native (MIT) drawing the phone's offline copy of the box's tiles, with the live asset layer on top.
// The shape rule of the Atlas design still holds: the colour is a second cue, the selected card carries the word.
import { Camera, GeoJSONSource, Layer, Map } from '@maplibre/maplibre-react-native';
import { useMemo } from 'react';
import { View } from 'react-native';
import { assetPoints, packStyle } from '../lib/mapPacks';
import { boundsOf, positionOf, type Asset } from '../lib/map';
import { radius, useTheme } from '../ui/theme';

export interface Me {
  lat: number;
  lon: number;
}

export function MapLibreMap({ packId, assets, now, onSelect, me }: { packId: string; assets: Asset[]; now: number; onSelect: (key: string) => void; me?: Me }) {
  const t = useTheme();
  const style = useMemo(() => packStyle(packId), [packId]);
  const points = useMemo(() => assetPoints(assets, now), [assets, now]);
  const mine = useMemo(() => ({ type: 'FeatureCollection' as const, features: me ? [{ type: 'Feature' as const, properties: {}, geometry: { type: 'Point' as const, coordinates: [me.lon, me.lat] } }] : [] }), [me]);
  const b = boundsOf([...assets.flatMap((a) => positionOf(a) ?? []), ...(me ? [me] : [])]);
  const view = b
    ? b.minLat === b.maxLat && b.minLon === b.maxLon
      ? { center: [b.minLon, b.minLat] as [number, number], zoom: 14 }
      : { bounds: [b.minLon, b.minLat, b.maxLon, b.maxLat] as [number, number, number, number], padding: { top: 40, right: 40, bottom: 40, left: 40 } }
    : { center: [0, 20] as [number, number], zoom: 1 };
  return (
    <View testID="map-native" style={{ height: 360, borderRadius: radius, overflow: 'hidden', borderWidth: 1, borderColor: t.border }} accessibilityLabel="Offline map of your places and devices">
      <Map mapStyle={style} style={{ flex: 1 }} logo={false}>
        <Camera initialViewState={view} />
        <GeoJSONSource id="assets" data={points} onPress={(e) => { const k = e.nativeEvent.features[0]?.properties?.key; if (typeof k === 'string') onSelect(k); }}>
          <Layer
            id="asset-dots"
            type="circle"
            paint={{
              'circle-radius': 9,
              'circle-stroke-width': 3,
              'circle-stroke-color': t.card,
              'circle-color': ['match', ['get', 'fresh'], 'fresh', t.ok, 'stale', t.warn, t.neutral],
            }}
          />
        </GeoJSONSource>
        <GeoJSONSource id="me" data={mine}>
          <Layer id="me-dot" type="circle" paint={{ 'circle-radius': 7, 'circle-color': t.accent, 'circle-stroke-width': 3, 'circle-stroke-color': t.card }} />
        </GeoJSONSource>
      </Map>
    </View>
  );
}
