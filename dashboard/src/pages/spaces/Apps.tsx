// SPDX-License-Identifier: Apache-2.0
import { Link } from 'react-router';
import { AppIcon, BrandMark, PageHeader, StatusPill, type Tone } from '@onemind/ui';
import { useHub } from '../../data/hub';
import { readSystemApps } from '../../data/systemApps';
import { useGateway } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { SCREENS } from '../../screens/registry';
import { useSignedIn } from '../../session';
import { showsNav } from '../../shell/roles';
import { href } from '../../shell/routes';
import { useShell } from '../../shell/Shell';
import { useSpacesDesktop } from '../../shell/spacesDesktop';
import { ScreenTile } from '../../shell/tiles';
import './spacesPages.css';

// The launcher's design lists these tools by name. Routes and enabled status come from the registry and hub.
const APPS: readonly (readonly [id: string, name: string, screenId?: string])[] = [
  ['home', 'Home'], ['map', 'OneMap'], ['approvals', 'Approvals'], ['files', 'Files'], ['market', 'Market'],
  ['backups', 'Backups'], ['machines', 'Machines'], ['fabric', 'Fabric'], ['legacy', 'Legacy'],
  ['notifications', 'Feed', 'activity'], ['health', 'Health'], ['notes', 'Notes'], ['projects', 'Projects', 'work'],
  ['calendar', 'Calendar'], ['contacts', 'Contacts'], ['photos', 'Photos'], ['wellness', 'Wellness'],
  ['vault', 'Vault'], ['cameras', 'Cameras'], ['tak', 'TAK'], ['automation', 'Automation'], ['family', 'Family'],
  ['network', 'Network'], ['updates', 'Updates'], ['agents', 'Agents'], ['settings', 'Settings'],
  ['terminal', 'Terminal'], ['studio', 'Studio'],
];
const SHOWN_IDS = new Set(APPS.map(([id]) => id));

export function AppsSpace() {
  const { enabled } = useSpacesDesktop();
  return <div className="dash-stack"><PageHeader title="Apps" />
    {enabled ? <LauncherGrid /> : <Link to="/settings/desktop">Turn on the Spaces desktop in Desktop settings</Link>}
  </div>;
}

function LauncherGrid() {
  const { token, mock } = useSignedIn();
  const { view, role } = useShell();
  const gateway = useGateway(token);
  const hub = useHub();
  const signed = usePoll(() => mock ? Promise.resolve([]) : readSystemApps(gateway), mock ? 0 : 30_000);
  const known = signed.error?.status === 403 ? [] : signed.data ?? [];
  const byId = new Map(known.map(app => [app.id, app]));
  const entries = [...APPS, ...known.filter(app => !SHOWN_IDS.has(app.id)).map(app => [app.id, app.name] as const)];
  return <>
    {!mock && signed.loading && <p className="om-hint" role="status">Checking built-in apps…</p>}
    {!mock && signed.error && <p className="om-hint" role="status">
      {known.length ? 'Could not refresh built-in app status. Showing the last report.' : 'Built-in app status is unavailable.'}
    </p>}
    <ul className="dsk-apps-grid" aria-label="OneMind apps">{entries.map(([id, name, screenId = id]) => {
      const app = byId.get(id);
      const catalog = !mock && hub.apps.data?.find(row => row.id === id);
      const route = SCREENS.find(screen => screen.id === screenId);
      const allowed = route && showsNav(route.id, view, role);
      const go = app?.enabled === false ? undefined
        : id === 'family' && view === 'pro' ? '/settings/users'
        : allowed ? route.path
        : !route && app?.kind === 'container' && catalog && catalog.installed ? href.manage(app.id) : undefined;
      // TODO(spaces): Replace unavailable tiles as their screens are registered.
      const status = app?.enabled === false ? 'Off' : app?.status?.replaceAll('_', ' ')
        ?? (go ? 'Available' : route && !allowed ? 'Unavailable for this account' : 'Not connected yet');
      const tone: Tone = !go ? 'neutral' : status === 'unhealthy' ? 'bad' : 'info';
      const contents = <>
        {id === 'home' ? <BrandMark size={38} /> : route ? <ScreenTile id={route.id} icon={route.icon} size={44} />
          : <AppIcon size={44} app={{ id, name, icon: catalog ? catalog.icon : null }} />}
        <strong>{name}</strong><StatusPill tone={tone} label={status} />
      </>;
      return <li key={id}>{go ? <Link className="dsk-apps-tile" to={go}>{contents}</Link>
        : <div className="dsk-apps-tile">{contents}</div>}</li>;
    })}</ul>
  </>;
}
