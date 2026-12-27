// SPDX-License-Identifier: Apache-2.0
import { Link, useNavigate } from 'react-router';
import { AppIcon, BrandMark, ContextMenu, getAppIdentity, PageHeader, StatusPill, type AppIconProps } from '@onemind/ui';
import { useBuiltinApps } from '../../apps/registry';
import { categorySlug, onBox, type OpenableApp } from '../../data/adapters';
import { useHub } from '../../data/hub';
import { readSystemApps } from '../../data/systemApps';
import { appWebPath, builtInScreenPath } from '../../lib/appLinks';
import { useGateway } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { OpenNote, useOpenApp } from '../../lib/appOpener';
import { appMenuActions } from '../../lib/appActions';
import { SCREENS, SETTINGS_PAGES } from '../../screens/registry';
import type { ScreenDef } from '../../screens/types';
import { useSignedIn } from '../../session';
import { boxProgramIcon } from '../../shell/boxProgramIcon';
import { PROGRAM_LABELS, useBoxScreen, type BoxScreen } from '../../shell/boxScreen';
import { showsNav } from '../../shell/roles';
import { href, toRoute } from '../../shell/routes';
import { useShell } from '../../shell/Shell';
import { inKiosk } from '../../shell/lock/state';
import { useSpacesDesktop } from '../../shell/spacesDesktop';
import { ScreenTile } from '../../shell/tiles';
import { routeFor } from '../../shell/wm/ScreenRoutes';
import './spacesPages.css';

// Shell destinations are available independently of the app registries. The
// rest of the grid is sourced from the signed-in account's app inventory.
const SHELL_DESTINATIONS = new Map([['home', 'Home'], ['map', 'OneMap'], ['activity', 'Activity'], ['health', 'Health']]);
const STATIC_PATHS = new Map(SCREENS.filter(screen => !screen.path.includes(':')).map(screen => [screen.id, screen.path]));

interface AppTile {
  id: string;
  name: string;
  to: string;
  /** An installed app: where it opens is useOpenApp's answer, not a path. */
  app?: OpenableApp;
  screen?: ScreenDef;
  icon?: string | null;
  category?: string;
  source?: AppIconProps['source'];
  status?: string | null;
}

export function AppsSpace() {
  const { enabled } = useSpacesDesktop();
  const { mock } = useSignedIn();
  return <div className="dash-stack"><PageHeader title="Apps" />
    {!enabled ? <Link to="/settings/desktop">Turn on the Spaces desktop in Desktop settings</Link>
      : mock ? <p role="status">Connect to a real hub to see available apps.</p> : <LauncherGrid />}
  </div>;
}

/** "On this computer": the box's own programs, only at the box's own screen (WO-75). */
function OnThisComputer({ box }: { box: BoxScreen }) {
  const desktopApps = box.desktop_apps ?? [];
  if (box.programs.length === 0 && desktopApps.length === 0) return null;
  return <section aria-labelledby="apps-on-this-computer">
    <h2 id="apps-on-this-computer" className="dsk-apps-heading">On this computer</h2>
    <ul className="dsk-apps-grid" aria-labelledby="apps-on-this-computer">{box.programs.map(program => <li key={program}>
      <button type="button" className="dsk-apps-tile" aria-busy={box.opening.includes(program) || undefined} onClick={() => box.open(program)}>
        <AppIcon app={boxProgramIcon(program)} source="computer" className="dsk-tile" size={44} />
        <strong>{PROGRAM_LABELS[program]}</strong>
        {program === 'files' && <span className="om-hint">USB sticks and folders</span>}
      </button>
    </li>)}
      {desktopApps.map(app => <li key={`desktop:${app.id}`}>
        <button type="button" className="dsk-apps-tile" aria-busy={box.opening.includes(`desktop:${app.id}`) || undefined}
          onClick={() => box.openDebianApp(app)}>
          {app.icon_png && /^iVBORw0KGgo[A-Za-z0-9+/]*={0,2}$/.test(app.icon_png)
            ? <img alt="" width={44} height={44} src={`data:image/png;base64,${app.icon_png}`} />
            : <ScreenTile id={app.id} icon="apps" size={44} />}
          <strong>{app.name}</strong>
        </button>
      </li>)}
    </ul>
  </section>;
}

