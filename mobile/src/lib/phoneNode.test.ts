// SPDX-License-Identifier: Apache-2.0
import { buildReport, parseSettings, askText, OFF, SENSORS, type Snapshot } from './phoneNode';

const snap: Snapshot = { batteryLevel: 0.814, charging: true, freeBytes: 10, totalBytes: 100, network: 'wifi',
  position: { latitude: 1.5, longitude: 2.5, accuracyMeters: 7.6, timestamp: 0 } };

it('is off until the person switches it on', () => {
  expect(parseSettings(null)).toEqual(OFF);
  expect(parseSettings('not json')).toEqual(OFF);
  expect(parseSettings('{"report":false,"sharePosition":true,"lends":["gps"]}')).toEqual(OFF);
});

it('keeps only known sensors and needs reporting for position', () => {
  expect(parseSettings('{"report":true,"sharePosition":true,"lends":["gps","bogus","camera"]}'))
    .toEqual({ report: true, sharePosition: true, lends: ['camera', 'gps'] });
  expect(SENSORS.map((x) => x.id)).toEqual(['camera', 'microphone', 'gps', 'notifications']);
});

it('sends a position only when shared, and rounds the battery', () => {
  const quiet = buildReport('Pixel', snap, { report: true, sharePosition: false, lends: [] });
  expect(quiet).not.toHaveProperty('latitude');
  expect(quiet).toMatchObject({ battery_pct: 81, share_position: false, charging: true, network: 'wifi' });
  const shared = buildReport('Pixel', snap, { report: true, sharePosition: true, lends: ['gps'] });
  expect(shared).toMatchObject({ latitude: 1.5, longitude: 2.5, accuracy_m: 8, lends: ['gps'], share_position: true });
  // switched on but no fix available: says it shares, sends no coordinates, invents none
  const none = buildReport('Pixel', { ...snap, position: undefined }, { report: true, sharePosition: true, lends: [] });
  expect(none).not.toHaveProperty('latitude');
});

it('reports unknowns as null and never more free than total', () => {
  const r = buildReport('', { ...snap, batteryLevel: -1, charging: null, freeBytes: 200, totalBytes: 100 }, OFF);
  expect(r).toMatchObject({ label: 'Phone', battery_pct: null, charging: null, storage_free_bytes: 200, storage_total_bytes: 200 });
});

it('words the approval with who asked and what it lends', () => {
  const t = askText({ id: 'psr_1', phone_id: 'p', sensor: 'camera', reason: 'see the front door', requested_by: 'agent:legacy',
    created_at: '', expires_at: '', state: 'pending' });
  expect(t.title).toContain('camera');
  expect(t.body).toContain('agent:legacy asks: see the front door');
  expect(t.body).toContain('nothing runs');
});
