// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it } from 'vitest';
import type { BoxPosition } from '../../api/client';
import { boxFix, captureScene, parseLatLon, sceneId } from './twin';

const pos = (over: Partial<BoxPosition>): BoxPosition => ({ present: true, receiver: '/dev/ttyACM0', fix: '3d', latitude: 40.7, longitude: -74, altitude_m: null, accuracy_m: 5, time: '2026-12-06T10:00:00Z', ...over } as BoxPosition);

describe('boxFix', () => {
  it('uses the receiver only when it has a fix and both numbers', () => {
    expect(boxFix(pos({}))).toEqual({ lat: 40.7, lon: -74, accuracyM: 5, at: '2026-12-06T10:00:00Z' });
    expect(boxFix(pos({ fix: 'none' }))).toBeUndefined();
    expect(boxFix(pos({ latitude: null }))).toBeUndefined();
    expect(boxFix(undefined)).toBeUndefined();
  });
});

describe('parseLatLon', () => {
  it('takes real degrees, a comma as the decimal point, and nothing else', () => {
    expect(parseLatLon('40,7128', ' -74.006 ')).toEqual({ lat: 40.7128, lon: -74.006 });
    expect(parseLatLon('91', '0')).toBeUndefined();
    expect(parseLatLon('0', '181')).toBeUndefined();
    expect(parseLatLon('', '1')).toBeUndefined();
    expect(parseLatLon('north', '1')).toBeUndefined();
    expect(parseLatLon('Infinity', '1')).toBeUndefined();
  });
});

describe('scenes', () => {
  it('makes an id from the name that no saved scene has', () => {
    expect(sceneId('Garage, live only!', [])).toBe('garage-live-only');
    expect(sceneId('Garage', ['garage', 'garage-2'])).toBe('garage-3');
    expect(sceneId('???', [])).toBe('scene');
  });
  it('captures the view as the box stores it, sorted', () => {
    expect(captureScene('  Shed ', [], { siteId: 'home', floor: undefined, view: 'plan', packId: undefined, hidden: new Set(['machine', 'find']), states: new Set(['stale', 'live']), showSites: false }))
      .toEqual({ id: 'shed', name: 'Shed', view: 'plan', site_id: 'home', floor_id: null, pack_id: null, hidden_layers: ['find', 'machine'], states: ['live', 'stale'], show_sites: false });
  });
});
