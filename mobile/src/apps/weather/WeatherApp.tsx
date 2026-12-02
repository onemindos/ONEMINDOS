// SPDX-License-Identifier: Apache-2.0
import { useFocusEffect } from '@react-navigation/native';
import type { components } from '@onemind/sdk';
import { useCallback, useState } from 'react';
import { Linking } from 'react-native';
import { sdkOf } from '../../api/client';
import { useSignedIn } from '../../session';
import { Button, Card, H2, Loading, P } from '../../ui/bits';

type Weather = components['schemas']['WeatherView'];

export function WeatherApp() {
  const sdk = sdkOf(useSignedIn().api);
  const [data, setData] = useState<Weather | null>();
  useFocusEffect(useCallback(() => {
    let live = true;
    setData(undefined);
    const read = sdk?.call<Weather>({ method: 'GET', path: '/v1/weather' });
    void Promise.resolve(read).then((view) => { if (live) setData(view ?? null); }, () => { if (live) setData(null); });
    return () => { live = false; };
  }, [sdk]));
  if (data === undefined) return <Loading what="weather" />;
  if (!data) return <P>Could not read weather from this box.</P>;
  return <>
    <Card><H2>Outside</H2>{data.observation
      ? <><P>{Math.round(data.observation.temp_c)} °C</P>
        <P>Measured {new Date(data.observation.observed_at).toLocaleString()} by the local sensor.</P></>
      : <P>{data.sensor_configured ? 'No sensor reading yet.' : 'Outdoor sensor is not set up yet.'}</P>}</Card>
    <Card><H2>Forecast</H2>{data.forecast ? <>
      {data.forecast.days.map((day) => <P key={day.date}>{day.date} · {Math.round(day.min_c)}–{Math.round(day.max_c)} °C</P>)}
      <P>As of {new Date(data.forecast.fetched_at).toLocaleString()}. Dates use UTC.</P>
      <P>Weather data by Open-Meteo.com, CC BY 4.0. Temperatures rounded.</P>
      <Button label="Open-Meteo attribution" variant="secondary"
        onPress={() => { void Linking.openURL('https://open-meteo.com/').catch(() => undefined); }} />
    </> : <P>{data.forecast_configured ? 'No forecast has been received yet.' : 'Online forecast is not set up yet.'}</P>}</Card>
  </>;
}
