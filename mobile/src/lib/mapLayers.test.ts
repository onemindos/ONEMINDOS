// SPDX-License-Identifier: Apache-2.0
import { emptyLayerNote, findHidden, findPins, isTak, pointsOf, positionFreshness, splitAssets, takPlaced } from './mapLayers';
import type { Asset } from './map';

const NOW = Date.parse('2026-12-02T12:00:00Z');
const at = (s: number) => new Date(NOW - s * 1000).toISOString();
const dev = (o: Record<string, unknown>) => ({ id: 'd1', label: 'Pixel', kind: 'phone', last_seen_at: null, current: false, location: null, location_enabled: true, ring_available: false, ...o });
const view = (devices: unknown[]) => ({ devices, current: null }) as never;
const asset = (cls: string, id: string, position?: { lat: number; lon: number }): Asset => ({
  key: `${cls}.${id}`, id, cls, fields: { position: { value: 1, time: at(5), quality: 'live', revision: 1, position } },
});

it('recognises TAK assets by class and nothing else', () => {
  expect(['tak', 'tak.unit', 'TAK-marker', 'tak_cot'].every((c) => isTak(asset(c, 'x')))).toBe(true);
  expect(['sensor', 'takeout', 'attack', 'stak'].some((c) => isTak(asset(c, 'x')))).toBe(false);
  const s = splitAssets([asset('sensor', 'a'), asset('tak.unit', 'b')]);
  expect(s.devices.map((a) => a.id)).toEqual(['a']);
  expect(s.tak.map((a) => a.id)).toEqual(['b']);
});

it('draws only devices that share a location and have a fix', () => {
  const v = view([
    dev({ id: 'a', label: 'Pixel', location: { latitude: 40, longitude: -74, recorded_at: at(10) } }),
    dev({ id: 'b', label: 'Tablet', location_enabled: false, location: { latitude: 1, longitude: 2, recorded_at: at(10) } }),
    dev({ id: 'c', label: 'Laptop' }),
  ]);
  const pins = findPins(v, NOW);
  expect(pins.map((p) => p.id)).toEqual(['a']);
  expect(pins[0]).toMatchObject({ lat: 40, lon: -74, fresh: 'fresh' });
  expect(findHidden(v)).toEqual([
    { id: 'b', label: 'Tablet', why: 'Location sharing is off on this device.' },
    { id: 'c', label: 'Laptop', why: 'No position reported yet.' },
  ]);
  expect(pointsOf(pins).features[0]).toMatchObject({ properties: { key: 'find.a', fresh: 'fresh' }, geometry: { coordinates: [-74, 40] } });
});

it('shows nothing, not sample pins, when Find has no answer', () => {
  expect(findPins(undefined, NOW)).toEqual([]);
  expect(findHidden(undefined)).toEqual([]);
});

it('ages a position into fresh, stale and offline', () => {
  expect(positionFreshness(at(5), NOW)).toBe('fresh');
  expect(positionFreshness(at(60), NOW)).toBe('stale');
  expect(positionFreshness(at(600), NOW)).toBe('offline');
  expect(positionFreshness('not a time', NOW)).toBe('offline');
});

it('counts TAK units that have a position', () => {
  expect(takPlaced([asset('tak', 'a', { lat: 1, lon: 2 }), asset('tak', 'b')])).toBe(1);
});

it('explains each empty layer in words', () => {
  const o = { feedOpen: true, findSupported: true, findFailed: false };
  expect(emptyLayerNote('tak', o)).toMatch(/not sending positions/);
  expect(emptyLayerNote('tak', { ...o, feedOpen: false })).toMatch(/Waiting for the box/);
  expect(emptyLayerNote('find', o)).toMatch(/sharing its location/);
  expect(emptyLayerNote('find', { ...o, findFailed: true })).toMatch(/could not be read/);
  expect(emptyLayerNote('find', { ...o, findSupported: false })).toMatch(/does not offer Find/);
});