function LauncherGrid() {
  const { token } = useSignedIn();
  const { opening, open } = useOpenApp();
  const { view, role, go, requestApp } = useShell();
  const navigate = useNavigate();
  const gateway = useGateway(token);
  const hub = useHub();
  const { apps } = hub;
  const box = useBoxScreen();
  const builtins = useBuiltinApps();
  const signed = usePoll(() => readSystemApps(gateway), 30_000);
  const systemApps = new Map((signed.error ? [] : signed.data ?? []).map(app => [app.id, app]));
  const nativeApps = builtins.error ? [] : builtins.data ?? [];
  const unavailable = new Set(nativeApps.filter(app => app.state === 'unavailable').map(app => app.id));
  const entries = new Map<string, AppTile>();
  const shownIds = new Set<string>();

  const add = (tile: AppTile) => {
    if (shownIds.has(tile.id) || entries.has(tile.to)) return;
    if (tile.id === 'terminal' && box?.programs.includes('terminal')) return; // it is in "On this computer"
    if (unavailable.has(tile.id) || systemApps.get(tile.id)?.enabled === false) return;
    if (!tile.app) {
      const route = routeFor(tile.to);
      const screen = route?.screen ?? (tile.to === '/' ? SCREENS.find(item => item.id === 'home') : undefined);
      if (!screen || !showsNav(screen.id, view, role) || systemApps.get(screen.id)?.enabled === false) return;
      if ((route?.owner || screen.id === 'terminal' || screen.id === 'troubleshoot') && role !== 'owner') return;
      if (route?.section && !Array.from(SETTINGS_PAGES.values()).some(page => page.id === route.section)) return;
      if (screen.id !== 'app' && screen.id !== 'browser') tile.screen = screen;
    }
    shownIds.add(tile.id);
    entries.set(tile.to, tile);
  };

  for (const [id, name] of SHELL_DESTINATIONS) {
    const to = STATIC_PATHS.get(id);
    if (to) add({ id, name, to });
  }
  for (const app of nativeApps) {
    const to = toRoute(app.route);
    if (!to || (to.startsWith('/apps/') && to !== appWebPath(app.id))) continue;
    add({ id: app.id, name: app.name, to, icon: app.icon, source: 'onemind', status: systemApps.get(app.id)?.status });
  }
  for (const app of systemApps.values()) {
    if (app.kind !== 'native') continue;
    const to = builtInScreenPath(app.id, '', STATIC_PATHS);
    if (to) add({ id: app.id, name: app.name, to, status: app.status });
  }
  for (const app of apps.error ? [] : apps.data ?? []) {
    if (!onBox(app) || !appWebPath(app.id)) continue;
    const name = app.name ?? systemApps.get(app.id)?.name ?? app.id;
    const how = opening({ ...app, name });
    // A window has a route of its own; an app that cannot open leads to its page in OneMind. It is never left out.
    const to = how.kind === 'window' ? how.path : href.manage(app.id);
    add({ id: app.id, name, to, app: how.kind === 'window' ? undefined : { ...app, name },
      icon: app.icon, category: categorySlug(app.category), source: 'self-hosted',
      status: app.status ?? systemApps.get(app.id)?.status });
  }

  return <>
    {box && <OnThisComputer box={box} />}
    {(signed.loading || builtins.loading || apps.loading) && <p className="om-hint" role="status">Checking available apps…</p>}
    {(signed.error || builtins.error || apps.error) && <p className="om-hint" role="status">Some app lists could not be loaded.</p>}
    <ul className="dsk-apps-grid" aria-label="OneMind apps">{Array.from(entries.values(), ({ id, name, to, app, screen, icon, category, source, status }) => {
      const identity = source !== 'self-hosted' ? getAppIdentity(id) : undefined;
      const label = identity?.name ?? name;
      const how = app && opening(app);
      const note = how && 'reason' in how ? `app-note-${id}` : undefined;
      const contents = <>
        {screen && !identity && source !== 'self-hosted' ? <ScreenTile id={screen.id} icon={screen.icon} size={44} />
          : <AppIcon size={44} app={{ id, name: label, icon, category }} source={source} />}
        <strong>{label}</strong>
        {status && <StatusPill tone={['failed', 'unhealthy'].includes(status) ? 'bad' : 'info'} label={status.replaceAll('_', ' ')} />}
      </>;
      const asks = how && how.kind !== 'no-page' && how.kind !== 'not-running';
      const installed = apps.error ? undefined : apps.data?.find(item => item.id === id && onBox(item));
      const openTile = () => { if (asks) open(app!); else if (!go?.(to)) navigate(to); };
      const actions = appMenuActions(hub, installed, how, openTile, () => navigate(href.manage(id)), requestApp);
      return <ContextMenu key={id} label={label} actions={actions} kiosk={inKiosk()}>{(trigger, hint) =>
        <li {...trigger}>{asks
          ? <button {...hint} type="button" className="dsk-apps-tile" aria-describedby={note} onClick={openTile}>{contents}</button>
          : <Link {...hint} className="dsk-apps-tile" to={to} aria-describedby={note}>{contents}</Link>}
          {how && note && <OpenNote id={note} opening={how} />}
        </li>}</ContextMenu>;
    })}</ul>
  </>;
}
