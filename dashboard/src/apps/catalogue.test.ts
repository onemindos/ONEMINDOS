// SPDX-License-Identifier: Apache-2.0
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { getAppIdentity } from '@onemind/ui';
import type { BuiltinApp } from './registry';
import { appIdFor, appScreenOf, SCREENS } from '../screens/registry';
import { showsNav, viewFor } from '../shell/roles';
import { routeFor } from '../shell/wm/ScreenRoutes';
import { catalogueFamilies, catalogueMatches, installedStatus, oneMindApps } from './catalogue';

const native = (id: string, route: string, state: BuiltinApp['state'] = 'existing'): BuiltinApp =>
  ({ id, route, state, name: id, icon: 'SquaresFour', color: '#777777' } as BuiltinApp);
const inventory = [
  native('notes', '/apps/notes'), native('fabric', '/control-hub'), native('onefleet', '/onefleet'),
  native('legacy', '/apps/legacy'), native('onemap', '/map'), native('projects', '/work'),
  native('library', '/apps/library'), native('terminal', '/terminal'), native('calendar', '/apps/calendar', 'unavailable'),
  native('weather', '/apps/injected-route'), native('family', '/settings/users'),
];

it('lists real apps under the canonical name and route, with one existing window per app', () => {
  const apps = oneMindApps({ inventory, systemApps: [], view: 'pro', role: 'owner', boxTerminal: true });
  const byId = new Map(apps.map(app => [app.id, app]));
  expect(byId.size).toBe(apps.length);
  expect(new Set(apps.map(app => app.to)).size).toBe(apps.length);
  expect(byId.get('notes')).toMatchObject({ to: '/apps/notes', name: 'Notes', family: 'Everyday' });
  expect(byId.get('fabric')).toMatchObject({ to: '/fabric', name: 'Fabric' });
  expect(byId.get('work')).toMatchObject({ to: '/work', name: 'Projects' });
  expect(byId.get('map')).toMatchObject({ to: '/map', name: 'OneMap' });
  expect(byId.get('home')?.to).toBe('/');
  expect(byId.get('legacy')).toMatchObject({ to: '/legacy', name: 'Legacy' });
  expect(byId.get('library')).toMatchObject({ to: '/apps/library', name: 'Library' });
  expect(apps.filter(app => app.id === 'library' || app.to === '/library')).toHaveLength(1);
  expect(routeFor('/apps/library')?.window).toBe('library');
  expect(routeFor('/library')?.window).toBe('library');
  expect(byId.get('oneradio')?.to).toBe('/oneradio');
  expect(byId.get('search')).toMatchObject({ to: '/search', panelId: undefined });
  expect(byId.get('tips')).toMatchObject({ to: '/tips', panelId: undefined });
  for (const path of ['/photos', '/dashboards', '/work', '/agents']) expect(apps.some(app => app.to === path), path).toBe(true);
  for (const id of ['terminal', 'calendar', 'weather', 'onefleet', 'onemap', 'projects']) expect(byId.has(id), id).toBe(false);
  for (const app of apps) {
    if (app.to === '/') expect(SCREENS.some(screen => screen.path === '/')).toBe(true);
    else expect(routeFor(app.to), app.to).toBeDefined();
    expect(appIdFor(app.id)).toBe(app.id);
  }
});

it('keeps account restrictions and offers the offline Library only when it applies', () => {
  const owner = oneMindApps({ inventory: [], systemApps: [], view: 'pro', role: 'owner' });
  expect(owner.find(app => app.id === 'library')?.to).toBe('/library');
  const guest = oneMindApps({ inventory: inventory.filter(app => app.id !== 'library'), systemApps: [], view: 'simple', role: 'guest' });
  expect(guest.some(app => ['approvals', 'fabric', 'family', 'terminal', 'library'].includes(app.id))).toBe(false);
  expect(guest.some(app => app.id === 'map')).toBe(true);
});

it('offers coloured Network and Updates while resolving the real OneFleet manifest to Fabric', () => {
  const realInventory = [
    { id: 'network', name: 'Network', route: '/network', state: 'existing', icon: 'WifiHigh', color: '#36758E' },
    { id: 'updates', name: 'Updates', route: '/updates', state: 'existing', icon: 'ArrowCircleUp', color: '#4562A9' },
    { id: 'onefleet', name: 'OneFleet', route: '/onefleet', state: 'existing', icon: 'DesktopTower', color: '#2E6F8E' },
  ] as BuiltinApp[];
  const owner = oneMindApps({ inventory: realInventory, systemApps: [], view: 'pro', role: 'owner' });
  expect(owner.find(app => app.id === 'network')).toMatchObject({ to: '/network', icon: 'WifiHigh', panelId: undefined });
  expect(owner.find(app => app.id === 'updates')).toMatchObject({ to: '/updates', icon: 'ArrowCircleUp', panelId: undefined });
  expect(owner.filter(app => catalogueMatches(app, 'OneFleet'))).toEqual([expect.objectContaining({ id: 'fabric', to: '/fabric', icon: 'Graph' })]);
  const old = routeFor('/onefleet');
  expect(old).toMatchObject({ window: 'fabric', screen: { id: 'onefleet', pro: true } });
  expect(appScreenOf(old!.screen).id).toBe('fabric');
  const adult = oneMindApps({ inventory: realInventory, systemApps: [], view: 'pro', role: 'adult' });
  expect(adult.map(app => app.id)).not.toContain('network');
  expect(adult.map(app => app.id)).toContain('updates');
  const guest = oneMindApps({ inventory: realInventory, systemApps: [], view: 'simple', role: 'guest' });
  expect(guest.some(app => ['network', 'updates', 'onefleet', 'fabric'].includes(app.id))).toBe(false);
});

