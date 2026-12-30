// SPDX-License-Identifier: Apache-2.0
import { expect, it } from 'vitest';
import { shownSpaces } from './shownSpaces';
import type { Space, SpacesDocument } from './model';

const space = (id: string, name: string, wallpaper: string, tabs: string[][] = [], over: Partial<Space> = {}): Space => ({
  id, name, wallpaper, place_id: null, kind: 'panels', layout: tabs.length === 3 ? 'main-two' : 'one', split: 0.6, slots: tabs.map(list => ({ tabs: list, active_tab: 0 })),
  saved_layouts: [], active_layout_id: null, display_id: null, ...over,
});
const builtIn = [
  space('overview', 'Overview', 'dusk'), space('home', 'Home', 'contour', [], { kind: 'desktop' }), space('work', 'Work', 'signal', [['work', 'approvals']]),
  space('system', 'System', 'nebula', [['control-hub', 'settings'], ['updates', 'backups', 'activity'], ['machines']]),
  space('health', 'Health', 'ripple', [['health']]), space('apps', 'Apps', 'tide', [['apps']]),
];
const desktop = space('desktop', 'Desktop', 'default', [], { kind: 'desktop' });
const doc = (spaces: Space[], over: Partial<SpacesDocument> = {}): SpacesDocument => ({ version: 1, classic_desktop: false, active_space_id: 'desktop', display_pins: {}, spaces: [desktop, ...spaces], ...over });
const ids = (list: Space[]) => list.map(item => item.id);
const with_ = (id: string, over: Partial<Space>) => builtIn.map(item => item.id === id ? { ...item, ...over } : item);

it('lists Desktop, Work and the person’s own Spaces; the untouched built-in ones are pages with a place of their own', () => {
  expect(ids(shownSpaces(doc([...builtIn, space('mine', 'Garden', 'dawn')])))).toEqual(['desktop', 'work', 'mine']);
  const simpler = with_('system', { layout: 'one', slots: [{ tabs: ['activity', 'settings'], active_tab: 1 }] });
  expect(ids(shownSpaces(doc(simpler)))).toEqual(['desktop', 'work']);
});

it.each<[string, Partial<Space>]>([
  ['its name', { name: 'My health' }], ['its wallpaper', { wallpaper: 'dawn' }], ['a panel', { slots: [{ tabs: ['health', 'map'], active_tab: 0 }] }],
  ['the line between panels', { split: 0.5 }], ['a place', { place_id: 'shed' }], ['a display', { display_id: 'HDMI-A-1' }], ['its layout', { layout: 'two' }], ['its kind', { kind: 'desktop' }],
  ['a saved layout', { saved_layouts: [{ id: 'a', name: 'A', kind: 'panels', layout: 'one', split: 0.6, wallpaper: 'ripple', slots: [], windows: [], display_id: null }] }],
])('keeps a built-in Space when the person changed %s', (_, over) => {
  expect(ids(shownSpaces(doc(with_('health', over))))).toEqual(['desktop', 'work', 'health']);
});

it('keeps the one that is open, one on a display, and the whole list of a hub without the Desktop', () => {
  expect(ids(shownSpaces(doc(builtIn, { active_space_id: 'overview' })))).toEqual(['desktop', 'overview', 'work']);
  expect(ids(shownSpaces(doc(builtIn, { display_pins: { 'HDMI-A-1': 'system' } })))).toEqual(['desktop', 'work', 'system']);
  expect(ids(shownSpaces({ ...doc([]), active_space_id: 'overview', spaces: builtIn }))).toEqual(ids(builtIn));
});

it('changes nothing in the document', () => {
  const before = doc(builtIn);
  const copy = structuredClone(before);
  shownSpaces(before);
  expect(before).toEqual(copy);
});
