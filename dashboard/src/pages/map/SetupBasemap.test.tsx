// SPDX-License-Identifier: Apache-2.0
// The setup pane's real map: no tiles on the box keeps the drawn stand-in (and says so); a pack draws the
// MapLibre map and the owner's place flies it there. MapLibre and PMTiles are faked (no WebGL in jsdom);
// the pack list is a real gateway-shaped answer.
import { render, screen, waitFor } from '@testing-library/react';
import { expect, it, vi } from 'vitest';

const m = vi.hoisted(() => ({ flyTo: vi.fn(), jumpTo: vi.fn(), markers: [] as Array<{ lngLat?: number[]; removed: boolean; el?: HTMLElement }> }));
vi.mock('maplibre-gl', () => {
  class Map {
    handlers: Record<string, () => void> = {};
    constructor(public options: unknown) { queueMicrotask(() => this.handlers.load?.()); }
    once(e: string, f: () => void) { this.handlers[e] = f; }
    on() {}
    flyTo = m.flyTo;
    jumpTo = m.jumpTo;
    remove() {}
  }
  class Marker {
    rec: { lngLat?: number[]; removed: boolean; el?: HTMLElement } = { removed: false };
    constructor(o?: { element?: HTMLElement }) { this.rec.el = o?.element; m.markers.push(this.rec); }
    setLngLat(l: number[]) { this.rec.lngLat = l; return this; }
    addTo() { return this; }
    remove() { this.rec.removed = true; }
  }
  return { Map, Marker, NavigationControl: class {}, ScaleControl: class {}, addProtocol: vi.fn(), setWorkerUrl: vi.fn() };
});
vi.mock('maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url', () => ({ default: '/worker.js' }));
vi.mock('maplibre-gl/dist/maplibre-gl.css', () => ({}));
vi.mock('pmtiles', () => ({
  PMTiles: class { getHeader = async () => ({ tileType: 1, minLon: -180, minLat: -85, maxLon: 180, maxLat: 85, maxZoom: 6 }); },
  Protocol: class { tiles = new Map(); tile = vi.fn(); add = vi.fn(); },
  TileType: { Mvt: 1 },
  EtagMismatch: class extends Error {},
}));
const listed = vi.hoisted(() => ({ packs: [] as unknown[] }));
vi.mock('../../lib/gateway', () => ({ viaSdk: async (f: () => unknown) => f() }));

import { SetupBasemapHost } from './SetupBasemap';
import { pickPack } from './OverviewMap';

const sdk = { call: vi.fn(async () => ({ packs: listed.packs, free_bytes: 1 })) } as never;
const pack = (id: string, region: string) => ({ id, region, sha256: 'a'.repeat(64), bytes: 10 });

it('keeps the drawn stand-in and says so when the box has no map tiles', async () => {
  listed.packs = [];
  const onStatus = vi.fn();
  render(<SetupBasemapHost sdk={sdk} pins={[]} reduced={false} onStatus={onStatus} fallback={<p>Drawn map</p>} />);
  expect(screen.getByText('Drawn map')).toBeInTheDocument();
  await waitFor(() => expect(onStatus).toHaveBeenCalledWith('stand-in'));
  expect(screen.getByText('Drawn map')).toBeInTheDocument();
  expect(m.flyTo).not.toHaveBeenCalled();
});

it('draws the real map from the pack, flies to the named place, and pins the box there', async () => {
  listed.packs = [pack('regional', 'Rivera County'), pack('world', 'World overview')];
  const onStatus = vi.fn();
  const view = { sdk, pins: [{ id: 'box', kind: 'box' as const, label: 'hill-hub' }], reduced: false, onStatus, fallback: <p>Drawn map</p> };
  const { rerender } = render(<SetupBasemapHost {...view} />);
  await waitFor(() => expect(onStatus).toHaveBeenCalledWith('real'));
  await waitFor(() => expect(screen.queryByText('Drawn map')).toBeNull());
  expect(m.flyTo).not.toHaveBeenCalled();
  rerender(<SetupBasemapHost {...view} location={{ lat: 51.5, lon: -0.12 }} />);
  await waitFor(() => expect(m.flyTo).toHaveBeenCalledTimes(1));
  expect(m.flyTo.mock.calls[0]![0]).toMatchObject({ center: [-0.12, 51.5] });
  expect(m.markers.at(-1)!.lngLat).toEqual([-0.12, 51.5]);
  // Reduced motion jumps instead of flying.
  rerender(<SetupBasemapHost {...view} reduced location={{ lat: 48.85, lon: 2.35 }} />);
  await waitFor(() => expect(m.jumpTo).toHaveBeenCalledTimes(1));
  expect(m.flyTo).toHaveBeenCalledTimes(1);
});

it('prefers a world overview pack, otherwise the first installed one, otherwise none', () => {
  expect(pickPack([pack('a', 'Rivera'), pack('b', 'World overview')])?.id).toBe('b');
  expect(pickPack([pack('a', 'Rivera')])?.id).toBe('a');
  expect(pickPack([])).toBeUndefined();
});

it('draws the built-in world when the owner has no world pack of their own, and the owner\'s world when they do', () => {
  const builtin = { ...pack('world-overview', 'World overview (zoom 0-6)'), source: 'builtin' };
  expect(pickPack([pack('a', 'Rivera'), builtin])?.id).toBe('world-overview');
  expect(pickPack([pack('mine', 'My world'), pack('a', 'Rivera'), builtin])?.id).toBe('mine');
});

it('pins the phone where it shared its position, with its label in words, and at the box otherwise', async () => {
  listed.packs = [{ ...pack('world-overview', 'World overview (zoom 0-6)'), source: 'builtin' }];
  m.markers.length = 0;
  const onStatus = vi.fn();
  const box = { id: 'box', kind: 'box' as const, label: 'hill-hub' };
  const view = { sdk, reduced: true, onStatus, fallback: <p>Loading</p>, location: { lat: 51.5, lon: -0.12 } };
  const { rerender } = render(<SetupBasemapHost {...view} pins={[box, { id: 'phone', kind: 'phone', label: 'Your phone (shown at the box: it has not shared its position)' }]} />);
  await waitFor(() => expect(m.markers.some((k) => k.el?.dataset.pin === 'phone' && !k.removed)).toBe(true));
  const atBox = m.markers.find((k) => k.el?.dataset.pin === 'phone' && !k.removed)!;
  expect(atBox.lngLat).toEqual([-0.12, 51.5]);
  expect(atBox.el!.textContent).toBe('Your phone (shown at the box: it has not shared its position)');
  rerender(<SetupBasemapHost {...view} pins={[box, { id: 'phone', kind: 'phone', label: 'Your phone, where it said it is', at: { lat: 51.52, lon: -0.1 } }]} />);
  await waitFor(() => expect(m.markers.find((k) => k.el?.dataset.pin === 'phone' && !k.removed)?.lngLat).toEqual([-0.1, 51.52]));
  expect(m.markers.find((k) => k.el?.dataset.pin === 'box' && !k.removed)?.lngLat).toEqual([-0.12, 51.5]);
});
