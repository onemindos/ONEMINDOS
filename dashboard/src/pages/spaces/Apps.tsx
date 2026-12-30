// SPDX-License-Identifier: Apache-2.0
import { useId, useState } from 'react';
import { Link, useNavigate } from 'react-router';
import type { components } from '@onemind/sdk';
import { AppIcon, ContextMenu, Icon, PageHeader, type AppIconProps } from '@onemind/ui';
import { useBuiltinApps } from '../../apps/registry';
import { categorySlug, onBox, type AppOpening, type OpenableApp } from '../../data/adapters';
import { useHub } from '../../data/hub';
import { readSystemApps } from '../../data/systemApps';
import { appWebPath } from '../../lib/appLinks';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { OpenNote, useOpenApp } from '../../lib/appOpener';
import { appMenuActions } from '../../lib/appActions';
import { appIdFor } from '../../screens/registry';
import { useSignedIn } from '../../session';
import { boxProgramIcon } from '../../shell/boxProgramIcon';
import { PROGRAM_LABELS, useBoxScreen, type BoxProgram, type DebianApp } from '../../shell/boxScreen';
import { href } from '../../shell/routes';
import { useShell } from '../../shell/Shell';
import { inKiosk } from '../../shell/lock/state';
import { useSpacesDesktop } from '../../shell/spacesDesktop';
import { rememberCatalogueOpen, useRecentAppPaths } from '../../shell/bar/recentApps';
import { catalogueFamilies, catalogueMatches, installedStatus, oneMindApps, type OneMindApp } from '../../apps/catalogue';
import './spacesPages.css';
import './appsCatalogue.css';

const SOURCES = [
  { id: 'all', name: 'All' },
  { id: 'onemind', name: 'OneMind' },
  { id: 'self-hosted', name: 'Self-hosted' },
  { id: 'computer', name: 'On this computer' },
] as const;
type Source = typeof SOURCES[number]['id'];
type AppSource = Exclude<Source, 'all'>;
type IconApp = AppIconProps['app'];
type DesktopView = components['schemas']['DesktopAppsView'];
type TileData = IconApp & {
  source: AppSource;
  status?: string;
  keywords?: readonly string[];
  to?: string;
  opening?: AppOpening;
  app?: OpenableApp;
  program?: BoxProgram;
  debian?: DebianApp;
};

const PROGRAM_GLYPHS = { browser: 'box-browser', terminal: 'terminal', files: 'box-files' } as const;

const HEADING: Record<AppSource, string> = { onemind: 'OneMind', 'self-hosted': 'Self-hosted', computer: 'On this computer' };

export function AppsSpace() {
  const { enabled } = useSpacesDesktop();
  const { mock, person } = useSignedIn();
  return <div className="dash-stack"><PageHeader title="Apps" />
    {!enabled ? <Link to="/settings/desktop">Turn on the Spaces desktop in Desktop settings</Link>
      : mock ? <p role="status">Connect to a real hub to see available apps.</p> : <LauncherGrid key={person} />}
  </div>;
}

const withSource = (app: OneMindApp): OneMindApp & TileData => ({ ...app, source: 'onemind' });
const key = (tile: TileData) => `${tile.source}:${tile.id}`;

