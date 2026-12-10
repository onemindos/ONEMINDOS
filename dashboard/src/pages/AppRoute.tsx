// SPDX-License-Identifier: Apache-2.0
// /apps/<id>/<route>: the web path of the onemind://app/<id>/<route> deep link (#617, lib/appLinks.ts).
// A built-in app the dashboard draws itself opens its own screen; every other app opens its app page.
import { Navigate, useParams, useSearchParams } from 'react-router';
import { PageHeader, StateView } from '@onemind/ui';
import { BuiltinAppScreen, type BuiltinRecordPresentation } from '../apps/BuiltinAppScreen';
import FindScreen from '../apps/find/FindScreen';
import { CallsScreen } from '../apps/calls/CallsScreen';
import WeatherScreen from '../apps/weather/WeatherScreen';
import { NearbyScreen } from '../apps/nearby/NearbyScreen';
import CalculatorScreen from '../apps/calculator/CalculatorScreen';
import ClockScreen from '../apps/clock/ClockScreen';
import { NativeLibrary } from '../apps/media/NativeLibrary';
import { useBuiltinApps } from '../apps/registry';
import { builtInScreenPath } from '../lib/appLinks';
import { SCREENS } from '../screens/registry';
import { AppPage } from './AppPage';
import { OfferFounderDesk } from './spaces/FounderDesk';

// The Projects panel has its own route. The Projects app still uses Work from its registry entry.
const SCREEN_PATHS: ReadonlyMap<string, string> = new Map(SCREENS
  .filter((s) => !s.path.includes(':') && s.id !== 'projects' && s.id !== 'notes').map((s) => [s.id, s.path]));

const PRESENTATIONS = import.meta.glob<BuiltinRecordPresentation>('../apps/*/presentation.tsx', {
  eager: true,
  import: 'default',
});

export function AppRoute() {
  const { appId = '', '*': route = '' } = useParams();
  const screen = builtInScreenPath(appId, route, SCREEN_PATHS);
  // The native book catalogue shares an ID with the older Offline library screen.
  // Legacy's own screen is chat, agents and teams; its saved conversations are records under /apps/legacy/records.
  const savedLegacy = appId === 'legacy' && route.startsWith('records/');
  if (screen && appId !== 'library' && !savedLegacy) return <Navigate to={screen} replace />;
  return <RegisteredApp appId={appId} route={route} fallback={screen} />;
}

function RegisteredApp({ appId, route, fallback }: { appId: string; route: string; fallback: string | undefined }) {
  const apps = useBuiltinApps();
  const [search] = useSearchParams();
  if (apps.loading) return <StateView state="loading" what="App" skeleton="list" />;
  const app = apps.data?.find((row) => row.id === appId);
  if (!app) return fallback ? <Navigate to={fallback} replace /> : <AppPage />;
  if (app.id === 'find') return <FindScreen />;
  if (app.id === 'weather') return <WeatherScreen />;
  if (app.id === 'calculator') return <CalculatorScreen />;
  if (app.id === 'clock') return <ClockScreen />;
  if (app.id === 'media' || app.id === 'news' || app.id === 'library') return <NativeLibrary kind={app.id} />;
  if (app.state === 'existing' && app.route !== `/apps/${app.id}`) return <Navigate to={app.route} replace />;
  if (app.id === 'calls' && app.state === 'existing') {
    // Capture permission is scoped to this freshly loaded document by the gateway.
    const documentUrl = performance.getEntriesByType('navigation')[0]?.name;
    if (route === 'live' && documentUrl && new URL(documentUrl).pathname === '/apps/calls/live') return <CallsScreen />;
    return <><PageHeader title="Calls" /><a href="/apps/calls/live" target="_self">Open Calls</a></>;
  }
  if (app.id === 'nearby' && app.state === 'existing') return <NearbyScreen />;
  const recordId = /^records\/([^/]+)$/.exec(route)?.[1] ?? search.get('record') ?? undefined;
  return <>
    {app.id === 'notes' && app.state === 'records' && !recordId && <OfferFounderDesk />}
    <BuiltinAppScreen key={app.id} app={app} recordId={recordId}
      presentation={PRESENTATIONS[`../apps/${app.id}/presentation.tsx`]} />
  </>;
}
