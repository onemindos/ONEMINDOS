// SPDX-License-Identifier: Apache-2.0
import { lazy, Suspense } from 'react';
import type { components } from '@onemind/sdk';
import { Button, Card, PageHeader } from '@onemind/ui';
import { Link, useNavigate } from 'react-router';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { selectSpace, spaceCapacity, type Space } from '../../shell/spaces/model';
import { useOptionalSpacesController } from '../../shell/spaces/SpacesController';
import { useSpacesDesktop } from '../../shell/spacesDesktop';
import { WorldSources } from '../WorldSources';
import type { Coordinate } from '../map/StreetMap';
import '../map/map.css';

const StreetMap = lazy(() => import('../map/StreetMap'));
const preset: Space = {
  id: 'intelligence-workspace', name: 'Intelligence', kind: 'panels', place_id: null,
  layout: 'main-two', split: 0.58, wallpaper: 'signal',
  slots: ['intelligence-workspace', 'intelligence-map', 'feed'].map(id => ({ tabs: [id], active_tab: 0 })),
};

function OpenIntelligenceWorkspace() {
  const { enabled } = useSpacesDesktop();
  const store = useOptionalSpacesController();
  const navigate = useNavigate();
  if (!enabled || !store?.doc || store.error || store.doc.active_space_id === preset.id) return null;
  if (store.doc.spaces.length >= spaceCapacity(store.doc) && !store.doc.spaces.some(space => space.id === preset.id)) {
    return <p className="om-hint">Remove a Space to make room for Intelligence.</p>;
  }
  return <Button size="sm" variant="secondary" onClick={() => {
    store.update(doc => {
      if (doc.spaces.some(space => space.id === preset.id)) return selectSpace(doc, preset.id);
      if (doc.spaces.length >= spaceCapacity(doc)) return doc;
      return { ...doc, active_space_id: preset.id, spaces: [...doc.spaces, preset] };
    });
    navigate('/spaces');
  }}>Open Intelligence workspace</Button>;
}

export function IntelligenceWorkspace() {
  const { mock, token } = useSignedIn();
  return <div className="dash-stack">
    <PageHeader title="Intelligence" actions={!mock && <OpenIntelligenceWorkspace />} />
    {mock ? <p>Connect to a hub to read its sources.</p> : <WorldSources key={token} readOnly />}
  </div>;
}

export function IntelligenceMap() {
  const { mock, token } = useSignedIn();
  return mock ? <Card title="OneMap"><p>Connect to a hub to see its map.</p></Card> : <HubMap key={token} token={token} />;
}

function HubMap({ token }: { token: string }) {
  const sdk = useGateway(token);
  const sites = usePoll(() => viaSdk(sdk.maps.sites), 60_000);
  const packs = usePoll(() => viaSdk(() => sdk.call<components['schemas']['Packs']>({
    method: 'GET', path: '/v1/map/packs',
  })), 300_000);
  const pack = packs.error ? undefined : packs.data?.packs[0];
  const places = sites.error ? [] : sites.data ?? [];
  const points = places.flatMap(site => {
    const anchor = site.anchors.find(({ lat, lon }) => Number.isFinite(lat) && Math.abs(lat) <= 85.051129
      && Number.isFinite(lon) && Math.abs(lon) <= 180);
    return anchor ? [{
      id: site.id, coordinate: [anchor.lon, anchor.lat] satisfies Coordinate,
      label: <Link to={`/map?site=${encodeURIComponent(site.id)}`}>{site.name}</Link>,
    }] : [];
  });
  const placeList = places.length > 0 && <ul>{places.map(site => (
    <li key={site.id}><Link to={`/map?site=${encodeURIComponent(site.id)}`}>{site.name}</Link></li>
  ))}</ul>;
  return <Card className="dash-map-compact" title="OneMap" aside={<Link to="/map">Open full map</Link>}>
    {sites.error && <p role="status">Could not load places.</p>}
    {packs.loading ? <p role="status">Checking for offline maps…</p>
      : !pack ? <><p role="status">{packs.error ? 'Offline map data is unavailable.' : 'No offline map is installed.'}</p>{placeList}</>
      : <Suspense fallback={placeList}>
        <StreetMap key={pack.id} sdk={sdk} packId={pack.id} sha256={pack.sha256} points={points}
          fallback={placeList} unavailable={<><p role="status">Could not open the offline map.</p>{placeList}</>} scrollZoom={false} />
      </Suspense>}
  </Card>;
}
