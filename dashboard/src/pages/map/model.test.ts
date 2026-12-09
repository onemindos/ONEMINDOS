// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it } from 'vitest';
import type { MachineRecord, NodeRecord } from '../../api/types';
import { applyAssetEvent, gridStep, labelHasAge, labelOf, mapItems, shortAge, siteFrame, valueText, type AssetValue, type GeoSite } from './model';

const NOW = Date.parse('2026-11-28T12:00:00Z');
const ago = (s: number) => new Date(NOW - s * 1000).toISOString();
// A site 40 m across: local x is metres east, y metres north of the first anchor (cos 45° ≈ 0.7071).
const LAT = 45, LON = 10;
const at = (x: number, y: number) => ({ x, y, lat: LAT + y / 110_574, lon: LON + x / (111_320 * Math.cos((LAT * Math.PI) / 180)) });
const SITE: GeoSite = { id: 'home', name: 'Home', anchors: [at(0, 0), at(40, 0), at(0, 30)], floors: [{ id: 'ground', name: 'Ground' }], areas: [] };

const node = (id: string, role: 'hub' | 'node', lastSeen: string): NodeRecord => ({ node_id: id, hostname: id, role, last_seen: lastSeen, status: 'online', cpus: 4, mem_total_mb: 8192 } as NodeRecord);
const machine: MachineRecord = { name: 'lab-vm', node_id: 'hub', ram_mb: 2048, cpus: 2, disk_gb: 20, state: 'running', created_at: ago(9000), updated_at: ago(60) };
const value = (cls: string, id: string, field: string, dp: AssetValue['datapoint']): [string, AssetValue] => [`${cls}.${id}.${field}`, { asset_class: cls, asset_id: id, field, datapoint: dp }];

describe('siteFrame', () => {
  it('turns a WGS-84 position back into site metres (the inverse of core geo/sites.py project)', () => {
    const f = siteFrame(SITE.anchors)!;
    const p = at(12.5, 7.25);
    const local = f.toLocal(p.lat, p.lon);
    expect(local.x).toBeCloseTo(12.5, 1);
    expect(local.y).toBeCloseTo(7.25, 1);
  });

  it('places a site that crosses the 180° meridian in metres, not 360° apart', () => {
    const across = [{ x: 0, y: 0, lat: 0.001, lon: 179.9995 }, { x: 111, y: 0, lat: 0.001, lon: -179.9995 }, { x: 0, y: 111, lat: 0.002, lon: 179.9995 }];
    const f = siteFrame(across)!;
    const p = f.toLocal(0.0015, -179.99975);
    expect(p.x).toBeGreaterThan(70);
    expect(p.x).toBeLessThan(95);
    expect(p.y).toBeCloseTo(55.5, 0);
  });

  it('refuses anchors on one line, which cannot fix a plan to the earth', () => {
    expect(siteFrame([at(0, 0), at(10, 0), at(20, 0)])).toBeUndefined();
    expect(siteFrame([at(0, 0), at(10, 0)])).toBeUndefined();
  });
});

describe('asset events', () => {
  it('keeps the latest value per key and drops removed keys', () => {
    const m = new Map<string, AssetValue>();
    const subject = { asset_class: 'sensor', asset_id: 'vent', field: 'temp' };
    expect(applyAssetEvent(m, { type: 'asset.value', subject, data: { datapoint: { value: 1, unit: 'Cel', time: ago(1) } } })).toBe(true);
    applyAssetEvent(m, { type: 'asset.value', subject, data: { datapoint: { value: 2, unit: 'Cel', time: ago(0) } } });
    expect(m.get('sensor.vent.temp')?.datapoint.value).toBe(2);
    expect(applyAssetEvent(m, { type: 'node.status', subject })).toBe(false);
    applyAssetEvent(m, { type: 'asset.removed', subject, data: { revision: 3 } });
    expect(m.size).toBe(0);
  });
});

