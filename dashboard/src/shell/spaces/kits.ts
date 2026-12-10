// SPDX-License-Identifier: Apache-2.0
// The built-in Space kits: the "New space from kit" picker and the first run's Spaces step offer the same list.
import { uuid4 } from '@onemind/sdk';
import { showsNav, type View } from '../roles';
import type { Layout, Space } from './model';

export type Kit = {
  name: string;
  description: string;
  layout?: Layout;
  wallpaper?: string;
  panels?: string[][];
  kind?: Space['kind'];
};

export const SPACE_KITS: Kit[] = [
  { name: 'C2 operations', description: 'CloudTAK, cameras and approvals', layout: 'main-two', wallpaper: 'signal', panels: [['cloudtak'], ['tak-server', 'machines'], ['cameras', 'approvals', 'agents']] },
  { name: 'Greenhouse', description: 'Cameras, machines, agents and projects', layout: 'grid', wallpaper: 'harvest', panels: [['cameras'], ['machines'], ['agents', 'notes'], ['projects']] },
  { name: 'Warehouse', description: 'Cameras, machines and projects', layout: 'main-two', wallpaper: 'lattice', panels: [['cameras'], ['machines'], ['projects', 'agents']] },
  { name: 'Property management', description: 'Projects, calendar, files and notes', layout: 'two', wallpaper: 'lattice', panels: [['projects', 'calendar'], ['files', 'notes']] },
  { name: 'Family', description: 'Calendar, notes and rooms', layout: 'main-side', wallpaper: 'dawn', panels: [['calendar'], ['notes', 'rooms']] },
  { name: 'Wellness', description: 'Wellness and notes', layout: 'two', wallpaper: 'harvest', panels: [['wellness'], ['notes']] },
  { name: 'Health', description: 'Health, activity, updates and approvals', layout: 'main-two', wallpaper: 'lattice', panels: [['health'], ['activity'], ['updates', 'approvals']] },
  { name: 'NATS Fabric', description: 'Live event stream', wallpaper: 'signal', panels: [['fabric']] },
  { name: 'Desk work', description: 'Notes, files and browser', layout: 'two', panels: [['notes'], ['files', 'browser']] },
  { name: 'Forge', description: 'Work and available development tools. CI runs require a connected read-only source.', panels: [['work']] },
  { name: 'Full desktop', description: 'Wallpaper and floating windows', kind: 'desktop' },
  { name: 'Blank', description: 'Start with an empty Space' },
];

/** A stable ID for a kit (first-run Spaces step): its name in lowercase words. */
export const kitId = (kit: Pick<Kit, 'name'>) => kit.name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');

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
  };
}