it('filters by app name and only returns section headings with matching tiles', () => {
  const apps = oneMindApps({ inventory, systemApps: [], view: 'pro', role: 'owner' });
  const visible = apps.filter(app => catalogueMatches(app, 'nOtEs '));
  expect(catalogueFamilies(visible)).toEqual([{ name: 'Everyday', items: [expect.objectContaining({ id: 'notes' })] }]);
});

it('only advertises updates when a real app state reports one, and explains stopped apps', () => {
  const ready = { kind: 'window', path: '/browser/example' } as const;
  expect(installedStatus({ installed: true, status: 'installed' }, ready)).toBe('Installed');
  expect(installedStatus({ installed: true, status: 'installed' }, ready, { state: 'running', update_available: false })).toBe('Running');
  expect(installedStatus({ installed: true, status: 'installed' }, ready, { state: 'running', update_available: true })).toBe('Update ready');
  expect(installedStatus({ installed: false, status: 'configuring' }, ready)).toBe('Needs setup');
  expect(installedStatus({ installed: false, status: 'stopped' }, ready, { state: 'running', update_available: true })).toBe('Stopped');
});

it('keeps standalone and part routes reachable outside the panel picker', () => {
  const standalone = ['/installed', '/desktop-apps', '/plugins', '/network', '/updates', '/storage', '/tips', '/troubleshoot', '/search'];
  const fabric = ['/nodes', '/machines', '/control-hub', '/fabric/add', '/add-machine', '/migrate', '/onefleet'];
  const panels = oneMindApps({ inventory, systemApps: [], view: 'pro', role: 'owner' }).filter(app => app.panelId);
  for (const path of [...standalone, ...fabric]) {
    expect(routeFor(path), path).toBeDefined();
    expect(panels.some(app => app.to === path), path).toBe(false);
  }
  for (const path of fabric) expect(routeFor(path)?.window, path).toBe('fabric');
  expect(panels.filter(app => routeFor(app.to)?.window === 'map').map(app => app.to)).toEqual(['/map']);
  const simplePanels = oneMindApps({ inventory, systemApps: [], view: 'simple', role: 'guest', forPanels: true });
  expect(simplePanels.find(app => app.id === 'fabric')?.panelId).toBe('fabric');
  expect(simplePanels.some(app => ['network', 'onefleet'].includes(app.id))).toBe(false);
});

it('accounts for every shipped manifest in each signed owner, adult, and child inventory', () => {
  const root = join(__dirname, '../../../core/onemind_core/builtin_apps');
  const manifests = readdirSync(root, { withFileTypes: true }).filter(entry => entry.isDirectory()).map(entry => {
    const source = readFileSync(join(root, entry.name, 'manifest.yaml'), 'utf8');
    const field = (key: string) => {
      const value = source.split('\n').find(line => line.startsWith(`${key}: `))?.slice(key.length + 2).trim();
      if (!value) throw new Error(`Missing ${key} in ${entry.name}`);
      return value;
    };
    return { app: { id: field('id'), name: field('name'), route: field('route'), state: field('state') } as BuiltinApp,
      roles: field('roles').slice(1, -1).split(',').map(role => role.trim()) };
  });
  expect(manifests).toHaveLength(43);
  for (const role of ['owner', 'adult', 'child']) {
    const signed = manifests.filter(item => item.roles.includes(role)).map(item => item.app);
    const view = viewFor(role);
    const visible = oneMindApps({ inventory: signed, systemApps: [], view, role });
    for (const app of signed) {
      const identity = getAppIdentity(app.id)?.id ?? app.id;
      const canonical = appIdFor(identity);
      const label = `${role} · ${app.id}`;
      if (canonical !== identity) {
        expect(visible.some(tile => tile.id === identity), `${label} is part of ${canonical}`).toBe(false);
        expect(visible.some(tile => tile.id === canonical), `${label} belongs to the shown ${canonical}`).toBe(true);
      } else {
        const page = SCREENS.find(screen => screen.id === canonical) ?? routeFor(app.route)?.screen;
        const allowed = !!page && showsNav(page.id, view, role) && (app.id !== 'family' || role === 'owner');
        expect(visible.some(tile => tile.id === canonical), `${label} is ${allowed ? 'shown' : 'restricted'}`).toBe(allowed);
      }
    }
  }
});
