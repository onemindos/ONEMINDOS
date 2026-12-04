// SPDX-License-Identifier: Apache-2.0
// Spaces editing on the phone (G1j), as pure functions over the box's `SpacesDocument`.
//
// The box stores a Space as a layout name plus up to four panels (slots); it has no per-panel size field.
// The phone's two-column grid therefore reads each panel's size from the layout and the panel's position:
// a size change picks the layout that gives that panel that size, and nothing the box does not know is saved.
import type { SpacesDocument } from '@onemind/sdk';

export type Space = SpacesDocument['spaces'][number];
export type Slot = Space['slots'][number];
export type Layout = Space['layout'];
/** Columns by rows on the phone's two-column grid. */
export type PanelSize = '1x1' | '2x1' | '2x2';

export const MAX_PANELS = 4;
export const SIZE_LABEL: Record<PanelSize, string> = { '1x1': '1×1', '2x1': '2×1', '2x2': '2×2' };
const SIZE_ORDER: PanelSize[] = ['1x1', '2x1', '2x2'];

export const LAYOUTS: Record<Layout, { capacity: number; sizes: PanelSize[] }> = {
  one: { capacity: 1, sizes: ['2x2'] },
  two: { capacity: 2, sizes: ['1x1', '1x1'] },
  'main-side': { capacity: 2, sizes: ['2x1', '1x1'] },
  'main-two': { capacity: 3, sizes: ['2x2', '1x1', '1x1'] },
  grid: { capacity: 4, sizes: ['1x1', '1x1', '1x1', '1x1'] },
};
/** The smallest layout that holds this many panels (the dashboard's choice too). */
const BY_COUNT: Layout[] = ['one', 'one', 'two', 'main-two', 'grid'];

export const sizeAt = (space: Space, index: number): PanelSize => LAYOUTS[space.layout].sizes[index] ?? '1x1';

/** Layouts that hold the panels and give panel `index` the size `size`, smallest capacity first. */
function layoutsGiving(space: Space, index: number, size: PanelSize): Layout[] {
  return (Object.keys(LAYOUTS) as Layout[])
    .filter(id => LAYOUTS[id].capacity >= space.slots.length && LAYOUTS[id].sizes[index] === size)
    .sort((a, b) => LAYOUTS[a].capacity - LAYOUTS[b].capacity);
}

/** Sizes this panel can take without dropping or merging another panel. */
export function sizeOptions(space: Space, index: number): PanelSize[] {
  const have = new Set((Object.keys(LAYOUTS) as Layout[])
    .filter(id => LAYOUTS[id].capacity >= space.slots.length && LAYOUTS[id].sizes[index])
    .map(id => LAYOUTS[id].sizes[index]!));
  return SIZE_ORDER.filter(size => have.has(size));
}

export function resizePanel(space: Space, index: number, size: PanelSize): Space | undefined {
  if (!space.slots[index]) return undefined;
  if (sizeAt(space, index) === size) return space;
  const [layout] = layoutsGiving(space, index, size);
  if (!layout) return undefined;
  return { ...space, layout, split: layout.startsWith('main-') ? 0.66 : 0.5 };
}

export function movePanel(space: Space, from: number, to: number): Space {
  if (from === to || !space.slots[from] || to < 0 || to >= space.slots.length) return space;
  const slots = [...space.slots];
  const [moved] = slots.splice(from, 1);
  slots.splice(to, 0, moved!);
  return { ...space, slots };
}

export function addPanel(space: Space, panel: string): Space | undefined {
  if (space.kind !== 'panels' || space.slots.length >= MAX_PANELS) return undefined;
  const slots = [...space.slots, { tabs: [panel], active_tab: 0 }];
  const layout = slots.length <= LAYOUTS[space.layout].capacity ? space.layout : BY_COUNT[slots.length]!;
  return { ...space, slots, layout, split: layout === space.layout ? space.split : layout.startsWith('main-') ? 0.66 : 0.5 };
}

export function removePanel(space: Space, index: number): Space {
  if (!space.slots[index]) return space;
  return { ...space, slots: space.slots.filter((_, i) => i !== index) };
}

