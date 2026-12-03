// SPDX-License-Identifier: Apache-2.0
import type { components } from '@onemind/sdk';
import { Card, PageHeader } from '@onemind/ui';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { Load } from '../../pages/parts';
import { useSignedIn } from '../../session';

type WeatherView = components['schemas']['WeatherView'];

export function useWeather() {
  const { token, mock, account, principal } = useSignedIn();
  const role = (account ?? principal)?.role;
  const enabled = !mock && (role === 'owner' || role === 'adult');
  const gateway = useGateway(token);
  return usePoll(() => enabled ? viaSdk(() => gateway.call<WeatherView>({ method: 'GET', path: '/v1/weather' }))
    : Promise.resolve(undefined), enabled ? 60_000 : 0);
}

export default function WeatherScreen() {
  const weather = useWeather();
  return <div className="dash-stack">
    <PageHeader title="Weather" />
    <Load res={weather} what="the box’s weather">{(view) => view && <>
      <Card title="Outside">
        {view.observation ? <><p>{Math.round(view.observation.temp_c)} °C</p>
          <p>Measured {new Date(view.observation.observed_at).toLocaleString()} by the local sensor.</p></>
          : <p>{view.sensor_configured ? 'The outdoor sensor has no usable reading yet.' : 'Outdoor sensor is not set up yet.'}</p>}
      </Card>
      <Card title="Forecast">
        {view.forecast ? <>
          <ul>{view.forecast.days.map((day) => <li key={day.date}><time dateTime={day.date}>{day.date}</time>
            {' · '}{Math.round(day.min_c)}–{Math.round(day.max_c)} °C</li>)}</ul>
          <p>As of {new Date(view.forecast.fetched_at).toLocaleString()}. Forecast dates use UTC.</p>
          <p>Weather data by <a href="https://open-meteo.com/">Open-Meteo</a>, <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Temperatures rounded.</p>
        </> : <p>{view.forecast_configured ? 'No forecast has been received yet.' : 'Online forecast is not set up yet.'}</p>}
      </Card>
    </>}</Load>
  </div>;
}
