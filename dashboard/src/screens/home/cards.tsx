// SPDX-License-Identifier: Apache-2.0
import { useEffect, useState, type ReactNode } from 'react';
import { Link } from 'react-router';
import type { components } from '@onemind/sdk';
import { AppIcon, Button, getAppIdentity, Icon, StatusPill, statusRows, type HomeStatusRow, type IconName } from '@onemind/ui';
import { getRecord, listRecords, useBuiltinApps, type BuiltinApp } from '../../apps/registry';
import { CalendarAgenda } from '../../apps/calendar/presentation';
import { onBox } from '../../data/adapters';
import { briefOn } from '../../data/brief';
import { useHub } from '../../data/hub';
import { FilesApi } from '../../files/api';
import { fileLocation, fileLocationPath, type FileLocation } from '../../files/location';
import { thingPath } from '../../pages/fabric/app/parts';
import { useOpenApp } from '../../lib/appOpener';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll, type Polled } from '../../lib/hooks';
import { SCREENS } from '../registry';
import { useSignedIn } from '../../session';
import { useOptionalNeedsYou } from '../../shell/NeedsYou';
import { useShell } from '../../shell/Shell';
import { showsNav } from '../../shell/roles';
import { href } from '../../shell/routes';
import { settingsTarget } from './targets';

type SurfaceCard = components['schemas']['SurfaceCard'];

export function ReadState<T>({ source, empty, children }: { source: Polled<T>; empty?: string; children: (data: NonNullable<T>) => ReactNode }) {
  if (source.error) {
    if (source.error.status === 403) return <p role="status">Unavailable for this account.</p>;
    return <p role="status">Could not reach this source. <Button size="sm" variant="ghost" onClick={() => void source.reload()}>Retry</Button></p>;
  }
  if (source.loading) return <p role="status">Loading…</p>;
  if (source.data == null) return <p role="status">{empty ?? 'This source has no data yet.'}</p>;
  return <>{children(source.data)}</>;
}

const homeKinds = {
  approvals: { name: 'Needs you', icon: 'approvals' },
  'box-health': { name: 'Box health', icon: 'monitor' },
  nodes: { name: 'Computers', icon: 'nodes' },
  notes: { name: 'Notes', icon: 'notes' },
  files: { name: 'Files', icon: 'storage' },
  apps: { name: 'Your apps', icon: 'apps' },
  map: { name: 'OneMap', icon: 'map' },
  briefing: { name: 'Briefing', icon: 'agent' },
  agents: { name: 'AI at work', icon: 'agent' },
  activity: { name: 'Feed', icon: 'activity' },
  calendar: { name: 'Calendar', icon: 'clock' },
} as const satisfies Record<string, { name: string; icon: IconName }>;

const KINDS = Object.keys(homeKinds) as (keyof typeof homeKinds)[];
const byScreen = new Map(SCREENS.map(screen => [screen.id, screen]));
export function useHomeCatalogue() {
  const hub = useHub();
  const builtins = useBuiltinApps();
  const { view, role } = useShell();
  const { token } = useSignedIn();
  const sdk = useGateway(token);
  const surfaces = usePoll(() => viaSdk(() => sdk.call<components['schemas']['SurfacesOut']>({
    method: 'GET', path: '/v1/surfaces',
  })), 30_000);
  const availableBuiltins = builtins.error ? [] : builtins.data ?? [];
  const availableApps = hub.apps.error ? [] : (hub.apps.data ?? []).filter(onBox);
  const allCards = surfaces.error ? [] : surfaces.data?.cards ?? [];
  const cards = KINDS.filter(id => allowedKind(id)).map(id => ({ id: `sys:${id}`, name: homeKinds[id].name }));
  function allowedKind(id: keyof typeof homeKinds) {
    if (id === 'approvals') return showsNav('approvals', view, role);
    if (['box-health', 'nodes', 'agents', 'activity', 'briefing'].includes(id)) return view === 'pro';
    if (id === 'notes' || id === 'calendar') return availableBuiltins.some(app => app.id === id && app.state === 'records');
    return view !== 'unknown';
  }
  return {
    hub, sdk, builtins, surfaces, view, role, availableBuiltins, availableApps, allCards,
    cards: [...cards, ...availableApps.map(app => ({ id: `app:${app.id}`, name: app.name ?? app.id })),
      ...(!hub.nodes.error && view === 'pro' ? (hub.nodes.data ?? []).map(node => ({ id: `node:${node.node_id}`, name: node.hostname })) : [])],
    allowedKind,
    allowedScreen(id: string) {
      const screen = byScreen.get(id);
      return screen && showsNav(id, view, role) && !screen.partOf
        && (!['terminal', 'troubleshoot'].includes(id) || role === 'owner') ? screen : undefined;
    },
    builtinState(id: string) {
      if (builtins.error?.status === 403) return 'Unavailable for this account.';
      if (builtins.error) return 'Could not check this app.';
      if (builtins.loading) return 'Loading app availability…';
      return availableBuiltins.some(app => app.id === id) ? 'This app has no readable records.' : 'This app is unavailable for this account.';
    },
  };
}

