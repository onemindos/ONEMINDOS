// SPDX-License-Identifier: Apache-2.0
import type { components } from '@onemind/sdk';
import { Button, Card, PageHeader } from '@onemind/ui';
import { Link, useNavigate } from 'react-router';
import { useWeather } from '../../apps/weather/WeatherScreen';
import { formatDate } from '../../i18n';
import { useGateway, viaSdk } from '../../lib/gateway';
import { useNow, usePoll } from '../../lib/hooks';
import { formatAgo, secondsSince } from '../../lib/time';
import { useSignedIn } from '../../session';
import { selectSpace, spaceCapacity, type Space } from '../../shell/spaces/model';
import { useOptionalSpacesController } from '../../shell/spaces/SpacesController';
import { useSpacesDesktop } from '../../shell/spacesDesktop';
import { UpsCard } from '../UpsCard';

const preset: Space = {
  id: 'storm-night', name: 'Storm night', kind: 'panels', place_id: null, layout: 'main-two',
  split: 0.58, wallpaper: 'signal',
  slots: ['storm-night', 'storm-power', 'storm-alerts'].map(id => ({ tabs: [id], active_tab: 0 })),
};
const OLDER_OBSERVATION_S = 3600;

function Timestamp({ value }: { value: string }) {
  return <time dateTime={value}>{formatDate(value, { dateStyle: 'medium', timeStyle: 'short' })}</time>;
}

function OpenStormNight() {
  const { enabled } = useSpacesDesktop();
  const store = useOptionalSpacesController();
  const navigate = useNavigate();
  if (!enabled || !store?.doc || store.error || store.doc.active_space_id === preset.id) return null;
  if (store.doc.spaces.length >= spaceCapacity(store.doc) && !store.doc.spaces.some(space => space.id === preset.id)) {
    return <p className="om-hint">Remove a Space to make room for Storm night.</p>;
  }
  return <Button size="sm" variant="secondary" onClick={() => {
    store.update(doc => {
      if (doc.spaces.some(space => space.id === preset.id)) return selectSpace(doc, preset.id);
      if (doc.spaces.length >= spaceCapacity(doc)) return doc;
      return { ...doc, active_space_id: preset.id, spaces: [...doc.spaces, preset] };
    });
    navigate('/spaces');
  }}>Open Storm night workspace</Button>;
}

export function StormNight() {
  const { mock, token } = useSignedIn();
  return <div className="dash-stack">
    <PageHeader title="Storm night" actions={!mock && <OpenStormNight />} />
    {mock ? <p>Connect to a hub to check weather and power.</p> : <StormWeather key={token} />}
  </div>;
}

function StormWeather() {
  const weather = useWeather();
  const now = useNow(30_000);
  const view = weather.data;
  const observation = view?.observation;
  const age = observation ? secondsSince(observation.observed_at, now) : null;
  return <Card title="Weather">
    {weather.error ? <p role="status">Could not refresh the hub’s weather.</p> : !view ? (
      <p role="status">{weather.loading ? 'Checking the hub’s weather…' : 'Weather is unavailable for this account.'}</p>
    ) : <>
      {observation ? <div>
        <strong>{Math.round(observation.temp_c)} °C</strong>
        <p>Outdoor sensor · Measured <Timestamp value={observation.observed_at} /> · {formatAgo(age)}</p>
        {age !== null && age >= OLDER_OBSERVATION_S && <p role="status">Older observation from the outdoor sensor.</p>}
      </div> : <p>{view.sensor_configured ? 'The outdoor sensor has no usable reading yet.' : 'Outdoor sensor is not set up.'}</p>}
      {view.forecast ? <div>
        <h3>Forecast</h3>
        <p>Open-Meteo · Fetched <Timestamp value={view.forecast.fetched_at} /> · Dates in UTC</p>
        <ul>{view.forecast.days.map(day => <li key={day.date}>
          <time dateTime={day.date}>{day.date}</time> · {Math.round(day.min_c)} to {Math.round(day.max_c)} °C
        </li>)}</ul>
        <p><a href="https://open-meteo.com/">Open-Meteo</a> · <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a></p>
      </div> : <p>{view.forecast_configured ? 'Waiting for the configured forecast.' : 'Online forecast is not set up.'}</p>}
    </>}
  </Card>;
}

export function StormPower() {
  const { mock, token } = useSignedIn();
  return mock ? <Card title="Power and UPS"><p>Connect to a hub to check its power.</p></Card> : <UpsCard key={token} />;
}

export function StormAlerts() {
  const { mock, token } = useSignedIn();
  return mock ? <Card title="Open alerts"><p>Connect to a hub to check its alerts.</p></Card> : <HubAlerts key={token} token={token} />;
}

function HubAlerts({ token }: { token: string }) {
  const sdk = useGateway(token);
  const alerts = usePoll(() => viaSdk(() => sdk.call<components['schemas']['AlertView'][]>({
    method: 'GET', path: '/v1/alerts?state=open',
  })), 15_000);
  return <Card title="Open alerts" aside={<Link to="/alerts">Review alerts</Link>}>
    {alerts.error ? <p role="status">Could not refresh open alerts.</p> : !alerts.data ? <p role="status">Checking for alerts…</p> : <>
      {alerts.fetchedAt !== undefined && <p className="om-hint">Hub alerts checked <Timestamp value={new Date(alerts.fetchedAt).toISOString()} /></p>}
      {alerts.data.length ? <ul className="dash-stack">{alerts.data.map(alert => <li key={alert.id}>
        <strong>{alert.title}</strong> · {alert.severity}
        <div>{alert.source_id} · Updated <Timestamp value={alert.updated_at} /></div>
        {alert.body && <p>{alert.body}</p>}
      </li>)}</ul> : <p>No open alerts reported.</p>}
    </>}
  </Card>;
}
