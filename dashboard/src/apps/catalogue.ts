// SPDX-License-Identifier: Apache-2.0
import { APP_FAMILIES, APP_IDENTITIES, getAppIdentity, type AppFamily, type AppIconProps } from '@onemind/ui';
import type { components } from '@onemind/sdk';
import type { BuiltinApp } from './registry';
import type { CatalogApp } from '../api/types';
import type { AppOpening } from '../data/adapters';
import type { SystemAppRow } from '../data/systemApps';
import { appWebPath } from '../lib/appLinks';
import { appIdFor, SCREENS, SETTINGS_PAGES } from '../screens/registry';
import { showsNav, showsPanel, type View } from '../shell/roles';
import { toRoute } from '../shell/routes';
import { routeFor } from '../shell/wm/ScreenRoutes';

export type OneMindApp = AppIconProps['app'] & { family: AppFamily; to: string; panelId?: string; keywords?: readonly string[] };
const shellApps = new Set([
  'agents', 'apps', 'dashboards', 'fabric', 'health', 'help', 'home', 'legacy', 'library',
  'map', 'market', 'oneradio', 'photos', 'search', 'settings', 'tips', 'work',
]);
const windowOnly = new Set(['ask', 'home', 'modes', 'network', 'search', 'stop', 'terminal', 'tips', 'updates']);
const screens = new Map(SCREENS.map(screen => [screen.id, screen]));

interface CatalogueOptions {
  inventory: readonly BuiltinApp[];
  systemApps: readonly SystemAppRow[];
  view: View;
  role?: string | null;
  boxTerminal?: boolean;
  forPanels?: boolean;
}

/** Build tiles only for real, reachable screens and native inventory for this person. */
export function oneMindApps({ inventory, systemApps, view, role, boxTerminal, forPanels }: CatalogueOptions): OneMindApp[] {
  const accessible = forPanels ? showsPanel : showsNav;
  const disabled = new Set(systemApps.filter(app => !app.enabled).map(app => getAppIdentity(app.id)?.id ?? app.id));
  const signedNative = new Set(systemApps.filter(app => app.enabled && app.kind === 'native')
    .map(app => getAppIdentity(app.id)?.id ?? app.id));
  const unavailable = new Set(inventory.filter(app => app.state === 'unavailable').map(app => app.id));
  const native = new Map(inventory.filter(app => app.state !== 'unavailable')
    .map(app => [getAppIdentity(app.id)?.id ?? app.id, app]));
  const result: OneMindApp[] = [];
  function add(tile: Pick<OneMindApp, 'id' | 'name' | 'family' | 'icon'>) {
    const { id } = tile;
    if (disabled.has(id) || (id === 'terminal' && boxTerminal) || appIdFor(id) !== id) return;
    const screen = screens.get(id);
    const builtin = native.get(id);
    const nativePath = builtin && toRoute(builtin.route);
    const basePath = id === 'library' && nativePath === '/apps/library' ? nativePath : screen?.path ?? nativePath;
    const to = id === 'home' && routeFor('/home')?.screen.id === 'home' ? '/home' : basePath;
    if (!to || to.includes(':') || (unavailable.has(id) && id !== 'library')) return;
    if (!builtin && !signedNative.has(id) && !shellApps.has(id) && (screen?.hidden || !screen)) return;
    const route = routeFor(to);
    if (route?.screen.id === 'app' && (!builtin || to !== appWebPath(builtin.id))) return;
    const page = route?.screen ?? (to === '/' ? screen : undefined);
    if (!page || !accessible(page.id, view, role) || disabled.has(page.id)) return;
    if ((route?.owner || page.id === 'terminal') && role !== 'owner') return;
    if (route?.section && !SETTINGS_PAGES.has(route.section)) return;
    if (to === '/settings/users' && role !== 'owner') return;
    const panelId = !windowOnly.has(id) && !to.startsWith('/settings/') &&
      (screen || to === appWebPath(id)) ? id : undefined;
    result.push({ ...tile, to, panelId, keywords: screen ? [screen.title, ...(screen.words ?? [])] : undefined });
  }
  for (const identity of APP_IDENTITIES) add(identity);
  for (const builtin of inventory) {
    if (getAppIdentity(builtin.id)) continue;
    add({
      id: builtin.id, name: builtin.name,
      family: builtin.state === 'records' ? 'Everyday' : 'Your box',
    });
  }
  return result;
}

export function catalogueMatches(tile: { name: string; id: string; keywords?: readonly string[] }, query: string): boolean {
  const words = query.toLocaleLowerCase().trim().split(/\s+/);
  const value = [tile.name, tile.id, ...(tile.keywords ?? [])].join(' ').toLocaleLowerCase();
  return words.every(word => value.includes(word));
}

export function catalogueFamilies<T extends OneMindApp>(apps: readonly T[]) {
  return APP_FAMILIES.flatMap(family => {
    const items = apps.filter(app => app.family === family);
    return items.length ? [{ name: family, items }] : [];
  });
}

type AppState = components['schemas']['AppStateView']['items'][number];

export function installedStatus(app: Pick<CatalogApp, 'status' | 'installed'>, opening: AppOpening, current?: Pick<AppState, 'state' | 'update_available'>): string {
  if (app.status === 'stopped') return 'Stopped';
  if (current?.update_available) return 'Update ready';
  if (['configuring', 'needs_setup', 'not_configured'].includes(app.status)) return 'Needs setup';
  if (current?.state === 'needs_attention' || ['failed', 'unhealthy'].includes(app.status)) return 'Needs attention';
  if (current?.state === 'running' || app.status === 'running') return 'Running';
  if (app.installed && opening.kind !== 'not-running') {
    // The catalogue's installed flag says the request was applied. The separately reported state says it runs.
    return app.status.replaceAll('_', ' ').replace(/^./, first => first.toUpperCase());
  }
  return 'Needs setup';
}

/** Older Space documents persist tab IDs. Resolve a native tab only while the hub offers it. */
export function nativeCataloguePath(id: string, inventory: readonly BuiltinApp[]): string | undefined {
  const app = inventory.find(item => item.id === id && item.state !== 'unavailable');
  if (!app) return undefined;
  const path = toRoute(app.route);
  return path && path === appWebPath(id) && routeFor(path) ? path : undefined;
}