export type Catalogue = ReturnType<typeof useHomeCatalogue>;

export function cardLabel(id: string, catalogue: Catalogue, links: readonly components['schemas']['Link'][] = []) {
  const cut = id.indexOf(':');
  const kind = id.slice(0, cut);
  const key = id.slice(cut + 1);
  if (kind === 'sys') {
    const builtin = KINDS.find(item => item === key);
    if (builtin) return catalogue.allowedKind(builtin) ? homeKinds[builtin].name : 'Unavailable card';
    const screen = catalogue.allowedScreen(key);
    return screen ? getAppIdentity(screen.id)?.name ?? screen.title : 'Unavailable card';
  }
  if (kind === 'file') return 'File';
  if (kind === 'note') return 'Note';
  if (kind === 'machine') return 'Machine';
  if (kind === 'settings') return settingsTarget(key, catalogue.view, catalogue.role)?.label ?? 'Settings page';
  if (kind === 'app' || kind === 'builtin') return (kind === 'app' ? catalogue.availableApps.find(app => app.id === key)?.name : undefined)
    ?? catalogue.availableBuiltins.filter(app => app.id === key && app.state !== 'unavailable').map(app => getAppIdentity(app.id)?.name ?? app.name)[0] ?? 'App';
  if (kind === 'node') return (!catalogue.hub.nodes.error && catalogue.hub.nodes.data?.find(node => node.node_id === key)?.hostname) || 'Computer';
  if (kind === 'link') return links.find(link => link.id === key)?.name ?? 'Link';
  return 'Unavailable card';
}

