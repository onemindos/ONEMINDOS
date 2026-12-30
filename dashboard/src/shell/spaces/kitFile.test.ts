// SPDX-License-Identifier: Apache-2.0
import { expect, it } from 'vitest';
import { decodeSpaceKit, encodeSpaceKit, MAX_SPACE_KIT_BYTES } from './kitFile';
import type { Space, SpaceWindow } from './model';

const windowAt = (path: string): SpaceWindow => ({
  path, rect: { x: 15, y: 20, width: 60, height: 70 }, minimised: false, maximised: true,
});

function fixture(): Space {
  return {
    id: 'greenhouse', name: 'Greenhouse', place_id: 'my-place', display_id: 'MyDisplay:DP-1',
    kind: 'panels', layout: 'main-side', split: 0.64, wallpaper: 'meadow',
    slots: [{ tabs: ['map', 'files'], active_tab: 1 }],
    active_layout_id: 'look',
    saved_layouts: [{
      id: 'look', name: 'Look', kind: 'desktop', layout: 'one', split: 0.5,
      wallpaper: 'dusk', slots: [{ tabs: ['market'], active_tab: 0 }], display_id: 'PrivateScreen:DP-2',
      windows: [windowAt('/market/private-selection?token=detail#other'), windowAt('/settings/permissions'),
        windowAt('/apps/private-app/records/local-data'), windowAt('/v1/actions/example')],
    }, {
      id: 'work', name: 'Work', kind: 'panels', layout: 'two', split: 0.55,
      wallpaper: 'contour', slots: [{ tabs: ['files', 'map'], active_tab: 0 }], display_id: null, windows: [],
    }],
  };
}

it('shares layout content while stripping local bindings and private window details', () => {
  const original = fixture();
  const raw = encodeSpaceKit(original);
  expect(raw).not.toMatch(/my-place|MyDisplay|PrivateScreen|private-selection|token=|private-app|\/v1\/actions/);
  expect(JSON.parse(raw)).toMatchObject({ format: 'onemind-space-kit', version: 1 });
  const kit = decodeSpaceKit(raw);
  expect(kit).toMatchObject({
    name: original.name, place_id: null, display_id: null, slots: original.slots,
    layout: original.layout, split: original.split, wallpaper: original.wallpaper,
  });
  expect(kit.id).not.toBe(original.id);
  expect(kit.active_layout_id).toBe(kit.saved_layouts?.[0]?.id);
  expect(kit.saved_layouts?.map(layout => layout.id)).not.toEqual(original.saved_layouts?.map(layout => layout.id));
  expect(kit.saved_layouts?.map(layout => layout.name)).toEqual(['Look', 'Work']);
  expect(kit.saved_layouts?.[0]).toMatchObject({
    kind: 'desktop', display_id: null, wallpaper: 'dusk', slots: [{ tabs: ['market'], active_tab: 0 }],
    windows: [windowAt('/market'), windowAt('/settings')],
  });
  expect(decodeSpaceKit(raw).id).not.toBe(kit.id);
});

it('uses defaults for an older kit without optional Space fields', () => {
  const space: Space = {
    id: 'blank', name: 'Blank', kind: 'desktop', layout: 'one', split: 0.5,
    wallpaper: 'contour', slots: [], place_id: null,
  };
  expect(decodeSpaceKit(JSON.stringify({ format: 'onemind-space-kit', version: 1, space }))).toMatchObject({
    saved_layouts: [], active_layout_id: null, display_id: null, place_id: null,
  });
});

it('rejects malformed kits before returning a Space document', () => {
  expect(() => decodeSpaceKit('')).toThrow(/valid JSON/);
  expect(() => decodeSpaceKit(' '.repeat(MAX_SPACE_KIT_BYTES + 1))).toThrow(/larger/);
  expect(() => decodeSpaceKit('{}')).toThrow(/supported/);
  const kit = () => JSON.parse(encodeSpaceKit(fixture()));
  const invalid = [
    { ...kit(), version: 2 },
    { ...kit(), space: { ...kit().space, layout: '__proto__' } },
    { ...kit(), space: { ...kit().space, id: 'blank\n' } },
    { ...kit(), space: { ...kit().space, wallpaper: 'meadow\n' } },
    { ...kit(), space: { ...kit().space, slots: [{ tabs: ['files\n'], active_tab: 0 }] } },

    { ...kit(), space: { ...kit().space, active_layout_id: 'missing' } },
    { ...kit(), space: { ...kit().space, slots: [{ tabs: ['files'], active_tab: 1 }] } },
    { ...kit(), space: { ...kit().space, saved_layouts: [kit().space.saved_layouts[0], kit().space.saved_layouts[0]] } },
  ];
  for (const value of invalid) expect(() => decodeSpaceKit(JSON.stringify(value))).toThrow();
  for (const path of ['//example.invalid', '/v1/actions', '/market/secret', '/files?foo=1', '/not-a-screen', '/files/%2e%2e']) {
    const value = kit();
    value.space.saved_layouts[0].windows[0].path = path;
    expect(() => decodeSpaceKit(JSON.stringify(value))).toThrow(/portable dashboard screen path/);
  }
  const value = kit();
  value.space.saved_layouts[0].windows[0].rect.width = 1;
  expect(() => decodeSpaceKit(JSON.stringify(value))).toThrow(/invalid position, size or state/);
});

it('holds eight windows for each saved layout, and refuses nine', () => {
  const kit = (count: number) => {
    const space = fixture();
    space.saved_layouts![0]!.windows = ['files', 'market', 'approvals', 'backups', 'network', 'storage', 'activity', 'updates', 'usage'].slice(0, count).map(id => windowAt(`/${id}`));
    return JSON.stringify({ format: 'onemind-space-kit', version: 1, space });
  };
  expect(decodeSpaceKit(kit(8)).saved_layouts![0]!.windows).toHaveLength(8);
  expect(() => decodeSpaceKit(kit(9))).toThrow('A saved layout can hold up to eight windows.');
});
