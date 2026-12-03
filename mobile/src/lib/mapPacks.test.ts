// SPDX-License-Identifier: Apache-2.0
import type { Asset } from './map';
import { assetPoints, bytesWord, downloadPack, packStyle } from './mapPacks';

const mockFiles = new Map<string, number>();
let mockSize = 100;
jest.mock('../device/files', () => {
  class Entry {
    uri: string;
    name: string;
    constructor(...parts: Array<string | Entry>) {
      this.uri = parts.map((p) => (typeof p === 'string' ? p : p.uri)).join('/');
      this.name = this.uri.split('/').pop()!;
    }
  }
  class Directory extends Entry {
    exists = true;
    create() {}
    list() { return [...mockFiles.keys()].map((u) => new File(u)); }
  }
  class File extends Entry {
    get exists() { return mockFiles.has(this.uri); }
    get size() { return mockFiles.get(this.uri) ?? 0; }
    delete() { mockFiles.delete(this.uri); }
    move(to: File) { mockFiles.set(to.uri, mockFiles.get(this.uri)!); mockFiles.delete(this.uri); }
    static downloadFileAsync = jest.fn(async (_u: string, to: File) => { mockFiles.set(to.uri, mockSize); return to; });
  }
  return { Directory, File, Paths: { document: 'doc' } };
});
const api = { mapPackRequest: (id: string) => ({ url: `https://hub/v1/map/packs/${id}/archive`, headers: { Authorization: 'Bearer t' } }) } as never;
const pack = { id: 'ny', region: 'New York', bytes: 100, sha256: 'a'.repeat(64), installed_at: '2026-12-01T00:00:00Z', source: 'catalogue' as const };

beforeEach(() => mockFiles.clear());

it('keeps a pack only when the downloaded size is exactly what the box listed', async () => {
  mockSize = 100;
  await downloadPack(api, pack);
  expect([...mockFiles.keys()]).toEqual(['doc/onemind-map-packs/ny.pmtiles']);
});

it('deletes a short download instead of drawing half a map', async () => {
  mockSize = 40;
  await expect(downloadPack(api, pack)).rejects.toThrow(/stopped early/);
  expect(mockFiles.size).toBe(0);
});

it('refuses a pack id that could leave the pack folder', async () => {
  await expect(downloadPack(api, { ...pack, id: '../x' })).rejects.toThrow(/unusable name/);
});

it('reads only the phone copy of a pack and credits OpenStreetMap', () => {
  const s = packStyle('ny') as unknown as { sources: { streets: { url: string; attribution: string } } };
  expect(s.sources.streets.url).toBe('pmtiles://doc/onemind-map-packs/ny.pmtiles');
  expect(s.sources.streets.attribution).toMatch(/OpenStreetMap/);
});

it('turns only positioned assets into points, carrying freshness', () => {
  const field = (position?: { lat: number; lon: number }) => ({ value: 1, time: new Date().toISOString(), quality: 'live' as const, revision: 1, position });
  const a = (id: string, position?: { lat: number; lon: number }): Asset => ({ key: `s.${id}`, id, cls: 's', fields: { t: field(position) } });
  const fc = assetPoints([a('air', { lat: 40, lon: -74 }), a('door')], Date.now());
  expect(fc.features).toHaveLength(1);
  expect(fc.features[0]!.geometry.coordinates).toEqual([-74, 40]);
  expect(fc.features[0]!.properties).toMatchObject({ key: 's.air', fresh: 'fresh' });
});

it('words sizes plainly', () => {
  expect([bytesWord(45e6), bytesWord(1.5e9), bytesWord(800)]).toEqual(['45 MB', '1.5 GB', '1 KB']);
});
