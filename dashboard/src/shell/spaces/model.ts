// SPDX-License-Identifier: Apache-2.0
import type { components } from '@onemind/sdk';
import { SCREENS } from '../../screens/registry';

// Earlier C2 kits stored app names where the workspace expected registered screen IDs.
const LEGACY_TAK_PANELS = new Map([['cloudtak', 'map'], ['tak-server', 'tak']]);

export const panelScreen = (id: string) => SCREENS.find(screen => screen.id === (LEGACY_TAK_PANELS.get(id) ?? id));

/** A Space tab stores only a screen ID, so it cannot open a route that needs parameters. */
export function standalonePanelScreen(id: string) {
  const screen = panelScreen(id);
  return screen?.path.includes(':') ? undefined : screen;
}

export type SpacesDocument = components['schemas']['SpacesDocument'];
export type Space = components['schemas']['Space'];
export type SpaceSlot = components['schemas']['SpaceSlot'];
export type SavedSpaceLayout = components['schemas']['SavedSpaceLayout'];
export type SpaceWindow = components['schemas']['SpaceWindow'];
export type Layout = Space['layout'];

export const SPACE_SHORTCUTS = '0123456789';
export const spaceCapacity = (doc: SpacesDocument) => doc.max_spaces ?? SPACE_SHORTCUTS.length;
export const MAX_TABS = 12;
export const MAX_SAVED_LAYOUTS = 9;
export const LAYOUTS: Record<Layout, { label: string; size: number; areas: string }> = {
  one: { label: 'One', size: 1, areas: '"a"' },
  two: { label: 'Two', size: 2, areas: '"a b"' },
  'main-side': { label: 'Main + side', size: 2, areas: '"a b"' },
  'main-two': { label: 'Main + two', size: 3, areas: '"a b" "a c"' },
  grid: { label: 'Grid', size: 4, areas: '"a b" "c d"' },
};
const BY_SIZE: Layout[] = ['one', 'one', 'two', 'main-two', 'grid'];
export const SPLIT_MIN = 0.25;
export const SPLIT_MAX = 0.78;
export const clampSplit = (value: number) => Math.min(SPLIT_MAX, Math.max(SPLIT_MIN, Math.round(value * 1000) / 1000));

export function isSpaceWindowPath(path: string): boolean {
  return path.length <= 512 && !/\s/.test(path) && /^\/[\w.~-]+(?:\/[\w.~-]+)*\/?$/.test(path)
    && !path.split('/').some(segment => segment === '.' || segment === '..')
    && !/^\/(?:api|actions?|auth|healthz|openapi\.json|v\d+)(?:\/|$)/i.test(path);
}

export function layoutSpace(space: Space, layout: Layout): Space | undefined {
  const size = LAYOUTS[layout].size;
  const slots = space.slots.slice(0, size);
  if (space.slots.length > size) {
    const last = slots[size - 1]!;
    const tabs = [...last.tabs, ...space.slots.slice(size).flatMap(slot => slot.tabs)];
    if (tabs.length > MAX_TABS) return undefined;
    slots[size - 1] = { ...last, tabs };
  }
  return { ...space, layout, slots, split: layout === space.layout ? space.split : layout.startsWith('main-') ? 0.66 : 0.5 };
}

export function addPanel(space: Space, tab: string, to?: number): Space | undefined {
  const slots = [...space.slots];
  if (to === undefined && slots.length < 4) {
    slots.push({ tabs: [tab], active_tab: 0 });
    const layout = slots.length <= LAYOUTS[space.layout].size ? space.layout : BY_SIZE[slots.length]!;
    return { ...space, slots, layout };
  }
  const index = to ?? slots.length - 1;
  const slot = slots[index];
  if (!slot || slot.tabs.length >= MAX_TABS) return undefined;
  slots[index] = { tabs: [...slot.tabs, tab], active_tab: slot.tabs.length };
  return { ...space, slots };
}

export function removePanelTab(space: Space, index: number): Space {
  const slot = space.slots[index]!;
  const tabs = slot.tabs.filter((_, i) => i !== slot.active_tab);
  const slots = [...space.slots];
  if (tabs.length) slots[index] = { tabs, active_tab: Math.max(0, slot.active_tab - 1) };
  else slots.splice(index, 1);
  return { ...space, slots };
}

export function editSpace(doc: SpacesDocument, space: Space): SpacesDocument {
  return { ...doc, spaces: doc.spaces.map(item => item.id === space.id ? space : item) };
}

export function selectSpace(doc: SpacesDocument, id: string): SpacesDocument {
  return doc.active_space_id === id || !doc.spaces.some(space => space.id === id)
    ? doc : { ...doc, active_space_id: id };
}

export function applySavedLayout(space: Space, saved: SavedSpaceLayout): Space {
  const { kind, layout, split, wallpaper, slots, display_id } = saved;
  return { ...space, kind, layout, split, wallpaper, slots, display_id, active_layout_id: saved.id };
}
