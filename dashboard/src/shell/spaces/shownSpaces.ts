// SPDX-License-Identifier: Apache-2.0
// Which Spaces the menu lists. Overview, Home, System, Health and Apps came with every account, but each is a page or an
// app with a place of its own, so in the menu they are doubles of the Desktop. One that the person never touched is left out of the menu
// (it stays in the document); one they changed in any way is theirs and stays. The hub part is `default_spaces` in
// core/onemind_core/spaces.py: when it no longer hands these out, this file goes.
import type { IconName } from '@onemind/ui';
import { DESKTOP_ID } from './desktopFirst';
import type { Space, SpacesDocument } from './model';

type Start = Pick<Space, 'name' | 'kind' | 'layout' | 'wallpaper'> & { tabs: string[][] };
const start = (name: string, wallpaper: string, tabs: string[][] = [], kind: Space['kind'] = 'panels'): Start =>
  ({ name, wallpaper, tabs, kind, layout: tabs.length === 3 ? 'main-two' : 'one' });
/** As the hub hands them out, now and before; System differs by role. */
const BUILT_IN: Record<string, Start[]> = {
  overview: [start('Overview', 'dusk')],
  home: [start('Home', 'contour', [], 'desktop')],
  system: [
    start('System', 'nebula', [['control-hub', 'settings'], ['updates', 'backups', 'activity'], ['machines']]),
    start('System', 'nebula', [['activity', 'settings']]),
    start('System', 'nebula', [['activity', 'updates', 'backups']]),
  ],
  health: [start('Health', 'ripple', [['health']])],
  apps: [start('Apps', 'tide', [['apps']])],
};

/** True while the Space is just as it came. Which tab was looked at last is not a change. */
export function untouched(space: Space, pins: SpacesDocument['display_pins']): boolean {
  if (space.split !== 0.6 || space.place_id || space.display_id || space.active_layout_id || space.saved_layouts?.length) return false;
  if (Object.values(pins ?? {}).includes(space.id)) return false;
  const tabs = JSON.stringify(space.slots.map(slot => slot.tabs));
  return !!BUILT_IN[space.id]?.some(was => was.name === space.name && was.kind === space.kind && was.layout === space.layout
    && was.wallpaper === space.wallpaper && JSON.stringify(was.tabs) === tabs);
}

/** The Spaces in the menu, in order. The one that is open is always among them. A hub without the Desktop keeps its whole list. */
export function shownSpaces(doc: SpacesDocument): Space[] {
  if (!doc.spaces.some(space => space.id === DESKTOP_ID)) return doc.spaces;
  return doc.spaces.filter(space => space.id === doc.active_space_id || !untouched(space, doc.display_pins));
}

export const spaceIcon = (space: Space): IconName => space.place_id ? 'map' : space.kind === 'desktop' ? 'monitor' : 'apps';
