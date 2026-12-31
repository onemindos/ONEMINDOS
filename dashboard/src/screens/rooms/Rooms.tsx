// SPDX-License-Identifier: Apache-2.0
import { Card, freshness, PageHeader } from '@onemind/ui';
import type { OneMind } from '@onemind/sdk';
import { useGateway, viaSdk } from '../../lib/gateway';
import { useNow, usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { DEVICE_TYPE_NAME, type IntegrationDevice } from '../../pages/map/devices';
import { ASSET_LIMITS, ageOf, shortAge, valueText, type AssetValues, type Datapoint, type GeoSite } from '../../pages/map/model';
import { useAssetStream } from '../../pages/map/useAssetStream';
import { Load } from '../../pages/parts';

const READING_LABELS: Readonly<Record<string, string>> = {
  temperature: 'Temperature', humidity: 'Humidity', door: 'Door', light: 'Light',
};

function record(value: unknown): Record<string, unknown> | undefined {
  return value && typeof value === 'object' ? value as Record<string, unknown> : undefined;
}

function roomKey(site: string, area: string) {
  return `${site}/${area}`;
}

function placeDevices(devices: IntegrationDevice[], values: AssetValues, knownRooms: Set<string>) {
  const groups = new Map<string, IntegrationDevice[]>();
  for (const device of devices) {
    let key = '';
    for (const kind of new Set(['device', device.type])) {
      const dp = values.get(`${kind}.${device.id}.state`)?.datapoint;
      const source = record(dp && 'source' in dp ? dp.source : undefined);
      // Only the gateway's surveyed position has an explicit room. A GPS fix or a device state cannot assign one.
      const area = record(dp?.value)?.area_id;
      if (source?.kind === 'gateway' && source.id === 'geo' && dp?.pose && typeof area === 'string') {
        const candidate = roomKey(dp.pose.frame, area);
        if (knownRooms.has(candidate)) key = candidate;
        break;
      }
    }
    const group = groups.get(key) ?? [];
    group.push(device);
    groups.set(key, group);
  }
  return groups;
}

function readingAge(dp: Datapoint, now: number) {
  const age = ageOf(dp.time, now);
  const detail = age === null ? 'time unavailable' : age < 5 ? 'reported just now' : `reported ${shortAge(age)} ago`;
  const state = freshness(age ?? Number.NaN, ASSET_LIMITS);
  if (state === 'offline') return `${detail} · Offline`;
  if (state === 'stale' || dp.quality === 'stale') return `${detail} · Stale`;
  return dp.quality === 'live' && state === 'live' ? detail : `${detail} · Freshness unknown`;
}

function RoomDevices({ devices, values, now }: { devices: IntegrationDevice[]; values: AssetValues; now: number }) {
  if (!devices.length) return <p>No joined devices assigned here.</p>;
  return <ul className="dash-stack">{devices.map(device => {
    const age = ageOf(device.updated_at, now);
    return <li key={device.id}>
      <strong>{device.name}</strong>
      <div>{[DEVICE_TYPE_NAME[device.type], device.integration_id, device.health === 'offline' ? 'Offline' : device.health,
        device.battery != null ? `Battery ${device.battery}%` : undefined,
        age === null ? 'Update time unavailable' : age < 5 ? 'Updated just now' : `Updated ${shortAge(age)} ago`].filter(Boolean).join(' · ')}</div>
      {Object.entries(READING_LABELS).map(([field, label]) => {
        const dp = ['device', device.type]
          .map(kind => values.get(`${kind}.${device.id}.${field}`)?.datapoint)
          .filter((item): item is Datapoint => {
            const source = record(item && 'source' in item ? item.source : undefined);
            return !!item && source?.id === device.integration_id && item.quality !== 'simulated'
              && ['string', 'boolean', 'number'].includes(typeof item.value);
          })
          .sort((a, b) => (ageOf(a.time, now) ?? Infinity) - (ageOf(b.time, now) ?? Infinity))[0];
        if (!dp) return null;
        return <div key={field}>{label} {valueText(dp)} · {readingAge(dp, now)}</div>;
      })}
    </li>;
  })}</ul>;
}

function RoomsList({ sites, joined, sdk }: { sites: GeoSite[]; joined: IntegrationDevice[]; sdk: OneMind }) {
  const stream = useAssetStream(sdk, true);
  const devices = joined.filter(device => !device.simulated);
  const now = useNow(5000);
  const knownRooms = new Set(sites.flatMap(site => (site.areas ?? []).map(area => roomKey(site.id, area.id))));
  // A reconnect can keep a previous snapshot. Wait for a verified snapshot before drawing placements or readings.
  const ready = stream.feed === 'live' && stream.assets === 'ready';
  const values: AssetValues = ready ? stream.values : new Map();
  const groups = placeDevices(devices, values, knownRooms);
  const unassigned = groups.get('') ?? [];
  return <>
    {knownRooms.size === 0 && <p>No rooms are defined on this hub. Rooms come from areas saved for a site.</p>}
    {!ready && <p role="status">{stream.feed === 'connecting' || stream.feed === 'reconnecting' || stream.assets === 'pending'
      ? 'Connecting to the hub’s asset readings.' : 'Room assignments and readings are unavailable.'}</p>}
    {sites.filter(site => site.areas?.length).map(site => <section key={site.id} className="dash-stack" aria-label={site.name}>
      <h2>{site.name}</h2>
      {site.areas?.map(area => {
        const floor = site.floors?.find(item => item.id === area.floor_id);
        return <Card key={area.id} title={area.name} level={3} subtitle={floor?.name}>
          {ready
            ? <RoomDevices devices={groups.get(roomKey(site.id, area.id)) ?? []} values={values} now={now} />
            : <p>Room assignments unavailable.</p>}
        </Card>;
      })}
    </section>)}
    {unassigned.length > 0 && <Card title={ready ? 'Unassigned devices' : 'Joined devices'}>
      <RoomDevices devices={unassigned} values={values} now={now} />
    </Card>}
    {devices.length === 0 && <p>No joined devices.</p>}
  </>;
}

function LiveRooms({ token }: { token: string }) {
  const sdk = useGateway(token);
  const sites = usePoll(() => viaSdk(sdk.maps.sites), 60_000);
  const devices = usePoll(() => viaSdk(sdk.integrationDevices.list), 10_000);
  return <Load res={sites.error ? { ...sites, data: undefined } : sites} what="rooms">{places =>
    <Load res={devices.error ? { ...devices, data: undefined } : devices} what="joined devices">{rows =>
      <RoomsList sites={places} joined={rows} sdk={sdk} />
    }</Load>
  }</Load>;
}

export default function Rooms() {
  const { token, mock } = useSignedIn();
  return <div className="dash-stack">
    <PageHeader title="Rooms" />
    {mock ? <p>Sign in to your box to see rooms and joined devices.</p> : <LiveRooms key={token} token={token} />}
  </div>;
}
