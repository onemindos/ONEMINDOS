// SPDX-License-Identifier: Apache-2.0
// What a window is called, and its icon. Every app lives at /apps/<id>, which is one screen to the
// router, so the screen's own title ("App") says nothing about the app inside. The title bar, the
// window menu, the dock, the "to make room" message and a panel that is taken out all ask here.
// The names come from the lists the hub filters for this person: an app they may not see is not in
// them, so it reads the same as an app the box does not have.
import { createContext, useCallback, useContext, useEffect, useMemo, type ReactNode } from 'react';
import { useLocation } from 'react-router';
import type { AppIconProps, NavItem } from '@onemind/ui';
import type { CatalogApp } from '../api/types';
import { useBuiltinApps, type BuiltinApp } from '../apps/registry';
import { useHub } from '../data/hub';
import { APP_NOT_FOUND, appScreen } from '../lib/appScreens';
import { SCREENS } from '../screens/registry';
import { routeFor } from './wm/ScreenRoutes';

export interface WindowIdentity {
  /** Empty while the name is not known yet. */
  title: string;
  icon: NavItem['icon'];
  /** The app inside, once it is known: draw it with AppIcon in place of `icon`. */
  app?: AppIconProps['app'];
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
  if (screen.id !== 'app') return { title: screen.title, icon: screen.icon };
  const { appId = '', '*': rest = '' } = route!.params;
  const own = appScreen(appId, rest);
  const ownScreen = () => identifyWindow(own!.path, { builtins, loading, catalogue });
  if (own?.always) return ownScreen();
  if (loading) return UNNAMED;
  const builtin = builtins?.find((app) => app.id === appId);
  if (builtin) return { title: builtin.name, icon: 'apps', app: builtin };
  if (own) return ownScreen();
  if (!catalogue) return UNNAMED;
  const app = catalogue.find((entry) => entry.id === appId);
  if (!app) return { title: APP_NOT_FOUND, icon: 'apps' };
  const name = app.name || app.id;
  return { title: name, icon: 'apps', app: { id: app.id, name, icon: app.icon } };
}

interface WindowNames {
  identify: (path: string) => WindowIdentity;
  /** The built-in apps this person may open; empty while they are unknown. */
  builtins: readonly BuiltinApp[];
}

const NO_APPS: readonly BuiltinApp[] = [];
const Ctx = createContext<WindowNames>({ identify: (path) => identifyWindow(path, { loading: true }), builtins: NO_APPS });
export const useWindowNames = () => useContext(Ctx);

export function WindowNamesProvider({ children }: { children: ReactNode }) {
  const { data, error, loading, reload } = useBuiltinApps();
  const catalogue = useHub().apps.data;
  const { pathname } = useLocation();
  const route = routeFor(pathname);
  const appId = route?.screen.id === 'app' ? route.params.appId : undefined;
  // The page inside reads the list afresh when it opens. An owner may just have switched this app on, so ask again too.
  const unlisted = !!appId && !!data && !data.some((app) => app.id === appId);
  useEffect(() => { if (unlisted) void reload(); }, [appId, unlisted, reload]);

  const identify = useCallback((path: string) => identifyWindow(path, { builtins: data, loading, catalogue }), [data, loading, catalogue]);
  const builtins = (!error && data) || NO_APPS;
  const value = useMemo(() => ({ identify, builtins }), [identify, builtins]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
