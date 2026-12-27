// SPDX-License-Identifier: Apache-2.0
import screen from '../../screens/map/screen';
// Map v0 (#653; dock slot 2 of the Atlas design, "The map"): the box, its nodes, the machines on them and every
// asset with a live value, on one plan of the owner's own place. Sites and floors on the left with layer switches
// and state filters; the plan (a metre grid, north up) or a list in the middle; the asset card on the right.
// Every value label prints its age. Read only: the Map never moves anything (D-027); a change is a request that
// waits in Approvals, made from the screen that owns the thing (Machines, Nodes).
import { lazy, Suspense, useEffect, useMemo, useState, type CSSProperties } from 'react';
import { Link, useSearchParams } from 'react-router';
import { type components } from '@onemind/sdk';
import { Button, EmptyState, FRESHNESS_GLYPH, PageHeader, StatusGlyph, TableScroll, type Freshness } from '@onemind/ui';
import { useFindDevices } from '../../apps/find/FindScreen';
import type { MachineRecord } from '../../api/types';
import { useHub } from '../../data/hub';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll, type Polled } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { counts, gridStep, labelOf, layerName, mapItems, planBounds, shortAge, type GeoSite, type MapItem } from './model';
import { MapData } from './MapData';
import { GoToTown } from './GoToTown';
import { PlaceOnMap, type PlaceTarget } from './PlaceOnMap';
import { Scenes } from './Scenes';
import { boxFix, readTwin, type Scene } from './twin';
import { DEVICE_ICON, useIntegrationDevices } from './devices';
import { useAssetStream, type AssetsState, type FeedState } from './useAssetStream';
import { useShell } from '../../shell/Shell';
import './map.css';

type Packs = components['schemas']['Packs'];
type View = 'street' | 'plan' | 'list';
const VIEW_LABEL: Record<View, string> = { street: 'Street map', plan: 'Plan', list: 'List' };
const StreetMap = lazy(() => import('./StreetMap'));

const STATE_WORD: Record<Freshness, string> = { live: 'Fresh', stale: 'Stale', offline: 'Offline', unknown: 'Unknown' };
const FEED_WORD: Record<FeedState, string> = {
  off: 'No live feed in demo mode',
  connecting: 'Connecting to the live feed…',
  live: 'Live',
  reconnecting: 'Reconnecting… showing the last values received',
  denied: 'This account may not read asset values',
  unavailable: 'Live feed unavailable; showing nodes and machines only',
};
/** What the hub said about its own asset values in stream.snapshot (core fanout.py AssetState). */
const ASSETS_WORD: Record<Exclude<AssetsState, 'ready'>, string> = {
  pending: 'Asset values pending: the hub is still waiting for its message bus',
  off: 'Asset values are off on this hub',
  error: 'Asset values unavailable: the hub could not read them',
};

/** The header line: the connection first, then, once connected, the hub's own asset state. */
function feedWord(feed: FeedState, assets: AssetsState | undefined): string {
  if (feed === 'live' && assets && assets !== 'ready') return ASSETS_WORD[assets];
  return FEED_WORD[feed];
}

export function MapScreen() {
  const { token, mock } = useSignedIn();
  const sdk = useGateway(token);
  const sites = usePoll(() => mock ? Promise.resolve([] as GeoSite[]) : viaSdk(sdk.maps.sites), 60_000);
  const placement = useMapPlacement();
  const [params] = useSearchParams();
  const initialSite = params.get('site') ?? undefined;
  return <OneMap key={initialSite} sites={sites} placement={placement} initialSite={initialSite} />;
}

export function useMapPlacement() {
  const { token, api, mock, waiting } = useSignedIn();
  const sdk = useGateway(token);
  const stream = useAssetStream(sdk, !mock, token ? undefined : waiting);
  // Owner-placed positions and the box's own GNSS fix are separate from live asset reports.
  const twin = usePoll(() => (mock ? Promise.resolve([]) : readTwin(sdk)), 60_000);
  const position = usePoll(async () => (mock || !api.position ? undefined : api.position()), 60_000);
  return { ...stream, twin, position };
}

