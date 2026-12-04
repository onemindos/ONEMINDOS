// SPDX-License-Identifier: Apache-2.0
import type { GeoSite } from '../api/types';
import { actionPlace, distanceM, insideSite, parseTag, resolveArrival, siteCircle, sitesAt, spaceForPlace, TAG_TTL_MS, tagText } from './arrival';

const anchor = (lat: number, lon: number) => ({ x: 0, y: 0, lat, lon });
// Three anchors about 60 m apart near the barn (0.0005 degrees of latitude is about 55 m).
const barn = { id: 'barn', name: 'Barn', anchors: [anchor(40, -75), anchor(40.0005, -75), anchor(40, -74.9994)], floors: [], areas: [], address: null } as unknown as GeoSite;
const house = { id: 'house', name: 'House', anchors: [anchor(41, -75), anchor(41.0005, -75), anchor(41, -74.9994)], floors: [], areas: [], address: null } as unknown as GeoSite;
const fix = (latitude: number, longitude: number, accuracyMeters = 10) => ({ latitude, longitude, accuracyMeters });
const now = 1_000_000_000;

it('reads only OneMind place tags', () => {
  expect(parseTag(tagText('barn'))).toBe('barn');
  expect(parseTag('  onemind://place/green-house_2 ')).toBe('green-house_2');
  for (const bad of ['https://example.com/place/barn', 'onemind://place/', 'onemind://place/Barn', 'onemind://place/a/b', 'onemind://join/abc', '']) expect(parseTag(bad)).toBeUndefined();
});

it('measures distance and builds a circle from the anchors', () => {
  expect(Math.round(distanceM({ lat: 40, lon: -75 }, { lat: 40.001, lon: -75 }))).toBe(111);
  const c = siteCircle(barn)!;
  expect(c.radiusM).toBeGreaterThanOrEqual(50);
  expect(c.radiusM).toBeLessThan(150);
  expect(siteCircle({ ...barn, anchors: [] })).toBeUndefined();
});

it('counts a fix as inside only when it is close and good enough', () => {
  const c = siteCircle(barn)!;
  expect(insideSite(barn, fix(c.lat, c.lon))).toBe(true);
  expect(insideSite(barn, fix(c.lat + 0.01, c.lon))).toBe(false); // about a kilometre away
  expect(insideSite(barn, fix(c.lat, c.lon, 5_000))).toBe(false); // a vague fix never arrives
  expect(sitesAt([barn, house], fix(c.lat, c.lon)).map((s) => s.id)).toEqual(['barn']);
});

it('prefers a scanned tag, then the fence, then the home network', () => {
  const base = { sites: [barn, house], now };
  expect(resolveArrival({ ...base, path: 'lan', fenced: 'house', tag: { siteId: 'barn', at: now - 1000 } })?.how).toBe('tag');
  expect(resolveArrival({ ...base, path: 'lan', fenced: 'house' })).toMatchObject({ how: 'geofence', site: { id: 'house' } });
  expect(resolveArrival({ sites: [barn], now, path: 'lan' })).toMatchObject({ how: 'network', site: { id: 'barn' } });
});

it('never guesses a place from the network when the box has several, or off the home network', () => {
  expect(resolveArrival({ sites: [barn, house], now, path: 'lan' })).toBeUndefined();
  expect(resolveArrival({ sites: [barn], now, path: 'mesh' })).toBeUndefined();
  expect(resolveArrival({ sites: [], now, path: 'lan' })).toBeUndefined();
});

it('lets a tag expire and ignores tags for places the box does not have', () => {
  expect(resolveArrival({ sites: [barn], now, tag: { siteId: 'barn', at: now - TAG_TTL_MS - 1 } })).toBeUndefined();
  expect(resolveArrival({ sites: [barn], now, tag: { siteId: 'ghost', at: now } })).toBeUndefined();
  expect(resolveArrival({ sites: [barn], now, fenced: 'ghost' })).toBeUndefined();
});

it('finds the place an action is about and the Space made for a place', () => {
  expect(actionPlace({ place_id: 'barn' })).toBe('barn');
  expect(actionPlace({ site_id: 'house' })).toBe('house');
  expect(actionPlace({ app_id: 'x' })).toBeUndefined();
  const spaces = [{ id: 'a', place_id: null }, { id: 'b', place_id: 'barn' }, { id: 'c', place_id: 'barn' }];
  expect(spaceForPlace(spaces, 'barn', 'c')?.id).toBe('c');
  expect(spaceForPlace(spaces, 'barn')?.id).toBe('b');
  expect(spaceForPlace(spaces, 'house')).toBeUndefined();
});
