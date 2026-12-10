// SPDX-License-Identifier: Apache-2.0
// The built-in Space kits. First-run setup offers the kits it can open in full.
import { uuid4 } from '@onemind/sdk';
import { showsNav, type View } from '../roles';
import type { Layout, Space } from './model';
import { browserTab } from './workBrowsers';
import { resolvePanel, type PanelAccess } from './panelResolver';

export type Kit = {
  name: string;
  description: string;
  layout?: Layout;
  wallpaper?: string;
  panels?: string[][];
  kind?: Space['kind'];
};

export const SPACE_KITS: Kit[] = [
  { name: 'C2 operations', description: 'Map, TAK, machines and cameras', layout: 'main-two', wallpaper: 'signal', panels: [['map'], ['tak', 'machines'], ['cameras', 'approvals', 'agents']] },
  { name: 'Home panels', description: 'Devices, approvals and the OneMind briefing', layout: 'main-two',
    panels: [['devices'], ['approvals'], ['overview', 'legacy']] },
  { name: 'Greenhouse', description: 'Cameras, machines, agents and projects', layout: 'grid', wallpaper: 'harvest', panels: [['cameras'], ['machines'], ['agents', 'notes'], ['projects']] },
  { name: 'Warehouse', description: 'Cameras, machines and projects', layout: 'main-two', wallpaper: 'lattice', panels: [['cameras'], ['machines'], ['projects', 'agents']] },
  { name: 'Property management', description: 'Projects, calendar, files and notes', layout: 'two', wallpaper: 'lattice', panels: [['projects', 'calendar'], ['files', 'notes']] },
  { name: 'Family', description: 'Shared calendar, photos and rooms', layout: 'main-side', wallpaper: 'dawn', panels: [['family-calendar'], ['family-photos', 'rooms']] },
  { name: 'Family evening', description: 'Shared photos alongside room status and the calendar', layout: 'main-two', wallpaper: 'dusk', panels: [['family-photos'], ['rooms'], ['family-calendar']] },
  { name: 'Wellness', description: 'Wellness and notes', layout: 'two', wallpaper: 'harvest', panels: [['wellness'], ['notes']] },
  { name: 'Health', description: 'Health, activity, updates and approvals', layout: 'main-two', wallpaper: 'lattice', panels: [['health'], ['activity'], ['updates', 'approvals']] },
  { name: 'NATS Fabric', description: 'Live event stream', wallpaper: 'signal', panels: [['fabric']] },
<<<<<<< HEAD
  { name: 'Desk work', description: 'Notes, Work and Files', layout: 'two', panels: [['notes', 'work'], ['files']] },
  { name: 'Spirit', description: 'Clock and private Notes for reflection', layout: 'two', panels: [['clock'], ['notes']] },
=======
  { name: 'Desk work', description: 'Notes, files and browser', layout: 'two', panels: [['notes'], ['files', 'browser']] },
  { name: 'Forge', description: 'Work and available development tools. CI runs require a connected read-only source.', panels: [['work']] },
>>>>>>> refs/train-input/spaces2/2278
  { name: 'Full desktop', description: 'Wallpaper and floating windows', kind: 'desktop' },
  { name: 'Blank', description: 'Start with an empty Space' },
];

export function availableSpaceKits(access: PanelAccess) {
  return SPACE_KITS.filter(kit => kit.panels?.every(tabs => tabs.every(tab => resolvePanel(tab, access))) ?? true);
}

/** A stable ID for a kit (first-run Spaces step): its name in lowercase words. */
export const kitId = (kit: Pick<Kit, 'name'>) => kit.name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');

<<<<<<< HEAD
export function fromKit(kit: Kit, browserId?: string): Space {
  const slots = kit.panels?.map(tabs => ({ tabs: [...tabs], active_tab: 0 })) ?? [];
  if (kitId(kit) === 'desk-work' && browserId) slots[1]?.tabs.push(browserTab(browserId));
  return {
    id: uuid4(), name: kit.name, place_id: null, kind: kit.kind ?? 'panels', layout: kit.layout ?? 'one',
    split: kit.layout?.startsWith('main-') ? 0.66 : 0.5, wallpaper: kit.wallpaper ?? 'default',
    slots,
=======
export type KitAccess = { view: View; role: string | null | undefined; mock: boolean };

export function fromKit(kit: Kit, access?: KitAccess): Space {
  // A Terminal link only opens the owner-gated rescue console on explicit click.
  const tools = kitId(kit) === 'forge' && access && !access.mock ? ['terminal', 'studio'].filter(id =>
    showsNav(id, access.view, access.role) && (id !== 'terminal' || access.role === 'owner')) : [];
  const layout = tools.length ? 'two' : kit.layout ?? 'one';
  const panels = tools.length ? [...(kit.panels ?? []), tools] : kit.panels;
  return {
    id: uuid4(), name: kit.name, place_id: null, kind: kit.kind ?? 'panels', layout,
    split: layout.startsWith('main-') ? 0.66 : 0.5, wallpaper: kit.wallpaper ?? 'default',
    slots: panels?.map(tabs => ({ tabs, active_tab: 0 })) ?? [],
>>>>>>> refs/train-input/spaces2/2278
  };
}

