// SPDX-License-Identifier: Apache-2.0
// /apps/<id>/<route>: the web path of the onemind://app/<id>/<route> deep link (#617, lib/appLinks.ts).
// A built-in app the dashboard draws itself opens its own screen; every other app opens its app page.
import { Navigate, useParams, useSearchParams } from 'react-router';
import { StateView } from '@onemind/ui';
import { BuiltinAppScreen, type BuiltinRecordPresentation } from '../apps/BuiltinAppScreen';
import CalculatorScreen from '../apps/calculator/CalculatorScreen';
import ClockScreen from '../apps/clock/ClockScreen';
import { useBuiltinApps } from '../apps/registry';
import { builtInScreenPath } from '../lib/appLinks';
import { SCREENS } from '../screens/registry';
import { AppPage } from './AppPage';

const SCREEN_PATHS: ReadonlyMap<string, string> = new Map(SCREENS.filter((s) => !s.path.includes(':')).map((s) => [s.id, s.path]));

const PRESENTATIONS = import.meta.glob<BuiltinRecordPresentation>('../apps/*/presentation.tsx', {
  eager: true,
  import: 'default',
});

export function AppRoute() {
  const { appId = '', '*': route = '' } = useParams();
  const screen = builtInScreenPath(appId, route, SCREEN_PATHS);
  return screen ? <Navigate to={screen} replace /> : <RegisteredApp appId={appId} route={route} />;
}

function RegisteredApp({ appId, route }: { appId: string; route: string }) {
  const apps = useBuiltinApps();
  const [search] = useSearchParams();
  if (apps.loading) return <StateView state="loading" what="App" skeleton="list" />;
  const app = apps.data?.find((row) => row.id === appId);
  if (!app) return <AppPage />;
  if (app.id === 'calculator') return <CalculatorScreen />;
  if (app.id === 'clock' && !route) return <ClockScreen />;
  if (app.state === 'existing' && app.route !== `/apps/${app.id}`) return <Navigate to={app.route} replace />;
  const recordId = /^records\/([^/]+)$/.exec(route)?.[1] ?? search.get('record') ?? undefined;
  return <BuiltinAppScreen key={app.id} app={app} recordId={recordId}
    presentation={PRESENTATIONS[`../apps/${app.id}/presentation.tsx`]} />;
}