export function HomeCardBody({ id, catalogue, links, showBrief }: {
  id: string; catalogue: Catalogue; links: readonly components['schemas']['Link'][]; showBrief: boolean;
}) {
  const cut = id.indexOf(':');
  const kind = id.slice(0, cut);
  const key = id.slice(cut + 1);
  const builtin = KINDS.find(item => item === key);
  if (kind === 'sys' && builtin) {
    if (builtin === 'notes' || builtin === 'calendar') {
      const app = catalogue.availableBuiltins.find(item => item.id === key && item.state === 'records');
      if (!app) return <p role="status">{catalogue.builtinState(key)}</p>;
      return builtin === 'notes' ? <NotesCard app={app} /> : <><CalendarAgenda app={app} day={new Date(catalogue.hub.now)} nextOnly /><Open to={app.route}>Open Calendar</Open></>;
    }
    if (!catalogue.allowedKind(builtin)) return <p role="status">Unavailable for this account.</p>;
    switch (builtin) {
      case 'approvals': return <NeedsCard />;
      case 'box-health': return <HealthCard catalogue={catalogue} />;
      case 'nodes': return <Computers catalogue={catalogue} />;
      case 'files': return <FileCard />;
      case 'apps': return <AppsCard catalogue={catalogue} />;
      case 'map': return <MapCard catalogue={catalogue} />;
      case 'briefing': return showBrief ? <Briefing catalogue={catalogue} /> : <p>Briefing is turned off.</p>;
      case 'agents': return <AgentsCard catalogue={catalogue} />;
      case 'activity': return <FeedCard catalogue={catalogue} />;
    }
  }
  if (kind === 'settings') {
    const target = settingsTarget(key, catalogue.view, catalogue.role);
    return target ? <Open to={target.path}>Open {target.label}</Open> : <p role="status">Unavailable for this account.</p>;
  }
  if (kind === 'note') return <NoteReference id={key} />;
  if (kind === 'file') {
    const location = fileLocation(new URLSearchParams(key));
    return location ? <FileReference location={location} /> : <p>This file is unavailable.</p>;
  }
  if (kind === 'machine') return catalogue.view === 'pro' ? <MachineReference id={key} /> : <p role="status">Unavailable for this account.</p>;
  if (kind === 'app' || kind === 'builtin') {
    const app = kind === 'app' && catalogue.availableApps.find(app => app.id === key);
    const builtinApp = catalogue.availableBuiltins.find(app => app.id === key && app.state !== 'unavailable');
    const surface = catalogue.allCards.find(card => card.app_id === key && /^GET \/v1\/[a-z0-9_-]+(?:\/[a-z0-9_-]+)*$/i.test(card.source));
    if (surface && (app || builtinApp)) return <><AppSurface catalogue={catalogue} surface={surface} />{app ? <AppButton app={app} /> : <Open to={builtinApp!.route}>Open {builtinApp!.name}</Open>}</>;
    if (app) return <AppButton app={app} />;
    if (builtinApp) return <Open to={builtinApp.route}>Open {builtinApp.name}</Open>;
    return <ReadState source={catalogue.hub.apps}>{() => <p>This app is unavailable for this account.</p>}</ReadState>;
  }
  if (kind === 'node') return <Computers catalogue={catalogue} id={key} />;
  if (kind === 'link') {
    const link = links.find(link => link.id === key);
    return link ? <a href={link.url} rel="noreferrer" target="_blank">Open website</a> : <p>This link is unavailable.</p>;
  }
  const screen = kind === 'sys' && catalogue.allowedScreen(key);
  return screen && screen.id !== 'home' ? <Open to={screen.path}>Open {screen.title}</Open> : <p role="status">Unavailable for this account.</p>;
}

const Open = ({ to, children }: { to: string; children: ReactNode }) => <Link className="om-link" to={to}>{children}</Link>;

function NeedsCard() {
  const hub = useHub();
  const needs = useOptionalNeedsYou();
  return <>
    {needs ? <p role="status">{needs.loading ? 'Checking approvals and alerts…' : needs.stale || !needs.complete
      ? 'Could not confirm all approvals and alerts.' : needs.total ? `${needs.total} waiting for your attention.` : 'Nothing needs you right now.'}</p>
      : <ReadState source={hub.actions}>{() => {
        const count = hub.actionList.filter(action => action.state === 'awaiting_approval').length;
        return <p>{count ? `${count} waiting for approval.` : 'No approvals are waiting.'}</p>;
      }}</ReadState>}
    {needs ? <Button size="sm" variant="secondary" onClick={needs.show}>Review what needs you</Button> : <Open to={href.approvals}>Open Approvals</Open>}
  </>;
}

const HEALTH_DESTINATIONS: Record<HomeStatusRow['source'], string> = {
  alerts: 'alerts', approvals: 'approvals', apps: 'installed', storage: 'storage',
  backups: 'backups', updates: 'updates', mesh: 'fabric',
};