describe('mapItems', () => {
  const nodes = [node('hub', 'hub', ago(3)), node('garage-pi', 'node', ago(400))];
  const status = (n: NodeRecord) => (n.node_id === 'hub' ? 'online' as const : 'offline' as const);
  const assets = new Map([
    value('sensor', 'greenhouse-air', 'temp', { time: ago(8), value: 31.8, unit: 'Cel', quality: 'live', position: at(10, 5) }),
    value('door', 'front', 'state', { time: ago(40), value: 'locked', quality: 'live', pose: { frame: 'ground', x: 2, y: 3 } }),
    value('sensor', 'bed-3', 'soil', { time: ago(19 * 60), value: 22, unit: '%', quality: 'live', position: at(20, 20) }),
    value('camera', 'far-away', 'state', { time: ago(5), value: 'on', quality: 'live', position: { lat: 46, lon: 11 } }),
    value('sensor', 'what-if', 'temp', { time: ago(2), value: 20, unit: 'Cel', quality: 'simulated' }),
    value('machine', 'lab-vm', 'cpu', { time: ago(4), value: 12, unit: '%', quality: 'live' }),
  ]);
  const items = mapItems({ now: NOW, nodes, nodeStatus: status, hubNodeId: 'hub', machines: [machine], assets, site: SITE });
  const byKey = (k: string) => items.find((i) => i.key === k)!;

  it('lists the box, its nodes, the machines on them and every asset once', () => {
    expect(items.map((i) => i.key).sort()).toEqual(['camera:far-away', 'door:front', 'machine:lab-vm', 'node:garage-pi', 'node:hub', 'sensor:bed-3', 'sensor:greenhouse-air', 'sensor:what-if']);
    expect(byKey('node:hub')).toMatchObject({ box: true, state: 'live', unplaced: expect.stringMatching(/not reported a position/) });
    expect(byKey('node:garage-pi').state).toBe('offline');
  });

  it('gives a machine its node\'s freshness and folds in the machine\'s own asset values', () => {
    const m = byKey('machine:lab-vm');
    expect(m).toMatchObject({ kind: 'machine', state: 'live', value: 'running', node: 'hub', link: '/machines' });
    expect(m.fields.map((f) => f.field)).toContain('cpu');
    const orphan = mapItems({ now: NOW, nodes: [], nodeStatus: status, machines: [machine], assets: new Map() })[0];
    expect(orphan?.state).toBe('unknown');
  });

  it('places assets only from a pose in this site or a position its anchors can fix', () => {
    expect(byKey('sensor:greenhouse-air').place).toMatchObject({ frame: 'home' });
    expect(byKey('sensor:greenhouse-air').place!.x).toBeCloseTo(10, 0);
    expect(byKey('door:front').place).toEqual({ x: 2, y: 3, frame: 'ground' });
    expect(byKey('camera:far-away')).toMatchObject({ place: undefined, unplaced: 'Its position is outside this place.' });
    expect(byKey('sensor:what-if')).toMatchObject({ place: undefined, simulated: true });
    const noSite = mapItems({ now: NOW, nodes: [], nodeStatus: status, machines: [], assets });
    expect(noSite.every((i) => !i.place)).toBe(true);
  });

  it('uses reported street coordinates and converts calibrated node poses without inventing positions', () => {
    const positioned = mapItems({ now: NOW, nodes, nodeStatus: status, machines: [], site: SITE, assets: new Map([
      value('node', 'hub', 'location', { pose: { frame: 'ground', x: 5, y: 3 } }),
      value('sensor', 'unplaced', 'location', { position: { lat: 100, lon: 12 } }),
    ]) });
    const expected = at(5, 3);
    expect(positioned.find((i) => i.id === 'hub')?.coordinate).toEqual([
      expect.closeTo(expected.lon, 6), expect.closeTo(expected.lat, 6),
    ]);
    expect(positioned.find((i) => i.id === 'unplaced')?.coordinate).toBeUndefined();
    expect(positioned.find((i) => i.id === 'garage-pi')?.coordinate).toBeUndefined();
    expect(byKey('camera:far-away').coordinate).toEqual([11, 46]);
  });

  it('draws a surveyed asset position (PUT /v1/assets/{id}/position, core geo/positions.py) on its site', () => {
    // The exact shape the gateway writes into the asset-state bucket: a pose in the site's frame plus lat/lon.
    const p = at(12, 7);
    const placed = mapItems({ now: NOW, nodes: [], nodeStatus: status, machines: [], site: SITE, assets: new Map([
      value('device', 'Cart_1', 'state', {
        time: ago(3), quality: 'unknown', source: { kind: 'gateway', id: 'geo' },
        value: { age_s: 3, source: 'survey', area_id: null, floor_id: 'ground' },
        pose: { frame: 'home', x: 12, y: 7, z: 0 },
        position: { lat: p.lat, lon: p.lon, heading_deg: 45, accuracy_m: 0.5 },
      } as AssetValue['datapoint']),
    ]) });
    const cart = placed.find((i) => i.key === 'device:Cart_1')!;
    expect(cart.place).toEqual({ x: 12, y: 7, frame: 'home' });
    expect(cart.coordinate).toEqual([expect.closeTo(p.lon, 6), expect.closeTo(p.lat, 6)]);
    expect(cart.unplaced).toBeUndefined();
  });

  it('places only explicitly shared Find locations on the surveyed map', () => {
    const fix = at(10, 5);
    const devices = [
      { id: 'shared', label: 'Field phone', kind: 'phone' as const, last_seen_at: ago(6), current: false,
        location: { latitude: fix.lat, longitude: fix.lon, recorded_at: ago(160) }, location_enabled: true, ring_available: false },
      { id: 'private', label: 'Private phone', kind: 'phone' as const, last_seen_at: ago(1), current: false,
        location: null, location_enabled: false, ring_available: false },
    ];
    const placed = mapItems({ now: NOW, nodes: [], nodeStatus: status, machines: [], assets: new Map(), site: SITE, devices });
    expect(placed).toHaveLength(1);
    expect(placed[0]).toMatchObject({ key: 'find:shared', layer: 'find', age: 160, state: 'stale' });
    expect(placed[0]?.place?.x).toBeCloseTo(10, 1);
    expect(placed[0]?.place?.y).toBeCloseTo(5, 1);
  });

  it('names an integration device from its identity and keeps it marked simulated', () => {
    const rover = new Map([
      value('device', 'yard-rover-1', 'identity', { time: ago(3), value: { type: 'robot', name: 'Simulated rover', simulator: true }, quality: 'simulated' }),
      value('device', 'yard-rover-1', 'position', { time: ago(3), value: { speed_mps: 0 }, quality: 'simulated', position: { lat: 46, lon: 11 } }),
    ]);
    const [item] = mapItems({ now: NOW, nodes: [], nodeStatus: status, machines: [], assets: rover });
    expect(item).toMatchObject({ key: 'device:yard-rover-1', layer: 'device', name: 'Simulated rover', simulated: true, coordinate: [11, 46] });
    expect(item!.fields.map((f) => f.field)).toEqual(['type', 'position']);
    expect(item!.fields[0]).toMatchObject({ value: 'robot' });
  });

  it('ages asset values: fresh under 2 min, stale after, offline after 15 min', () => {
    expect(byKey('sensor:greenhouse-air').state).toBe('live');
    expect(byKey('door:front').state).toBe('live');
    expect(byKey('sensor:bed-3').state).toBe('offline');
    const stale = mapItems({ now: NOW, nodes: [], nodeStatus: status, machines: [], assets: new Map([value('sensor', 's', 'v', { time: ago(300), value: 1, unit: 'Cel', quality: 'live' })]) });
    expect(stale[0]?.state).toBe('stale');
    const flagged = mapItems({ now: NOW, nodes: [], nodeStatus: status, machines: [], assets: new Map([value('sensor', 's', 'v', { time: ago(1), value: 1, unit: 'Cel', quality: 'stale' })]) });
    expect(flagged[0]?.state).toBe('stale');
  });

  it('prints an age on every label that shows a value (the om.js lint)', () => {
    for (const it of items) expect(labelHasAge(labelOf(it)), labelOf(it)).toBe(true);
    expect(labelOf(byKey('sensor:greenhouse-air'))).toBe('greenhouse-air · 31.8 °C · 8 s');
    expect(labelOf(byKey('node:garage-pi'))).toBe('garage-pi · off 6 min');
    expect(labelHasAge('Vent · 15 %')).toBe(false);
    const stale = mapItems({ now: NOW, nodes: [], nodeStatus: status, machines: [], assets: new Map([value('door', 'back', 'state', { time: ago(300), value: 'open', quality: 'live' })]) });
    expect(labelOf(stale[0]!)).toBe('back · open · stale 5 min');
  });
});

