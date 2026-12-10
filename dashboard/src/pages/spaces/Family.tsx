// SPDX-License-Identifier: Apache-2.0
import { Link, useSearchParams } from 'react-router';
import { PageHeader } from '@onemind/ui';
import { calendarEvent } from '../../apps/calendar/presentation';
import { FilesPhotos } from '../../apps/photos/FilesPhotos';
import { listAllRecords, useBuiltinClient, type BuiltinRecord } from '../../apps/registry';
import { viaSdk } from '../../lib/gateway';
import { useNow, usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { datapointState, type AssetValues, type GeoSite } from '../map/model';
import { useAssetStream } from '../map/useAssetStream';
import { Load } from '../parts';

const householdRoles = new Set(['owner', 'adult', 'teen', 'child']);

function sharedEvents(records: BuiltinRecord[], role: string, now: number) {
  return records.flatMap(record => {
    const event = calendarEvent(record);
    return event && Date.parse(event.ends_at) > now && record.shared_roles?.some(recipient => recipient === role)
      ? [{ record, starts: Date.parse(event.starts_at) }] : [];
  }).sort((a, b) => a.starts - b.starts).slice(0, 12);
}

export function FamilyCalendar() {
  const { account, principal, mock, token } = useSignedIn();
  const who = account ?? principal;
  return <div className="dash-stack"><PageHeader title="Shared calendar" />
    {!mock && who?.kind === 'person' && who.role && householdRoles.has(who.role)
      ? <SharedEvents key={JSON.stringify([token, who.role])} role={who.role} />
      : <p role="status">Sign in to the hub as a household member to see shared events.</p>}
  </div>;
}

function SharedEvents({ role }: { role: string }) {
  const sdk = useBuiltinClient();
  const records = usePoll(() => listAllRecords(sdk, 'calendar'), 60_000);
  const now = useNow(60_000);
  return <Load res={{ ...records, data: records.error ? undefined : records.data }} what="Shared calendar">{(rows) => {
    const events = sharedEvents(rows, role, now);
    return events.length ? <ul aria-label="Upcoming shared events">{events.map(({ record, starts }) =>
      <li key={record.id}><Link to={`/apps/calendar/records/${encodeURIComponent(record.id)}`}>{record.title}</Link>
        {' · '}<time dateTime={new Date(starts).toISOString()}>{new Date(starts).toLocaleString()}</time></li>)}</ul>
      : <p>No upcoming events are shared with your role.</p>;
  }}</Load>;
}

export function FamilyPhotos() {
  const { token, mock } = useSignedIn();
  return <div className="dash-stack"><PageHeader title="Shared photos" />
    {mock ? <p>Connect to your hub to see shared photos.</p> : <FilesPhotos key={token} token={token} sharedOnly />}
  </div>;
}

function liveSensorsByRoom(site: GeoSite, values: AssetValues, now: number) {
  const live = new Set<string>();
  for (const { asset_class, asset_id, datapoint } of values.values()) {
    if (asset_class === 'sensor' && datapoint.quality === 'live' && datapointState(datapoint, now) === 'live') live.add(asset_id);
  }
  const counts = new Map<string, number>();
  for (const { asset_class, asset_id, field, datapoint } of values.values()) {
    if (asset_class !== 'sensor' || field !== 'state' || datapoint.pose?.frame !== site.id || !live.has(asset_id)
        || datapoint.source?.kind !== 'gateway' || datapoint.source.id !== 'geo') continue;
    const area = (datapoint.value as { area_id?: unknown } | null)?.area_id;
    if (typeof area === 'string') counts.set(area, (counts.get(area) ?? 0) + 1);
  }
  return counts;
}

export function FamilyRooms() {
  const [params] = useSearchParams();
  const site = params.get('site');
  const { token, mock } = useSignedIn();
  return <div className="dash-stack"><PageHeader title="Rooms" />
    {site && !mock ? <RoomStatus key={JSON.stringify([token, site])} siteId={site} />
      : <p>Choose a place in the Space’s Customize menu to see its rooms.</p>}
  </div>;
}

function RoomStatus({ siteId }: { siteId: string }) {
  const sdk = useBuiltinClient();
  const sites = usePoll(() => viaSdk(sdk.maps.sites), 60_000);
  const { values, feed, assets } = useAssetStream(sdk, true);
  const now = useNow(30_000);
  return <Load res={{ ...sites, data: sites.error ? undefined : sites.data }} what="Room list">{(rows) => {
    const site = rows.find(item => item.id === siteId);
    if (!site?.areas?.length) return <p>No rooms are available for this place.</p>;
    const ready = feed === 'live' && assets === 'ready';
    const counts = ready ? liveSensorsByRoom(site, values, now) : undefined;
    return <ul aria-label="Room status">{site.areas.map(area => {
      const count = counts?.get(area.id) ?? 0;
      const status = !counts ? 'Sensor status unavailable'
        : count === 0 ? 'No recent sensor readings' : count === 1 ? '1 sensor reporting' : `${count} sensors reporting`;
      return <li key={area.id}>{area.name} · {status}</li>;
    })}</ul>;
  }}</Load>;
}