function HealthCard({ catalogue }: { catalogue: Catalogue }) {
  const { sdk } = catalogue;
  const status = usePoll(() => viaSdk(sdk.status.get), 30_000);
  const health = catalogue.allowedScreen('health')?.path;
  return <>
    <ReadState source={status}>{data => {
      const issues = statusRows(data).flatMap(row => {
        if (row.state !== 'attention' && row.state !== 'critical') return [];
        const screen = catalogue.allowedScreen(HEALTH_DESTINATIONS[row.source]);
        return screen ? [{ ...row, path: screen.path }] : [];
      }).sort((a, b) => Number(b.state === 'critical') - Number(a.state === 'critical'));
      if (issues.length) return <ul>{issues.map(issue => <li key={issue.source}>
        <Open to={issue.path}>{issue.label}</Open>
        <StatusPill tone={issue.state === 'critical' ? 'bad' : 'warn'}
          label={issue.state === 'critical' ? 'Critical' : 'Needs attention'} />
      </li>)}</ul>;
      if (data.state === 'ok' && Number.isFinite(Date.parse(data.observed_at))) return <p>The box reports healthy.</p>;
      return <p>No health issues are available to show.</p>;
    }}</ReadState>
    {health && <Open to={health}>Open Health</Open>}
  </>;
}

const NODE_HEALTH = {
  online: { label: 'Online', tone: 'ok' },
  stale: { label: 'Last report is stale', tone: 'warn' },
  offline: { label: 'Offline', tone: 'bad' },
} as const;

function Computers({ catalogue, id }: { catalogue: Catalogue; id?: string }) {
  const { view } = useShell();
  if (view !== 'pro') return <p role="status">Unavailable for this account.</p>;
  const { hub } = catalogue;
  return <ReadState source={hub.nodes}>{nodes => {
    const visible = (id ? nodes.filter(node => node.node_id === id) : nodes).slice(0, 4);
    const target = catalogue.allowedScreen('fabric')?.path ?? catalogue.allowedScreen('nodes')?.path;
    return visible.length ? <>
      <ul>{visible.map(node => {
        const status = hub.nodeStatus(node);
        const { label, tone } = NODE_HEALTH[status];
        return <li key={node.node_id}><strong>{node.hostname}</strong><StatusPill label={label} tone={tone} /></li>;
      })}</ul>
      {target && <Open to={target}>Open {target === '/fabric' ? 'Fabric' : 'Nodes'}</Open>}
    </> : <p>{id ? 'This computer is unavailable.' : 'No computers have reported yet.'}</p>;
  }}</ReadState>;
}

function NotesCard({ app }: { app: BuiltinApp }) {
  const sdk = useGateway(useSignedIn().token);
  const notes = usePoll(() => listRecords(sdk, app.id, '', undefined, { order: 'changed' }), 0);
  return <>
    <ReadState source={notes}>{({ records }) => records.length ? <ul>{records.slice(0, 3).map(record => <li key={record.id}>
      <Open to={`${app.route}/records/${encodeURIComponent(record.id)}`}>{record.title || 'Untitled note'}</Open>
    </li>)}</ul> : <p>No notes yet.</p>}</ReadState>
    <Open to={app.route}>Open Notes</Open>
  </>;
}

function fileKind(mime?: string) {
  if (mime?.startsWith('image/')) return 'Picture';
  if (mime?.startsWith('video/')) return 'Video';
  if (mime?.startsWith('audio/')) return 'Audio';
  if (mime === 'application/pdf') return 'PDF';
  if (mime?.startsWith('text/')) return 'Text';
  return 'File';
}

function NoteReference({ id }: { id: string }) {
  const sdk = useGateway(useSignedIn().token);
  const note = usePoll(() => getRecord(sdk, 'notes', id), 0);
  return <ReadState source={note}>{record => <Open to={`/apps/notes/records/${encodeURIComponent(id)}`}>{record.title || 'Untitled note'}</Open>}</ReadState>;
}

function MachineReference({ id }: { id: string }) {
  const sdk = useGateway(useSignedIn().token);
  const fleet = usePoll(() => viaSdk(() => sdk.call<components['schemas']['FleetView']>({ method: 'GET', path: '/v1/fleet' })), 0);
  return <ReadState source={fleet}>{data => {
    const member = data.members.find(item => item.id === id);
    return member ? <><p>{member.health}</p><Open to={thingPath(member.id)}>{member.name}</Open></> : <p>This machine is unavailable.</p>;
  }}</ReadState>;
}

