// SPDX-License-Identifier: Apache-2.0
import { lazy, Suspense, useEffect, useState, type ComponentType, type LazyExoticComponent } from 'react';
import { createPath, createRoutesFromElements, Link, matchRoutes, Navigate, Route, Routes, useLocation } from 'react-router';
import { StateView } from '@onemind/ui';
import { SCREENS, SETTINGS_PAGES, windowIdForScreen } from '../../screens/registry';
import { SETTINGS_DESTINATIONS } from '../../screens/settingsDestinations';
import type { ScreenLoader } from '../../screens/types';
import { OwnerOnly, ProOnly } from '../ProOnly';
import { useSpacesDesktop } from '../spacesDesktop';

// One lazy component per distinct loader, made once so a re-render never remounts a screen.
const lazies = new Map<ScreenLoader, LazyExoticComponent<ComponentType>>();
function lazyOf(load: ScreenLoader) {
  let c = lazies.get(load);
  if (!c) lazies.set(load, (c = lazy(load)));
  return c;
}

/** The routes of every screen in the registry (src/screens/<id>/screen.ts). */
function screenRoutes() {
  return SCREENS.flatMap((s) => {
    const rel = (path: string) => path.replace(/^\//, '');
    const wrap = (load: ScreenLoader, ownerOnly?: string) => {
      const Page = lazyOf(load);
      if (ownerOnly) return <OwnerOnly title={ownerOnly}><Page /></OwnerOnly>;
      return s.pro ? <ProOnly title={s.title}><Page /></ProOnly> : <Page />;
    };
    return [
      s.path === '/' ? <Route key={s.id} index element={wrap(s.load)} /> : <Route handle={{ screen: s, spacesOnly: s.spacesOnly }} key={s.id} path={rel(s.path)} element={wrap(s.load)} />,
      ...(s.extra ?? []).map((e) => <Route handle={{ screen: s, owner: e.owner, spacesOnly: s.spacesOnly && !e.anyDesktop }} key={`${s.id}${e.path}`} path={rel(e.path)} element={wrap(e.load ?? s.load, e.owner)} />),
      ...(s.redirects ?? []).map((r) => <Route key={`${s.id}${r.from}`} path={rel(r.from)} element={<Navigate to={r.to} replace />} />),
    ];
  });
}

const screens = screenRoutes();
const routes = createRoutesFromElements(screens);
function find(path: string) {
  const match = matchRoutes(routes, path)?.at(-1);
  const handle = match?.route.handle as { screen: (typeof SCREENS)[number]; owner?: string; spacesOnly?: boolean } | undefined;
  // `screen` is the page and carries its permission; `window` is the app the page belongs to: one app, one window.
  if (!handle || !match) return undefined;
  const { params } = match;
  return { ...handle, window: windowIdForScreen(handle.screen, match.pathname), params, section: params.section };
}

/** An address always leads to the same page, and each step of a drag asks for every open window: the answer is kept. */
const found = new Map<string, ReturnType<typeof find>>();
export function routeFor(path: string) {
  if (!found.has(path)) {
    if (found.size >= 500) found.clear();
    found.set(path, find(path));
  }
  return found.get(path);
}

const loading = <StateView state="loading" what="This screen" skeleton="list" />;

/** A shell-owned screen can host other routes without inheriting a parent route match. */
export function StandaloneScreen({ load }: { load: ScreenLoader }) {
  const Page = lazyOf(load);
  return <Suspense fallback={loading}><Page /></Suspense>;
}

export function ScreenRoutes({ location }: { location?: string }) {
  const current = useLocation();
  const active = location ?? current.pathname;
  // An active window shares the browser location (including transient navigation state).
  // Other windows only render their own saved path.
  // It keeps the last one it shared: its saved path follows the browser one render later, and without the state
  // that belongs to that path the page would take it for a link from outside and start anew.
  const [shared, setShared] = useState(current);
  const live = !!location && createPath(current) === location;
  if (live && shared !== current) setShared(current);
  const routedLocation = live ? current : location && createPath(shared) === location ? shared : location;
  const { enabled } = useSpacesDesktop();
  useEffect(() => {
    const route = routeFor(active);
    if (route?.screen.id !== 'settings') return;
    // Start the selected section while the Settings shell is loading. React.lazy will use the same module.
    const section = route.section ?? (/^\/settings\/?$/.test(active) ? 'appearance' : undefined);
    if (section) void SETTINGS_PAGES.get(section)?.load?.().catch(() => undefined);
  }, [active]);
  if (routeFor(active)?.spacesOnly && !enabled) return null;
  const pathname = active.split(/[?#]/)[0]?.replace(/\/$/, '');
  const settingsDestination = SETTINGS_DESTINATIONS.some(item => item.href === pathname);
  return <>
    {settingsDestination && <Link className="om-btn om-btn-ghost om-btn-sm" to="/settings">Back to Settings</Link>}
    <Suspense fallback={loading}>
      <Routes location={routedLocation}>{screens}<Route path="*" element={<Navigate to="/" replace />} /></Routes>
    </Suspense>
  </>;
}
