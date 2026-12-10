// SPDX-License-Identifier: Apache-2.0
import { Link } from 'react-router';
import { PageHeader } from '@onemind/ui';
import { usePoll } from '../../lib/hooks';
import { Load } from '../../pages/parts';
import { useSignedIn } from '../../session';
import { href } from '../../shell/routes';
import { routeFor } from '../../shell/wm/ScreenRoutes';
import { BuiltinAppScreen } from '../BuiltinAppScreen';
import { useBuiltinApps } from '../registry';
import presentation from './presentation';

export function NotesPanel() {
  const { person } = useSignedIn();
  return <AccountNotes key={person} />;
}

function AccountNotes() {
  const { api, mock } = useSignedIn();
  const registry = useBuiltinApps();
  const apps = usePoll(() => !mock && api.openBrowser ? api.apps() : Promise.resolve([]), 0);
  const browsers = !apps.error ? (apps.data ?? []).flatMap(app => {
    if (!app.installed || !app.browser || !app.web_port) return [];
    const path = href.browser(app.id);
    return routeFor(path)?.screen.id === 'browser' ? [{ id: app.id, name: app.name || app.id, path }] : [];
  }) : [];
  return <Load res={{ ...registry, data: registry.error ? undefined : registry.data }} what="Notes access">{(rows) => {
    const notes = rows.find(app => app.id === 'notes');
    if (!notes) return <><PageHeader title="Notes" /><p role="status">Notes is unavailable for this account.</p></>;
    return <>
      {browsers.length > 0 && <nav className="dash-row" aria-label="Installed browsers">
        {browsers.map(browser => <Link key={browser.id} to={browser.path}>Open {browser.name}</Link>)}
      </nav>}
      <BuiltinAppScreen app={notes} presentation={presentation} />
    </>;
  }}</Load>;
}