function FileReference({ location }: { location: FileLocation }) {
  const { token } = useSignedIn();
  const file = usePoll(async () => {
    const parent = location.path.slice(0, location.path.lastIndexOf('/')) || '/';
    return (await new FilesApi(token).list(location.root, parent)).find(entry => entry.path === location.path);
  }, 0);
  return <ReadState source={file} empty="This file is unavailable.">{entry => <>
    {entry.mime?.startsWith('image/') && entry.size !== null && entry.size <= 5_000_000 && <Picture location={location} />}
    <Open to={fileLocationPath(location)}>{entry.name}</Open>
  </>}</ReadState>;
}

function Picture({ location: { root, path } }: { location: FileLocation }) {
  const { token } = useSignedIn();
  const [image, setImage] = useState<string>();
  useEffect(() => {
    let mounted = true;
    let url: string | undefined;
    const api = new FilesApi(token);
    void api.preview(root, path).then(async preview => {
      if (!mounted || preview.kind !== 'image' || !preview.inline_safe || preview.size > 5_000_000) return;
      const blob = await api.fetchBlob(root, path, true);
      if (!mounted) return;
      url = URL.createObjectURL(blob);
      setImage(url);
    }).catch(() => { /* The file link still opens if its preview is unavailable. */ });
    return () => {
      mounted = false;
      if (url) URL.revokeObjectURL(url);
    };
  }, [token, root, path]);
  return image ? <img className="home-card-picture" src={image} alt="" /> : null;
}

function FileCard() {
  const { token } = useSignedIn();
  const files = usePoll(async () => {
    const api = new FilesApi(token);
    const root = (await api.roots()).find(root => root.root.startsWith('home:'));
    if (!root) return undefined;
    const entries = (await api.list(root.root, root.path)).filter(entry => entry.type === 'file');
    return { root: root.root, entries: entries.sort((a, b) => (b.changed_at ?? b.mtime).localeCompare(a.changed_at ?? a.mtime)).slice(0, 3) };
  }, 0);
  return <>
    <ReadState source={files} empty="Your file folder is unavailable.">{({ root, entries }) => entries.length ? <ul>{entries.map(entry => <li key={entry.path}>
      <Open to={fileLocationPath({ root, path: entry.path })}>{entry.name}</Open> <span className="om-hint">{fileKind(entry.mime)}</span>
    </li>)}</ul> : <p>No files in your top-level folder.</p>}</ReadState>
    <Open to="/files">Open Files</Open>
  </>;
}

function AppButton({ app }: { app: Catalogue['availableApps'][number] }) {
  const { open, opening } = useOpenApp();
  const how = opening(app);
  return how.kind === 'no-page' || how.kind === 'not-running'
    ? <Open to={href.manage(app.id)}>{app.name ?? app.id}</Open>
    : <Button size="sm" variant="ghost" onClick={() => open(app)}>{app.name ?? app.id}</Button>;
}

function AppsCard({ catalogue }: { catalogue: Catalogue }) {
  return <>
    <ReadState source={catalogue.hub.apps}>{() => catalogue.availableApps.length ? <ul>{catalogue.availableApps.slice(0, 5).map(app => <li key={app.id}>
      <AppIcon app={{ id: app.id, name: app.name ?? app.id, icon: app.icon, category: app.category }} source="self-hosted" size={24} />
      <AppButton app={app} />
    </li>)}</ul> : <p>No installed apps are available.</p>}</ReadState>
    <Open to={byScreen.get('apps')?.path ?? href.market}>Open Apps</Open>
  </>;
}

function MapCard({ catalogue }: { catalogue: Catalogue }) {
  const sites = usePoll(() => viaSdk(catalogue.sdk.maps.sites), 0);
  const map = catalogue.allowedScreen('map');
  return <>
    <ReadState source={sites}>{places => places.length ? <ul>{places.slice(0, 3).map(place => <li key={place.id}>
      {map ? <Open to={`${map.path}?site=${encodeURIComponent(place.id)}`}>{place.name}</Open> : place.name}
    </li>)}</ul> : <p>No places have been added.</p>}</ReadState>
    {map && <Open to={map.path}>Open {map.title}</Open>}
  </>;
}