describe('formatting', () => {
  it('writes ages and values in a few words', () => {
    expect([shortAge(2), shortAge(8), shortAge(180), shortAge(7200), shortAge(200_000), shortAge(null)]).toEqual(['now', '8 s', '3 min', '2 h', '2 d', 'no time']);
    expect(valueText({ value: 15, unit: '%' })).toBe('15 %');
    expect(valueText({ value: true })).toBe('on');
    expect(valueText({ value: { state: 'open' } })).toBe('open');
    expect(valueText({ value: { a: [1] } })).toBe('data');
    expect(gridStep(40)).toBe(5);
    expect(gridStep(400)).toBe(50);
  });
});

describe('integration devices on the map (J3)', () => {
  const base = { integration_id: 'sim-adapter', capabilities: [], updated_at: ago(5) };
  const drone = { ...base, id: 'drone-1', name: 'Loop drone', type: 'drone' as const, simulated: true, battery: 71, health: 'ok' as const,
    fix: { lat: at(10, 10).lat, lon: at(10, 10).lon, heading: 270, speed: 4.5, at: ago(5) },
    trail: [[at(0, 0).lat, at(0, 0).lon], [at(5, 5).lat, at(5, 5).lon], [at(10, 10).lat, at(10, 10).lon]] };
  const quiet = { ...base, id: 'cam-1', name: 'Gate camera', type: 'camera' as const, simulated: false, trail: [] };

  it('draws a device with a fix on the plan with its type, heading, trail and a simulator mark', () => {
    const items = mapItems({ now: NOW, nodes: [], nodeStatus: () => 'online', machines: [], assets: new Map(), site: SITE, integrationDevices: [drone] });
    const [it] = items;
    expect(it).toMatchObject({ key: 'device:drone-1', layer: 'device', deviceType: 'drone', heading: 270, simulated: true, state: 'live' });
    expect(it!.place!.x).toBeCloseTo(10, 0);
    expect(it!.trail).toHaveLength(3);
    expect(it!.trailPlan!.at(-1)!.y).toBeCloseTo(10, 0);
    expect(it!.value).toBe('heading 270°, 4.5 m/s');
    expect(labelHasAge(labelOf(it!))).toBe(true);
  });

  it('never invents a position: a device without a fix waits on the shelf as unknown', () => {
    const [it] = mapItems({ now: NOW, nodes: [], nodeStatus: () => 'online', machines: [], assets: new Map(), site: SITE, integrationDevices: [quiet] });
    expect(it).toMatchObject({ state: 'unknown', unplaced: 'It has not reported a position yet.' });
    expect(it!.place).toBeUndefined();
    expect(it!.coordinate).toBeUndefined();
  });

  it('ages a silent device to stale and an offline one to offline', () => {
    const old = { ...drone, fix: { ...drone.fix, at: ago(400) } };
    const items = mapItems({ now: NOW, nodes: [], nodeStatus: () => 'online', machines: [], assets: new Map(), site: SITE,
      integrationDevices: [old, { ...drone, id: 'drone-2', health: 'offline' as const }] });
    expect(items.map((i) => i.state)).toEqual(['stale', 'offline']);
  });
});

