// SPDX-License-Identifier: Apache-2.0
import screen from '../screens/library/screen';
import { useLocation, useNavigate } from 'react-router';
import { PageHeader, StateView, Tabs, type TabDef } from '@onemind/ui';
import { NativeLibrary } from '../apps/media/NativeLibrary';
import { useBuiltinApps } from '../apps/registry';
import { ProOnly } from '../shell/ProOnly';
import { useShell } from '../shell/Shell';
import { canOpenProScreen } from '../shell/roles';
import { Library } from './Library';

const MY_BOOKS = '/apps/library';
const OFFLINE = '/library';

export function LibraryApp() {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const { view } = useShell();
  const apps = useBuiltinApps();
  const books = !apps.error && apps.data?.some(app => app.id === 'library' && app.state !== 'unavailable');
  const offline = canOpenProScreen(view);
  const openOffline = /^\/library\/?$/i.test(pathname);
  if (!openOffline && !books && apps.loading) return <StateView state="loading" what="Library" skeleton="list" />;
  if ((!books || openOffline) && !offline) return <ProOnly title="Offline library">{null}</ProOnly>;

  const tabs: TabDef[] = [];
  if (books) tabs.push({ id: MY_BOOKS, label: 'My books', content: <NativeLibrary kind="library" showTitle={false} /> });
  if (offline) tabs.push({ id: OFFLINE, label: 'Offline', content: <Library /> });
  const selected = openOffline || !books ? OFFLINE : MY_BOOKS;

  return <div className="dash-stack">
    <PageHeader title={screen.title} />
    <Tabs label="Library" tabs={tabs} selected={selected} onChange={path => { if (path !== selected) void navigate(path); }} />
  </div>;
}