function Briefing({ catalogue }: { catalogue: Catalogue }) {
  const briefing = usePoll(() => viaSdk(() => catalogue.sdk.legacy.briefing(Intl.DateTimeFormat().resolvedOptions().timeZone)), 0);
  return <ReadState source={briefing}>{answer => <p>{answer.text || 'There is no briefing yet.'}</p>}</ReadState>;
}

function AgentsCard({ catalogue }: { catalogue: Catalogue }) {
  const agents = usePoll(() => viaSdk(() => catalogue.sdk.call<components['schemas']['AgentView'][]>({ method: 'GET', path: '/v1/agents' })), 0);
  return <ReadState source={agents}>{list => list.length ? <ul>{list.slice(0, 4).map(agent => <li key={agent.id}>
    {agent.id} · {agent.cancelled ? 'Cancelled' : agent.pending_approvals ? `${agent.pending_approvals} waiting for approval` : 'No approvals waiting'}
  </li>)}</ul> : <p>No agents have registered.</p>}</ReadState>;
}

function FeedCard({ catalogue }: { catalogue: Catalogue }) {
  const { sdk } = catalogue;
  const feed = usePoll(() => viaSdk(async () => {
    const { head } = await sdk.audit.verify();
    if (!head) return [];
    const { records } = await sdk.audit.list({ afterSeq: Math.max(0, head.seq - 4), limit: 4 });
    return records.slice().reverse();
  }), 0);
  return <><ReadState source={feed}>{records => records.length ? <ul>{records.map(record => <li key={record.seq}>
    <time dateTime={record.ts}>{new Date(record.ts).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}</time> {record.event}
  </li>)}</ul> : <p>No recent audit events.</p>}</ReadState><Open to={href.activity}>Open Activity</Open></>;
}

function AppSurface({ catalogue, surface }: { catalogue: Catalogue; surface: SurfaceCard }) {
  const path = surface.source.slice(4);
  const answer = usePoll(() => viaSdk(() => catalogue.sdk.call<Record<string, unknown>>({ method: 'GET', path })), 30_000);
  return <ReadState source={answer}>{reading => {
    const observed = typeof reading?.observed_at === 'string' ? Date.parse(reading.observed_at) : NaN;
    if (!Number.isFinite(observed)) return <p>No dated report is available.</p>;
    const value = reading.value ?? reading.label ?? reading.status;
    return <>
      <strong>{surface.title}</strong>
      {typeof value === 'string' || typeof value === 'number' ? <p>{value}</p> : <p>Open the app for this report.</p>}
      <p>Reported <time dateTime={new Date(observed).toISOString()}>{new Date(observed).toLocaleString()}</time></p>
    </>;
  }}</ReadState>;
}

export function starterCards(catalogue: Catalogue): { id: string; size: 'regular' | 'large' }[] {
  const starter = ['approvals', 'box-health', 'nodes', 'notes', 'files', 'map', 'apps'];
  return starter.filter(id => catalogue.cards.some(card => card.id === `sys:${id}`))
    .map(id => ({ id: `sys:${id}`, size: id === 'approvals' || id === 'map' ? 'large' : 'regular' }));
}

export function homeCardIcon(id: string) {
  const [kind, key] = id.split(':');
  const builtin = KINDS.find(item => item === key);
  const identity = (kind === 'sys' || kind === 'builtin') && key ? getAppIdentity(key) : undefined;
  if (identity) return <AppIcon app={{ id: identity.id, name: identity.name }} source="onemind" size={22} />;
  const icon = kind === 'sys' && builtin ? homeKinds[builtin].icon : kind === 'node' ? 'nodes' : kind === 'link' ? 'link' : 'apps';
  return <Icon name={icon} size={18} />;
}

export { briefOn };
