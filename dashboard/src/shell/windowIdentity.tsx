// SPDX-License-Identifier: Apache-2.0
// What a window is called, and its icon. Every app lives at /apps/<id>, which is one screen to the
// router, so the screen's own title ("App") says nothing about the app inside. The title bar, the
// window menu, the dock and a panel that is taken out all ask here.
// The names come from the lists the hub filters for this person: an app they may not see is not in
// them, so it reads the same as an app the box does not have.
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { useLocation } from 'react-router';
import { getAppIdentity, type AppIconProps, type AppIdentity, type NavItem } from '@onemind/ui';
import type { ApiError, CatalogApp } from '../api/types';
import { useBuiltinApps, type BuiltinApp } from '../apps/registry';
import { categorySlug } from '../data/adapters';
import { useHub } from '../data/hub';
import { APP_NOT_FOUND, appScreen } from '../lib/appScreens';
import { appScreenOf, SCREENS } from '../screens/registry';
import { useSpacesDesktop } from './spacesDesktop';
import { routeFor } from './wm/ScreenRoutes';

export interface WindowIdentity {
  /** Empty while the name is not known yet. */
  title: string;
  icon: NavItem['icon'];
  /** The app inside, once it is known: draw it with AppIcon in place of `icon`. */
  app?: AppIconProps['app'];
  screenApp?: AppIdentity;
  source?: AppIconProps['source'];
}

export interface AppNames {
  /** Apps OneMind draws itself. They win over a Market app of the same id, as on the app page. */
  builtins?: readonly BuiltinApp[];
  /** True until the hub first answers (or refuses) the built-in list. */
  loading: boolean;
  /** Apps from the Market, installed or not; undefined until the hub answers. */
  catalogue?: readonly CatalogApp[];
}

const UNNAMED: WindowIdentity = { title: '', icon: 'apps' };

/** The name and icon of the window at `path`. The steps for an app follow pages/AppRoute.tsx. */
export function identifyWindow(path: string, { builtins, loading, catalogue }: AppNames): WindowIdentity {
  const route = routeFor(path);
  const screen = route?.screen ?? SCREENS.find((s) => s.path === path);
  if (!screen) return UNNAMED;
  if (screen.id !== 'app') {
    const browser = screen.id === 'browser' && catalogue?.find(app => app.browser && app.id === route?.params.appId);
    if (browser) return marketIdentity(browser);
    const { id, title, icon } = appScreenOf(screen);
    const app = getAppIdentity(id);
    return app ? { title: app.name, icon, screenApp: app } : { title, icon };
  }
  const { appId = '', '*': rest = '' } = route!.params;
  const own = appScreen(appId, rest);
  const ownScreen = () => identifyWindow(own!.path, { builtins, loading, catalogue });
  if (own?.always) return ownScreen();
  if (loading) return UNNAMED;
  const builtin = builtins?.find((app) => app.id === appId);
  if (builtin) return { title: getAppIdentity(builtin.id)?.name ?? builtin.name, icon: 'apps', app: builtin, source: 'onemind' };
  if (own) return ownScreen();
  if (!catalogue) return UNNAMED;
  const app = catalogue.find((entry) => entry.id === appId);
  if (!app) return { title: APP_NOT_FOUND, icon: 'apps' };
  return marketIdentity(app);
}

function marketIdentity(app: CatalogApp): WindowIdentity {
  const name = app.name || app.id;
  return { title: name, icon: 'apps', app: { id: app.id, name, icon: app.icon, category: categorySlug(app.category) }, source: 'self-hosted' };
}

/** Whether the name of the window at `path` comes from the hub's list of built-in apps. */
export function namedByList(path: string): boolean {
  const route = routeFor(path);
  return route?.screen.id === 'app' && !appScreen(route.params.appId ?? '', route.params['*'] ?? '')?.always;
}

interface WindowNames {
  identify: (path: string) => WindowIdentity;
  /** The built-in apps this person may open; empty while they are unknown. */
  builtins: readonly BuiltinApp[];
  /** The hub no longer lets this person read the Market's list: the dock must not name its apps either. */
  marketRefused: boolean;
  /** The windows say whether an app is open among them; without one the classic desktop asks the hub for no names. */
  setAppOpen: (open: boolean) => void;
}

/**
 * Whether the hub refused this list and has not given it again since. A poll keeps its last answer when a refresh
 * fails. That is right for a lost connection, but after a refusal the names in it are no longer this person's to see,
 * and a fault or a lost connection after the refusal does not give them back. Only the next list does.
 */
function useRefused({ data, error }: { data: unknown; error: ApiError | undefined }): boolean {
  const [held, setHeld] = useState(false);
  const refused = error ? held || error.status === 403 : held && data === undefined;
  if (refused !== held) setHeld(refused);
  return refused;
}

const NO_APPS: readonly BuiltinApp[] = [];
const Ctx = createContext<WindowNames>({ identify: (path) => identifyWindow(path, { loading: true }), builtins: NO_APPS, marketRefused: false, setAppOpen: () => undefined });
export const useWindowNames = () => useContext(Ctx);

export function WindowNamesProvider({ children }: { children: ReactNode }) {
  const [appOpen, setAppOpen] = useState(false);
  // The Spaces dock keeps a tile for built-in apps, so it always needs the list.
  const list = useBuiltinApps(useSpacesDesktop().enabled || appOpen);
  const { error, reload } = list;
  const loading = list.data === undefined && !error;
  const data = useRefused(list) ? undefined : list.data;
  const market = useHub().apps;
  const marketRefused = useRefused(market);
  const catalogue = marketRefused ? undefined : market.data;
  const { pathname } = useLocation();
  const route = routeFor(pathname);
  const appId = route?.screen.id === 'app' ? route.params.appId : undefined;
  // The page inside reads the list afresh when it opens. An owner may just have switched this app on, so ask again too.
  const unlisted = !!appId && !!data && !data.some((app) => app.id === appId);
  useEffect(() => { if (unlisted) void reload(); }, [appId, unlisted, reload]);

  const identify = useCallback((path: string) => identifyWindow(path, { builtins: data, loading, catalogue }), [data, loading, catalogue]);
  const builtins = (!error && data) || NO_APPS;
  const value = useMemo(() => ({ identify, builtins, marketRefused, setAppOpen }), [identify, builtins, marketRefused]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
