// SPDX-License-Identifier: Apache-2.0
import {
  addPanel, applyKit, dropIndex, KITS, LAYOUTS, movePanel, removePanel, resizePanel, sizeAt, sizeOptions, type Space,
} from './model';

const base: Space = { id: 'daily', name: 'Daily', kind: 'panels', layout: 'two', split: 0.5, wallpaper: 'default', place_id: null, slots: [
  { tabs: ['health'], active_tab: 0 }, { tabs: ['approvals'], active_tab: 0 },
] };

it('reads each panel size from the layout and its position', () => {
  expect(sizeAt(base, 0)).toBe('1x1');
  expect(sizeAt({ ...base, layout: 'main-two' }, 0)).toBe('2x2');
  expect(sizeAt({ ...base, layout: 'main-side' }, 0)).toBe('2x1');
  expect(sizeAt({ ...base, layout: 'main-side' }, 1)).toBe('1x1');
});

it('offers only the sizes the box can store for that panel', () => {
  expect(sizeOptions(base, 0)).toEqual(['1x1', '2x1', '2x2']); // the first can lead, the second stays small
  expect(sizeOptions(base, 1)).toEqual(['1x1']);
  expect(sizeOptions({ ...base, slots: [base.slots[0]!] }, 0)).toEqual(['1x1', '2x1', '2x2']);
});

it('resizes by choosing a layout the box knows, and never drops a panel', () => {
  const wide = resizePanel(base, 0, '2x1')!;
  expect(wide.layout).toBe('main-side');
  expect(wide.slots).toEqual(base.slots);
  expect(resizePanel(base, 0, '2x2')!.layout).toBe('main-two');
  expect(resizePanel({ ...base, slots: [...base.slots, { tabs: ['inbox'], active_tab: 0 }, { tabs: ['apps'], active_tab: 0 }] }, 0, '2x2')).toBeUndefined();
  expect(resizePanel(base, 1, '2x1')).toBeUndefined();
  expect(resizePanel(base, 0, '1x1')).toBe(base);
  const one = resizePanel({ ...base, slots: [base.slots[0]!], layout: 'one' }, 0, '1x1')!;
  expect(LAYOUTS[one.layout].sizes[0]).toBe('1x1');
});

it('reorders panels and ignores moves outside the Space', () => {
  expect(movePanel(base, 0, 1).slots.map(s => s.tabs[0])).toEqual(['approvals', 'health']);
  expect(movePanel(base, 0, 5)).toBe(base);
  expect(movePanel(base, 0, 0)).toBe(base);
});

it('adds up to four panels, growing the layout, then refuses', () => {
  let s: Space | undefined = { ...base, layout: 'one', slots: [] };
  s = addPanel(s, 'health');
  expect(s?.layout).toBe('one');
  s = addPanel(s!, 'inbox');
  expect(s?.layout).toBe('two');
  s = addPanel(s!, 'nodes');
  expect(s?.layout).toBe('main-two');
  s = addPanel(s!, 'apps');
  expect(s?.layout).toBe('grid');
  expect(s?.slots).toHaveLength(4);
  expect(addPanel(s!, 'files')).toBeUndefined();
  expect(addPanel({ ...base, kind: 'desktop' }, 'files')).toBeUndefined();
});

it('removes a panel without touching the others', () => {
  expect(removePanel(base, 0).slots.map(s => s.tabs[0])).toEqual(['approvals']);
  expect(removePanel(base, 9)).toBe(base);
});

it('drops a dragged panel on the nearest one', () => {
  const rects = [0, 1, 2].map(i => ({ x: 0, y: i * 100, width: 300, height: 90 }));
  expect(dropIndex(rects, 0, 0, 10)).toBe(0);
  expect(dropIndex(rects, 0, 0, 120)).toBe(1);
  expect(dropIndex(rects, 0, 0, 400)).toBe(2);
  expect(dropIndex(rects, 2, 0, -190)).toBe(0);
  expect(dropIndex([], 0, 0, 0)).toBe(0);
});

it('applies a kit to the Space and keeps its name, id and place', () => {
  const kit = KITS.find(k => k.id === 'health')!;
  const next = applyKit({ ...base, place_id: 'barn' }, kit);
  expect([next.id, next.name, next.place_id]).toEqual(['daily', 'Daily', 'barn']);
  expect(next.layout).toBe('main-two');
  expect(next.slots.map(s => s.tabs)).toEqual(kit.panels);
  expect(applyKit({ ...base, kind: 'desktop' }, kit).kind).toBe('desktop');
});

it('every kit fits its own layout and uses names the box accepts', () => {
  for (const kit of KITS) {
    expect(kit.panels.length).toBeLessThanOrEqual(LAYOUTS[kit.layout].capacity);
    for (const tabs of kit.panels) for (const id of tabs) expect(id).toMatch(/^[a-z0-9][a-z0-9-]{0,63}$/);
    if (kit.wallpaper) expect(kit.wallpaper).toMatch(/^[a-z][a-z0-9-]{0,63}$/);
  }
});