describe('the map twin', () => {
  const inputs = (over: Record<string, unknown> = {}) => ({
    now: NOW, nodes: [node('hub', 'hub', ago(5)), node('nuc-2', 'node', ago(5))], nodeStatus: (n: NodeRecord) => n.status, hubNodeId: 'hub',
    machines: [machine, { ...machine, name: 'edge-vm', node_id: 'nuc-2' }], assets: new Map<string, AssetValue>(), ...over,
  });
  const placedAt = (key: string, lat: number, lon: number) => ({ key, lat, lon, source: 'owner' as const, set_at: ago(3600) });
  const byKey = (items: ReturnType<typeof mapItems>, key: string) => items.find((i) => i.key === key)!;

  it('leaves the box, nodes and machines unplaced until someone says where they are', () => {
    const items = mapItems(inputs());
    for (const i of items) { expect(i.coordinate).toBeUndefined(); expect(i.placedBy).toBeUndefined(); }
    expect(byKey(items, 'node:hub').placeKey).toBe('box');
    expect(byKey(items, 'node:nuc-2').placeKey).toBe('node:nuc-2');
    expect(byKey(items, 'machine:lab-vm').placeKey).toBe('machine:lab-vm');
  });

  it('puts the box where the owner placed it, says so, and carries its machines with it', () => {
    const items = mapItems(inputs({ twin: [placedAt('box', LAT, LON)], site: SITE }));
    const box = byKey(items, 'node:hub');
    expect(box.coordinate).toEqual([LON, LAT]);
    expect(box.placedBy).toBe('owner');
    expect(box.place).toMatchObject({ frame: 'home' });
    expect(box.fields).toContainEqual(expect.objectContaining({ field: 'position', value: 'placed by you' }));
    const vm = byKey(items, 'machine:lab-vm');
    expect(vm.coordinate).toEqual([LON, LAT]);
    expect(vm.placedBy).toBe('host');
    expect(byKey(items, 'node:nuc-2').coordinate).toBeUndefined();
    expect(byKey(items, 'machine:edge-vm').coordinate).toBeUndefined();
  });

  it('prefers the receiver\'s fix over the owner\'s word for the box, and an own placement over the host\'s', () => {
    const items = mapItems(inputs({
      twin: [placedAt('box', LAT, LON), placedAt('machine:lab-vm', LAT + 0.01, LON + 0.01)], boxFix: { lat: LAT + 0.5, lon: LON + 0.5, at: ago(10) },
    }));
    expect(byKey(items, 'node:hub')).toMatchObject({ coordinate: [LON + 0.5, LAT + 0.5], placedBy: 'gnss' });
    expect(byKey(items, 'machine:lab-vm')).toMatchObject({ coordinate: [LON + 0.01, LAT + 0.01], placedBy: 'owner' });
  });

  it('never overrides a position the thing reported itself', () => {
    const assets = new Map([value('node', 'nuc-2', 'position', { time: ago(5), position: { lat: LAT + 0.2, lon: LON + 0.2 } })]);
    const items = mapItems(inputs({ assets, twin: [placedAt('node:nuc-2', LAT, LON)] }));
    const n = byKey(items, 'node:nuc-2');
    expect(n.coordinate).toEqual([LON + 0.2, LAT + 0.2]);
    expect(n.placedBy).toBeUndefined();
  });

  it('keeps a placement outside the drawn place on the shelf with the reason, not on the plan', () => {
    const items = mapItems(inputs({ twin: [placedAt('box', LAT + 5, LON)], site: SITE }));
    const box = byKey(items, 'node:hub');
    expect(box.place).toBeUndefined();
    expect(box.unplaced).toBe('Its position is outside this place.');
    expect(box.coordinate).toEqual([LON, LAT + 5]);
  });
});