/** Shared interactive map for the full screen and the Overview card. */
export function OneMap({ sites, placement, initialSite, compact = false, placeHref }: {
  sites: Polled<GeoSite[]>;
  placement: ReturnType<typeof useMapPlacement>;
  initialSite?: string;
  compact?: boolean;
  placeHref?: (id: string) => string;
}) {
  const { token, api, mock } = useSignedIn();
  const hub = useHub();
  const sdk = useGateway(token);
  const packs = usePoll(() => (mock ? Promise.resolve(undefined) : viaSdk(() => sdk.call<Packs>({ method: 'GET', path: '/v1/map/packs' }))), 300_000);
  const machines = usePoll(async () => (api.machines ? api.machines() : ([] as MachineRecord[])), 15_000);
  const { values, feed, assets, twin, position } = placement;
  const joined = useIntegrationDevices();
  const find = useFindDevices();
  const devices = find.enabled && !find.view.error ? find.view.data?.devices : undefined;
  const pro = useShell().view === 'pro';
  const { account, principal } = useSignedIn();
  const isOwner = (account?.role ?? principal?.role) === 'owner';
  const fix = boxFix(position.data);

  const [siteId, setSiteId] = useState(initialSite);
  const [floor, setFloor] = useState<string>();
  const [hidden, setHidden] = useState<ReadonlySet<string>>(new Set());
  const [states, setStates] = useState<ReadonlySet<Freshness>>(new Set());
  const [preferredView, setView] = useState<View>();
  const [packId, setPackId] = useState<string>();
  const [showSites, setShowSites] = useState(true);
  const [params] = useSearchParams();
  // /map?data=1 (the setup's "Add map data") opens the Map data panel straight away.
  const [dataOpen, setDataOpen] = useState(() => params.get('data') === '1');
  const [attempt, setAttempt] = useState(0);
  const [selected, setSelected] = useState<string>();
  const [placing, setPlacing] = useState<PlaceTarget>();
  const [focus, setFocus] = useState<[number, number]>();

  // No pack installed is said out loud, with the way to fix it, instead of leaving a blank map. A list that
  // could not be read counts the same: Map data says why and offers to try again (it must never hide the way in).
  const packsFailed = !mock && packs.data === undefined && packs.error !== undefined;
  const noPacks = !mock && ((packs.data !== undefined && packs.data.packs.length === 0) || packsFailed);
  const showData = !compact && !mock && (packs.data !== undefined || packsFailed) && dataOpen;
  // Open by itself on a box with no map data, and stay open so a filed request keeps showing its progress.
  useEffect(() => { if (noPacks && !compact) setDataOpen(true); }, [noPacks, compact]);
  const archive = packs.data?.packs.find((p) => p.id === packId) ?? packs.data?.packs[0];
  const view = archive ? (preferredView ?? 'street') : preferredView === 'list' ? 'list' : 'plan';
  const site = siteId === undefined ? sites.data?.[0] : sites.data?.find(s => s.id === siteId);
  const missingPlace = siteId !== undefined && !site;
  function selectPlace(id: string) {
    setSiteId(id);
    setFloor(undefined);
    setSelected(undefined);
  }
  const all = useMemo(() => mapItems({
    now: hub.now, nodes: hub.nodes.data ?? [], nodeStatus: hub.nodeStatus, hubNodeId: hub.instance.data?.hub_node_id,
    machines: machines.data ?? [], assets: values, site, devices, integrationDevices: joined.data, twin: twin.data, boxFix: fix,
  }), [hub.now, hub.nodes.data, hub.nodeStatus, hub.instance.data, machines.data, values, site, devices, joined.data, twin.data, position.data]); // eslint-disable-line react-hooks/exhaustive-deps

  const layers = useMemo(() => {
    const byLayer = new Map<string, number>();
    for (const it of all) byLayer.set(it.layer, (byLayer.get(it.layer) ?? 0) + 1);
    return [...byLayer].sort(([a], [b]) => (a === 'node' ? -1 : b === 'node' ? 1 : a === 'machine' ? -1 : b === 'machine' ? 1 : a.localeCompare(b)));
  }, [all]);
  const shown = all.filter((it) => !hidden.has(it.layer) && (states.size === 0 || states.has(it.state)));
  const onPlan = shown.filter((it) => it.place && (!floor || it.place.frame === floor));
  const shelf = shown.filter((it) => view === 'street' ? !it.coordinate : !it.place);
  const anchor = site?.anchors[0];
  const center: [number, number] | undefined = focus ?? (anchor && [anchor.lon, anchor.lat]);
  const points = view === 'street' ? [
    ...(showSites ? (sites.data ?? []).flatMap((place) => {
      const a = place.anchors[0];
      return a && Math.abs(a.lat) <= 85.051129 ? [{
        id: `site:${place.id}`, coordinate: [a.lon, a.lat] as [number, number],
        label: placeHref ? <Link className="dash-map-marker" to={placeHref(place.id)}>{place.name}</Link>
          : <button type="button" className="dash-map-marker" aria-pressed={site?.id === place.id}
            onClick={() => selectPlace(place.id)}>{place.name}</button>,
      }] : [];
    }) : []),
    ...shown.flatMap((item) => item.coordinate && (!floor || item.place?.frame === floor) ? [{
      id: item.key, coordinate: item.coordinate,
      label: <Marker item={item} selected={selected === item.key} onSelect={setSelected} />,
    }] : []),
  ] : [];
  const trails = view === 'street' ? shown.flatMap((item) => item.trail && item.trail.length > 1 ? [{ id: item.key, line: item.trail }] : []) : [];
  const filteredOut = all.length - shown.length;
  const otherFloors = floor ? shown.filter((it) => it.place && it.place.frame !== floor).length : 0;
  const tally = counts(all);
  const current = all.find((it) => it.key === selected);
  const toggle = <T,>(set: ReadonlySet<T>, v: T) => { const n = new Set(set); if (n.has(v)) n.delete(v); else n.add(v); return n; };
  const showScene = (scene: Scene) => {
    setSiteId(scene.site_id ?? undefined); setFloor(scene.floor_id ?? undefined); setSelected(undefined); setFocus(undefined);
    setHidden(new Set(scene.hidden_layers)); setStates(new Set(scene.states)); setShowSites(scene.show_sites);
    setPackId(scene.pack_id ?? undefined);
    setView(scene.view === 'street' && !(packs.data?.packs.length) ? undefined : scene.view);
  };
  const boxItem = all.find((it) => it.box);
  const placeTarget = (it: MapItem): PlaceTarget | undefined => it.placeKey ? { key: it.placeKey, name: it.name, placed: twin.data?.some((p) => p.key === it.placeKey) === true } : undefined;
  const loading = hub.nodes.data === undefined && !hub.nodes.error;
  // "Nothing reported" is said only when it is known: the feed delivered a complete snapshot from a ready hub
  // and the node list was read. Otherwise the screen says what it is still waiting for, or what failed.
  const knownEmpty = !hub.nodes.error && feed === 'live' && assets === 'ready';
  const nothingYet = (): string => {
    if (knownEmpty) return 'No assets yet. Nodes, machines and devices appear here as soon as they report.';
    if (hub.nodes.error) return `Could not read the nodes: ${hub.nodes.error.message}`;
    if (feed === 'off') return 'No live feed in demo mode, so no asset values.';
    if (feed === 'connecting' || feed === 'reconnecting') return 'Waiting for the live feed before saying what is here.';
    if (feed === 'denied' || feed === 'unavailable') return `${FEED_WORD[feed]}.`;
    return `${assets && assets !== 'ready' ? ASSETS_WORD[assets] : 'The hub did not say whether asset values are available'}.`;
  };

  const plan = site ? <Plan site={site} items={onPlan} selected={selected} onSelect={setSelected} /> : sites.error ? null : sites.data === undefined ? (
    <p role="status">Loading places…</p>
  ) : (
    <EmptyState icon="map" title="Draw your first place">
      <p>A place is a plan in metres fixed to the earth by three surveyed points. Once one exists, everything that reports a position shows up on it. Until then, what this box knows is listed below.</p>
    </EmptyState>
  );

  const placePicker = sites.data && (sites.data.length > 1 || (missingPlace && sites.data.length > 0)) && (
    <label className="dash-map-site">Place
      <select value={site?.id ?? siteId} onChange={e => selectPlace(e.target.value)}>
        {missingPlace && <option value={siteId} disabled>Unavailable place</option>}
        {sites.data.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
      </select>
    </label>
  );
  const viewPicker = !missingPlace && (
    <div className="dash-map-views" role="group" aria-label="View">
      {(archive ? ['street', 'plan', 'list'] as const : ['plan', 'list'] as const).map(v => (
        <button key={v} type="button" aria-pressed={view === v} onClick={() => setView(v)}>{VIEW_LABEL[v]}</button>
      ))}
    </div>
  );
  const feedStatus = <span className={`dash-map-feed dash-map-feed-${feed === 'live' && assets && assets !== 'ready' ? 'unavailable' : feed}`} role="status">{feedWord(feed, assets)}</span>;

  return (
    <div className={compact ? 'dash-map dash-map-compact' : 'dash-map'}>
      {compact ? <div className="dash-map-compact-toolbar">
        {placePicker}
        {viewPicker}
        {feedStatus}
        <Link to={site ? `/map?site=${encodeURIComponent(site.id)}` : '/map'}>Open full map</Link>
        {noPacks && <Link to="/map">Add map data</Link>}
      </div> : <PageHeader title={screen.title} lede={<>
        {site?.name ?? (missingPlace ? 'Selected place' : 'No place drawn yet')} · {all.length} {all.length === 1 ? 'item' : 'items'}
        {' · '}{feedStatus}
      </>} actions={<>
        {viewPicker}
        {pro && <Link className="om-btn om-btn-secondary" to="/world">Map sources</Link>}
        {!mock && (packs.data !== undefined || packsFailed) && (
          <Button aria-pressed={showData} aria-controls="map-data" onClick={() => setDataOpen((v) => !v)}>Map data</Button>
        )}
      </>} />}
      {showData && <div id="map-data"><MapData sdk={sdk} packs={packs} /></div>}
      <div className={`dash-map-body${current ? ' has-card' : ''}`}>
        {!compact && <aside className="dash-map-rail" aria-label="Places, layers and states">
          {placePicker}
          {site && (
            <section>
              <h2>Floors and areas</h2>
              <ul className="dash-map-floors">
                <li><button type="button" aria-pressed={!floor} onClick={() => setFloor(undefined)}>{site.name}<span>{all.filter((it) => it.place).length}</span></button></li>
                {(site.floors ?? []).map((f) => (
                  <li key={f.id}>
                    <button type="button" aria-pressed={floor === f.id} onClick={() => setFloor(f.id)}>{f.name}<span>{all.filter((it) => it.place?.frame === f.id).length}</span></button>
                    {(site.areas ?? []).filter((a) => a.floor_id === f.id).map((a) => <p key={a.id} className="dash-map-area">{a.name}</p>)}
                  </li>
                ))}
                {(site.areas ?? []).filter((a) => !a.floor_id).map((a) => <li key={a.id}><p className="dash-map-area">{a.name}</p></li>)}
              </ul>
            </section>
          )}
          <section>
            <h2>Layers</h2>
            {layers.length === 0 ? <p className="om-note">{knownEmpty ? 'Nothing has reported yet.' : nothingYet()}</p> : (
              <ul className="dash-map-layers">
                {layers.map(([layer, n]) => (
                  <li key={layer}>
                    <label>
                      <input type="checkbox" role="switch" checked={!hidden.has(layer)} onChange={() => setHidden(toggle(hidden, layer))} />
                      {layerName(layer)} <span>{n}</span>
                    </label>
                  </li>
                ))}
              </ul>
            )}
            {view === 'street' && !!sites.data?.length && (
              <label className="dash-map-site-layer">
                <input type="checkbox" role="switch" checked={showSites} onChange={(e) => setShowSites(e.target.checked)} />
                Sites
              </label>
            )}
            {archive ? (
              packs.data && packs.data.packs.length > 1 && (
                <label className="dash-map-site">Offline region
                  <select value={archive.id} onChange={(e) => setPackId(e.target.value)}>
                    {packs.data.packs.map((p) => <option key={p.id} value={p.id}>{p.region}</option>)}
                  </select>
                </label>
              )
            ) : <p className="om-note dash-map-base">{baseMapNote(packs.data, packs.error?.status, mock)}</p>}
          </section>
          <section>
            <h2>State</h2>
            <div className="dash-map-states">
              {(['live', 'stale', 'offline', 'unknown'] as const).filter((s) => s !== 'unknown' || tally.unknown > 0).map((s) => (
                <button key={s} type="button" aria-pressed={states.has(s)} className={`dash-map-state is-${s}`} onClick={() => setStates(toggle(states, s))}>
                  <StatusGlyph kind={FRESHNESS_GLYPH[s]} size={14} /> {STATE_WORD[s]} {tally[s]}
                </button>
              ))}
            </div>
            <p className="om-note">Each item counts once. The shape tells the state, not only the colour.</p>
          </section>
          {isOwner && boxItem && !boxItem.coordinate && !boxItem.place && twin.data !== undefined && (
            <section aria-label="Place your box">
              <h2>Your box</h2>
              <p className="om-note">Your box is not on the map yet. Say where it is and the box and the machines on it appear here.</p>
              <Button variant="primary" size="sm" onClick={() => setPlacing(placeTarget(boxItem))}>Place your box…</Button>
            </section>
          )}
          {!mock && <GoToTown sdk={sdk} onGo={(lon, lat) => { setFocus([lon, lat]); if (archive) setView('street'); }} />}
          {!mock && <Scenes sdk={sdk} onShow={showScene}
            current={{ siteId: site?.id, floor, view, packId: archive?.id, hidden, states, showSites }} />}
        </aside>}

        <section className="dash-map-main" aria-label={VIEW_LABEL[view]}>
          {missingPlace ? <p role="status">{sites.loading ? 'Loading the selected place…' : 'This place is unavailable.'}</p>
            : loading ? <p role="status">Loading the box and its nodes…</p> : view !== 'list' ? (
            <>
              {view === 'street' && archive ? (
                <Suspense fallback={plan}>
                  <StreetMap key={`${archive.id}:${archive.sha256}:${center?.join(',') ?? ''}:${attempt}`}
                    sdk={sdk} packId={archive.id} sha256={archive.sha256} center={center} points={points} trails={trails} fallback={plan} scrollZoom={!compact}
                    unavailable={<EmptyState icon="map" title="The map could not load" action={<>
                      {compact ? <Link className="om-btn om-btn-primary" to="/map?data=1">Add map data</Link>
                        : <button type="button" className="om-btn om-btn-primary" onClick={() => setDataOpen(true)}>Add map data</button>}
                      <button type="button" className="om-btn om-btn-secondary" onClick={() => setAttempt((n) => n + 1)}>Try again</button>
                      {view === 'street' && <button type="button" className="om-btn om-btn-ghost" onClick={() => setView('plan')}>Show the plan</button>}
                    </>}>
                      <p>This box could not read the map tiles of {archive.region}. Add a map for your area, or try again.</p>
                    </EmptyState>} />
                </Suspense>
              ) : plan}
              {(filteredOut > 0 || otherFloors > 0) && (
                <p className="om-note" role="status">
                  {filteredOut > 0 && `${filteredOut} hidden by the layer and state filters. `}
                  {otherFloors > 0 && `${otherFloors} placed on other floors.`}
                </p>
              )}
              <section className="dash-map-shelf" aria-label="Not on the plan yet">
                <h2>Not on the plan yet <span>{shelf.length}</span></h2>
                {shelf.length === 0 ? <p className="om-note">{all.length === 0 ? nothingYet() : filteredOut > 0 ? 'Nothing unplaced passes the filters.' : 'Everything shown is placed.'}</p> : (
                  <ul>{shelf.map((it) => <li key={it.key}><Marker item={it} selected={selected === it.key} onSelect={setSelected} /></li>)}</ul>
                )}
              </section>
            </>
          ) : (
            <ItemList items={shown} empty={all.length === 0 ? nothingYet() : 'Nothing passes the layer and state filters.'} selected={selected} onSelect={setSelected} />
          )}
          {sites.error && <p className="om-note" role="alert">Could not read places: {sites.error.message}{sites.data ? ' Showing the places last read.' : ''}</p>}
        </section>

        {current && <AssetCard item={current} pro={pro} onClose={() => setSelected(undefined)}
          onPlace={isOwner && !mock ? () => setPlacing(placeTarget(current)) : undefined} />}
      </div>
      {placing && <PlaceOnMap sdk={sdk} target={placing} onClose={() => setPlacing(undefined)} onChanged={() => void twin.reload()} />}
    </div>
  );
}

function baseMapNote(packs: Packs | undefined, status: number | undefined, mock: boolean): string {
  if (status === 503) return 'Offline maps are not set up or cannot be read on this box.';
  if (status !== undefined) return 'Could not read offline map packs.';
  if (packs) return 'No offline map packs are installed. Open Map data to add a region or import a map file.';
  return mock ? 'No offline map in demo mode.' : 'Checking for offline map packs…';
}

function Marker({ item, selected, onSelect, style }: { item: MapItem; selected: boolean; onSelect: (k: string) => void; style?: CSSProperties }) {
  return (
    <button type="button" className={`dash-map-marker is-${item.state}${item.simulated ? ' is-simulated' : ''}${item.box ? ' is-box' : ''}`}
      aria-pressed={selected} style={style} onClick={() => onSelect(item.key)}>
      <StatusGlyph kind={FRESHNESS_GLYPH[item.state]} size={14} />
      {item.deviceType && <span className="dash-map-device" aria-hidden="true" data-no-value="">
        {DEVICE_ICON[item.deviceType]}
        {item.heading != null && <span className="dash-map-heading" data-heading={Math.round(item.heading)} style={{ transform: `rotate(${item.heading}deg)` }}>↑</span>}
      </span>}
      <span className="dash-map-label" data-map-label="">{labelOf(item)}</span>
      {item.simulated && <span className="dash-map-tag">simulated</span>}
      <span className="om-visually-hidden">, {STATE_WORD[item.state]}</span>
    </button>
  );
}

function Plan({ site, items, selected, onSelect }: { site: GeoSite; items: MapItem[]; selected?: string; onSelect: (k: string) => void }) {
  const b = planBounds(site, items);
  const w = b.maxX - b.minX, h = b.maxY - b.minY;
  const step = gridStep(Math.max(w, h));
  const lines: number[] = [];
  for (let v = Math.ceil(b.minX / step) * step; v <= b.maxX; v += step) lines.push(v);
  const rows: number[] = [];
  for (let v = Math.ceil(b.minY / step) * step; v <= b.maxY; v += step) rows.push(v);
  // North up: y grows northwards in the site frame and downwards on screen.
  const left = (x: number) => `${((x - b.minX) / w) * 100}%`;
  const top = (y: number) => `${((b.maxY - y) / h) * 100}%`;
  return (
    <div className="dash-map-plan" role="region" aria-label={`Plan of ${site.name}`}>
      <svg viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" aria-hidden="true">
        {items.map((it) => it.trailPlan && it.trailPlan.length > 1 && (
          <polyline key={`trail${it.key}`} className="dash-map-trail" data-trail={it.key}
            points={it.trailPlan.map((p) => `${p.x - b.minX},${b.maxY - p.y}`).join(' ')} />
        ))}
        {lines.map((x) => <line key={`x${x}`} x1={x - b.minX} x2={x - b.minX} y1={0} y2={h} />)}
        {rows.map((y) => <line key={`y${y}`} y1={b.maxY - y} y2={b.maxY - y} x1={0} x2={w} />)}
      </svg>
      {site.anchors.map((a, i) => <span key={i} className="dash-map-anchor" style={{ left: left(a.x), top: top(a.y) }} title="Surveyed point" data-no-value="" />)}
      {items.map((it) => <Marker key={it.key} item={it} selected={selected === it.key} onSelect={onSelect} style={{ left: left(it.place!.x), top: top(it.place!.y) }} />)}
      <span className="dash-map-north" aria-label="North is up">N ↑</span>
      <span className="dash-map-scale">Grid {step} m</span>
      {items.length === 0 && <p className="dash-map-plan-empty om-note">Nothing on this plan reports a position yet.</p>}
    </div>
  );
}

function ItemList({ items, empty, selected, onSelect }: { items: MapItem[]; empty: string; selected?: string; onSelect: (k: string) => void }) {
  if (items.length === 0) return <p className="om-note">{empty}</p>;
  return (
    <TableScroll label="Things on the map"><table className="dash-map-list">
      <thead><tr><th scope="col">Name</th><th scope="col">Layer</th><th scope="col">State</th><th scope="col">Value</th><th scope="col">Age</th><th scope="col">Place</th></tr></thead>
      <tbody>
        {items.map((it) => (
          <tr key={it.key} className={selected === it.key ? 'is-selected' : undefined}>
            <th scope="row"><button type="button" onClick={() => onSelect(it.key)}>{it.name}</button></th>
            <td>{layerName(it.layer)}</td>
            <td><StatusGlyph kind={FRESHNESS_GLYPH[it.state]} size={14} /> {STATE_WORD[it.state]}</td>
            <td>{it.value ?? '—'}</td>
            <td>{shortAge(it.age)}</td>
            <td>{it.place ? `${it.place.x.toFixed(1)} m, ${it.place.y.toFixed(1)} m` : 'Not placed'}</td>
          </tr>
        ))}
      </tbody>
    </table></TableScroll>
  );
}

const PLACED_WORD = { owner: 'Placed by you, not measured.', gnss: 'Read from the GNSS receiver on the box.', host: 'Shown where the node it runs on is.' } as const;

function AssetCard({ item, pro, onClose, onPlace }: { item: MapItem; pro: boolean; onClose: () => void; onPlace?: () => void }) {
  return (
    <aside className="dash-map-card" aria-label={`${item.name} details`}>
      <header>
        <h2>{item.name}</h2>
        <button type="button" className="dash-map-close" aria-label="Close details" onClick={onClose}>×</button>
      </header>
      <p className="om-note">{layerName(item.layer)}{item.box ? ' · the box' : ''}{item.node ? ` · on ${item.node}` : ''}</p>
      <p className={`dash-map-state is-${item.state}`}>
        <StatusGlyph kind={FRESHNESS_GLYPH[item.state]} size={14} /> {STATE_WORD[item.state]} · {shortAge(item.age)}
        {item.simulated && <span className="dash-map-tag">simulated</span>}
      </p>
      {item.fields.length > 0 && (
        <dl className="dash-map-fields">
          {item.fields.map((f, i) => (
            <div key={`${f.field}${i}`}><dt>{f.field}</dt><dd>{f.value} · {shortAge(f.age)}{f.quality === 'simulated' ? ' · simulated' : ''}</dd></div>
          ))}
        </dl>
      )}
      {item.placedBy && <p className="om-note">{PLACED_WORD[item.placedBy]}</p>}
      {/* The receiver's fix is not the owner's to override; everything else the owner can place or move. */}
      {onPlace && item.placeKey && item.placedBy !== 'gnss' && (
        <Button size="sm" variant="secondary" onClick={onPlace}>{item.placedBy === 'owner' ? 'Move on the map…' : 'Place on the map…'}</Button>
      )}
      <p>{item.place ? `Placed at ${item.place.x.toFixed(1)} m east, ${item.place.y.toFixed(1)} m north on ${item.place.frame}.` : `Not on the plan yet. ${item.unplaced ?? ''}`}</p>
      <p className="om-note">Read only. The Map never moves anything; changes are requests that wait in Approvals for a person.</p>
      {/* Nodes and Machines are Pro screens (shell/roles.ts): no link a guest or child would only bounce off. */}
      {item.link && pro && <Link to={item.link}>{item.kind === 'machine' ? 'Open Machines' : item.kind === 'node' ? 'Open Nodes' : 'Open'}</Link>}
    </aside>
  );
}