/** Where a dragged panel lands: the panel whose centre is nearest to the dragged panel's centre. */
export interface Rect { x: number; y: number; width: number; height: number }
export function dropIndex(rects: Rect[], from: number, dx: number, dy: number): number {
  const start = rects[from];
  if (!start) return from;
  const cx = start.x + start.width / 2 + dx;
  const cy = start.y + start.height / 2 + dy;
  let best = from;
  let bestDistance = Infinity;
  rects.forEach((r, i) => {
    const d = (r.x + r.width / 2 - cx) ** 2 + (r.y + r.height / 2 - cy) ** 2;
    if (d < bestDistance) { best = i; bestDistance = d; }
  });
  return best;
}

export function replaceSpace(doc: SpacesDocument, next: Space): SpacesDocument {
  return { ...doc, spaces: doc.spaces.map(space => (space.id === next.id ? next : space)) };
}

/** Panels the phone can show as live cards, with the name the person sees. */
export const PHONE_PANELS: ReadonlyArray<{ id: string; label: string; note: string }> = [
  { id: 'health', label: 'Health', note: 'How your box is doing' },
  { id: 'approvals', label: 'Approvals', note: 'Requests waiting for you' },
  { id: 'inbox', label: 'Inbox', note: 'Unread notices and open alerts' },
  { id: 'nodes', label: 'Nodes', note: 'Machines and whether they are online' },
  { id: 'apps', label: 'Apps', note: 'What your box is running' },
  { id: 'map', label: 'Map', note: 'Your sites' },
  { id: 'backups', label: 'Backups', note: 'Last backup and its health' },
  { id: 'files', label: 'Files', note: 'Places your box keeps files' },
  { id: 'updates', label: 'OS updates', note: 'Updates waiting on your machines' },
  { id: 'activity', label: 'Activity', note: 'Recent requests' },
];

export const panelLabel = (id: string): string =>
  ({ ...Object.fromEntries(PHONE_PANELS.map(p => [p.id, p.label])), home: 'Home', work: 'Work' } as Record<string, string>)[id]
  ?? id.replaceAll('-', ' ');

/** Kits: ready-made panel sets to apply to the Space you are editing. The same starter sets as the dashboard's. */
export interface Kit { id: string; name: string; description: string; layout: Layout; wallpaper?: string; panels: string[][] }
export const KITS: ReadonlyArray<Kit> = [
  { id: 'health', name: 'Health', description: 'Health, activity, updates and approvals', layout: 'main-two', wallpaper: 'lattice', panels: [['health'], ['activity'], ['updates', 'approvals']] },
  { id: 'daily', name: 'Daily check', description: 'Approvals, inbox, health and apps', layout: 'grid', panels: [['approvals'], ['inbox'], ['health'], ['apps']] },
  { id: 'greenhouse', name: 'Greenhouse', description: 'Cameras, machines, agents and projects', layout: 'grid', wallpaper: 'harvest', panels: [['cameras'], ['nodes'], ['agents', 'notes'], ['projects']] },
  { id: 'family', name: 'Family', description: 'Calendar, notes and rooms', layout: 'main-side', wallpaper: 'dawn', panels: [['calendar'], ['notes', 'rooms']] },
  { id: 'desk', name: 'Desk work', description: 'Notes, files and browser', layout: 'two', panels: [['notes'], ['files', 'browser']] },
  { id: 'blank', name: 'Blank', description: 'Start with an empty Space', layout: 'one', panels: [] },
];

/** Replace the Space's panels with the kit's. Name, place and display stay the person's own. */
export function applyKit(space: Space, kit: Kit): Space {
  if (space.kind !== 'panels') return space;
  return {
    ...space, layout: kit.layout, split: kit.layout.startsWith('main-') ? 0.66 : 0.5,
    wallpaper: kit.wallpaper ?? space.wallpaper,
    slots: kit.panels.map(tabs => ({ tabs, active_tab: 0 })),
  };
}

export const sameSpace = (a: Space, b: Space) => JSON.stringify(a) === JSON.stringify(b);
