// SPDX-License-Identifier: Apache-2.0
import { SCREENS } from '../../screens/registry';
import { PRO_ROLES, showsNav, type View } from '../roles';
import { standalonePanelScreen } from './model';

export interface PanelAccess {
  view: View;
  role: string | null | undefined;
}

// These real screens are available as panels even though they have no launcher tile.
const PANEL_ONLY = new Set(['apps', 'cameras', 'fabric', 'health', 'legacy', 'tak']);

/** Tabs save a screen ID. A window must match its base path so docking cannot discard detail state. */
export function resolvePanel(id: string, { view, role }: PanelAccess, windowPath?: string) {
  const screen = standalonePanelScreen(id);
  if (!screen || id === 'spaces' || screen.path === '/' || screen.path.includes('*') || (screen.hidden && !PANEL_ONLY.has(id))) return undefined;
  if (!showsNav(id, view, role) || (id === 'troubleshoot' && role !== 'owner')) return undefined;
  if (id === 'cameras' && !PRO_ROLES.has(role ?? '')) return undefined;
  if (windowPath !== undefined && windowPath.replace(/\/$/, '') !== screen.path) return undefined;
  return screen;
}

export const panelChoices = (access: PanelAccess) => SCREENS.flatMap(({ id }) => {
  const screen = resolvePanel(id, access);
  return screen ? [screen] : [];
});