function LauncherGrid() {
  const { token, person } = useSignedIn();
  const { opening, open } = useOpenApp();
  const { view, role, go, requestApp } = useShell();
  const navigate = useNavigate();
  const gateway = useGateway(token);
  const hub = useHub();
  const { apps } = hub;
  const box = useBoxScreen();
  const builtins = useBuiltinApps();
  const signed = usePoll(() => readSystemApps(gateway), 30_000);
  const desktop = usePoll(async () => {
    if (role !== 'owner') return undefined;
    const answer = await viaSdk(() => gateway.call<DesktopView>({ method: 'GET', path: '/v1/desktop-apps' }));
    if (!Array.isArray(answer?.installed) || !answer.service || !answer.stream) throw new Error('The hub returned an invalid desktop app list.');
    return answer;
  }, role === 'owner' ? 30_000 : 0);
  const recentPaths = useRecentAppPaths();
  const labelId = useId();
  const [source, setSource] = useState<Source>('all');
  const [query, setQuery] = useState('');

  const systemApps = signed.error ? [] : signed.data ?? [];
  const systemById = new Map(systemApps.map(app => [app.id, app]));
  const oneMind = oneMindApps({
    inventory: builtins.error ? [] : builtins.data ?? [],
    systemApps,
    view, role, boxTerminal: box?.programs.includes('terminal'),
  }).filter(app => app.id !== 'apps').map(withSource);
  const hasInstalled = !apps.error && !!apps.data?.some(onBox);
  const appStates = usePoll(() => hasInstalled
    ? viaSdk(() => gateway.call<components['schemas']['AppStateView']>({ method: 'GET', path: '/v1/app-state' }))
    : Promise.resolve(undefined), hasInstalled ? 30_000 : 0);
  const currentAppStates = !appStates.error && Array.isArray(appStates.data?.items) ? appStates.data.items : [];
  const appStateById = new Map(currentAppStates.map(app => [app.app, app]));
  const selfHosted: TileData[] = (apps.error ? [] : apps.data ?? []).flatMap(app => {
    if (!onBox(app) || appIdFor(app.id) !== app.id || !appWebPath(app.id)) return [];
    const listed = systemById.get(app.id);
    if (listed?.enabled === false) return [];
    const name = app.name || listed?.name || app.id;
    const candidate = { ...app, name, status: app.status ?? listed?.status ?? (app.installed ? 'installed' : '') };
    const how = opening(candidate);
    const status = installedStatus(candidate, how, appStateById.get(app.id));
    const appData = { id: app.id, name, icon: app.icon, category: categorySlug(app.category) };
    return [{
      ...appData, source: 'self-hosted' as const, opening: how, app: candidate, status,
      to: how.kind === 'window' ? how.path : href.manage(app.id),
    }];
  });
  const desktopData = role !== 'owner' || desktop.error ? undefined : desktop.data;
  const downloads = (desktopData?.installed ?? []).filter(app => typeof app?.app_id === 'string' &&
    /^[A-Za-z_][A-Za-z0-9_-]*(\.[A-Za-z_][A-Za-z0-9_-]*){2,}$/.test(app.app_id) && app.app_id.length <= 255);
  const local: TileData[] = [
    ...(box?.programs ?? []).map(program => ({
      id: PROGRAM_GLYPHS[program], name: PROGRAM_LABELS[program], program, source: 'computer' as const,
    })),
    ...(box?.desktop_apps ?? []).map(app => ({
      id: `desktop:${app.id}`, name: app.name, source: 'computer' as const, debian: app,
      icon: app.icon_png && /^iVBORw0KGgo[A-Za-z0-9+/]*={0,2}$/.test(app.icon_png)
        ? `data:image/png;base64,${app.icon_png}` : undefined,
    })),
    ...downloads.map(app => ({
      id: app.app_id, name: app.name || app.app_id, source: 'computer' as const,
      icon: app.icon_png ? `data:image/png;base64,${app.icon_png}` : undefined,
      status: app.update_available ? 'Update ready' : undefined, to: '/desktop-apps',
    })),
  ];
  const all = [...oneMind, ...selfHosted, ...local];
  const recent = recentPaths.flatMap(path => {
    const tile = all.find(app => app.to === path || (app.app && appWebPath(app.id) === path) ||
      (app.source === 'computer' && key(app) === path));
    return tile ? [tile] : [];
  }).filter((tile, i, list) => list.findIndex(item => key(item) === key(tile)) === i).slice(0, 6);
  const recency = new Map(recent.map((tile, index) => [key(tile), index]));
  const display = <T extends TileData>(items: T[], orderByUse = true) => {
    const matches = items.filter(tile => catalogueMatches(tile, query));
    return orderByUse ? matches.sort((a, b) =>
      (recency.get(key(a)) ?? 6) - (recency.get(key(b)) ?? 6) || a.name.localeCompare(b.name)) : matches;
  };
  // The box reports its native launchers in their existing menu order.
  const sources = { onemind: display(oneMind), 'self-hosted': display(selfHosted), computer: display(local, false) };
  const counts = {
    onemind: builtins.data && signed.data && !builtins.error && !signed.error ? oneMind.length : undefined,
    'self-hosted': apps.data && !apps.error ? selfHosted.length : undefined,
    computer: desktopData || box ? local.length : undefined,
  };
  const allCount = Object.values(counts).every(count => count !== undefined) ? all.length : undefined;
  const shown = (id: AppSource) => source === 'all' || source === id;
  const matchCount = source === 'all' ? Object.values(sources).reduce((sum, items) => sum + items.length, 0) : sources[source].length;
  const checking = builtins.loading || signed.loading || apps.loading || (role === 'owner' && desktop.loading);

  function renderTile(tile: TileData, group: string) {
    const { id, name, to, opening: how, program } = tile;
    const realApp = tile.app;
    const target = program ?? (tile.debian && (`desktop:${tile.debian.id}` as const));
    const busy = (target && box?.opening.includes(target)) || undefined;
    const note = how && 'reason' in how ? `${labelId}-${group.replaceAll(' ', '-')}-${key(tile)}-reason` : undefined;
    const opens = !!realApp && how?.kind !== 'no-page' && how?.kind !== 'not-running' && how?.kind !== 'window';
    function openTile() {
      if (program) {
        if (!box?.opening.includes(program)) rememberCatalogueOpen(person, key(tile));
        box?.open(program);
      } else if (tile.debian) {
        box?.openDebianApp(tile.debian);
      } else if (realApp && opens) {
        const path = appWebPath(id);
        if (how?.kind === 'here' && path) rememberCatalogueOpen(person, path);
        open(realApp);
      } else if (to && !go?.(to)) navigate(to);
    }
    const label = <>{program ? <AppIcon app={boxProgramIcon(program)} source="computer" className="dsk-tile" size={46} />
      : <AppIcon app={tile} source={tile.source} size={46} />}<strong>{name}</strong>
      {tile.status && <small>{tile.status}</small>}
      {program === 'files' && <small>USB sticks and folders</small>}
    </>;
    const installed = tile.source === 'self-hosted' && !apps.error ? apps.data?.find(item => item.id === id && onBox(item)) : undefined;
    const actions = appMenuActions(hub, installed, how, openTile, () => navigate(href.manage(id)), requestApp);
    return <ContextMenu key={key(tile)} label={name} actions={actions} kiosk={inKiosk()}>{(trigger, hint) => <li {...trigger}>
      {to && !opens ? <Link {...hint} className="dsk-apps-tile" to={to} aria-describedby={note}>{label}</Link>
        : <button {...hint} type="button" className="dsk-apps-tile" aria-describedby={note}
          aria-busy={busy} onClick={openTile}>{label}</button>}
      {note && how && 'reason' in how && (tile.status === how.label
        ? <span id={note} className="om-visually-hidden">{how.reason}</span>
        : <OpenNote id={note} opening={how} />)}
    </li>}</ContextMenu>;
  }

  const group = (items: TileData[], name: string) => <ul className="dsk-apps-grid" aria-label={name}>{items.map(tile => renderTile(tile, name))}</ul>;
  const countsLabel = (id: Source) => id === 'all' ? allCount : counts[id];
  return <div className="apps-catalogue">
    <div className="apps-catalogue-layout">
      <nav className="apps-catalogue-nav" aria-label="App sources">
        {SOURCES.map(item => <button key={item.id} type="button" aria-current={source === item.id ? 'true' : undefined}
          onClick={() => setSource(item.id)}>{item.name}<span aria-hidden="true">{countsLabel(item.id)}</span></button>)}
        <Link to="/market">Get more <Icon name="chevron" size={15} /></Link>
      </nav>
      <div className="apps-catalogue-fold">
        <label className="om-visually-hidden" htmlFor={`${labelId}-source`}>App source</label>
        <select id={`${labelId}-source`} value={source} onChange={event => setSource(event.currentTarget.value as Source)}>
          {SOURCES.map(item => <option key={item.id} value={item.id}>{item.name}{countsLabel(item.id) === undefined ? '' : ` (${countsLabel(item.id)})`}</option>)}
        </select>
        <Link to="/market">Get more</Link>
      </div>
      <div className="apps-catalogue-content">
        <label className="om-visually-hidden" htmlFor={`${labelId}-search`}>Search apps</label>
        <input type="search" value={query} onChange={event => setQuery(event.currentTarget.value)} id={`${labelId}-search`} placeholder="Search apps" />
        {!query.trim() && source === 'all' && recent.length > 0 && <section aria-label="Recently used"><h2>Recently used</h2>{group(recent, 'Recently used')}</section>}
        {checking && <p className="om-hint" role="status">Checking available apps…</p>}
        {shown('onemind') && <section aria-label="OneMind apps">
          {source !== 'all' && <h2>{HEADING.onemind}</h2>}
          {(signed.error || builtins.error) && <p role="status">Some OneMind apps could not be loaded.</p>}
          {catalogueFamilies(sources.onemind).map(family => <section key={family.name} aria-label={family.name}>
            <h2>{family.name}</h2>{group(family.items, family.name)}
          </section>)}
        </section>}
        {shown('self-hosted') && (apps.error || sources['self-hosted'].length > 0 || source === 'self-hosted') && <section aria-label={HEADING['self-hosted']}>
          <h2>{HEADING['self-hosted']}</h2>
          {apps.error ? <p role="status">Self-hosted apps could not be loaded.</p> : sources['self-hosted'].length > 0
            ? group(sources['self-hosted'], HEADING['self-hosted'])
            : !checking && !query.trim() && <p>No self-hosted apps are installed.</p>}
        </section>}
        {shown('computer') && (sources.computer.length > 0 || role === 'owner' && desktop.error || source === 'computer') && <section aria-label={HEADING.computer}>
          <h2>{HEADING.computer}</h2>
          {role === 'owner' && desktop.error && <p role="status">Downloaded desktop apps could not be loaded.</p>}
          {sources.computer.length > 0 ? group(sources.computer, HEADING.computer)
            : source === 'computer' && !desktop.error && !checking && !query.trim() && <p>No programs are available from this screen.</p>}
          {role === 'owner' && <Link to="/desktop-apps">Manage downloaded apps</Link>}
        </section>}
        {!checking && query.trim() && matchCount === 0 && <p role="status">No apps match “{query.trim()}”.</p>}
      </div>
    </div>
  </div>;
}
