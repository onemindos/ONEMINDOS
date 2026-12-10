// SPDX-License-Identifier: Apache-2.0
import { appWebPath } from '../../lib/appLinks';
import { SCREENS } from '../../screens/registry';
import { PRO_ROLES, showsNav, type View } from '../roles';
import { standalonePanelScreen } from './model';

export interface PanelAccess {
  view: View;
  role: string | null | undefined;
  builtinIds?: readonly string[];
}

// These real screens are available as panels even though they have no launcher tile.
const PANEL_ONLY = new Set(['apps', 'cameras', 'devices', 'fabric', 'feed', 'health', 'legacy', 'overview', 'tak', 'projects', 'family-calendar', 'family-photos', 'rooms', 'terminal', 'studio',
  'founder-notes', 'security-review', 'intelligence-map', 'storm-alerts', 'storm-power', 'legal-renewals', 'brand-content', 'morning-agenda',
  'connected-accounts', 'connection-permissions', 'node-events', 'node-topology', 'property-sites', 'ventures']);

const BUILTIN_TABS = new Map([['calendar', 'Calendar'], ['clock', 'Clock'], ['wellness', 'Wellness']]);
const OWNER_ONLY = new Set(['troubleshoot', 'terminal', 'legal-renewals']);

/** Tabs save a screen ID. A window must match its base path so docking cannot discard detail state. */
export function resolvePanel(id: string, { view, role, builtinIds }: PanelAccess, windowPath?: string) {
  const builtinId = id === 'family-calendar' ? 'calendar' : id === 'founder-notes' ? 'notes' : id;
  const title = BUILTIN_TABS.get(id);
  if ((title || ['notes', 'family-calendar', 'founder-notes'].includes(id)) && !builtinIds?.includes(builtinId)) return undefined;
  const app = title && SCREENS.find(screen => screen.id === 'app');
  const screen = app ? { ...app, id, title, path: appWebPath(id), hidden: false } : standalonePanelScreen(id);
  if (!screen?.path || id === 'spaces' || screen.path === '/' || screen.path.includes('*') || (screen.hidden && !PANEL_ONLY.has(id))) return undefined;
  if (!showsNav(id, view, role) || (OWNER_ONLY.has(id) && role !== 'owner')) return undefined;
  if (id === 'cameras' && !PRO_ROLES.has(role ?? '')) return undefined;
  if (windowPath !== undefined && windowPath.replace(/\/$/, '') !== screen.path) return undefined;
  return screen;
}

export const panelChoices = (access: PanelAccess) => [...SCREENS.map(screen => screen.id), ...BUILTIN_TABS.keys()].flatMap(id => {
  const screen = resolvePanel(id, access);
  return screen ? [screen] : [];
});
