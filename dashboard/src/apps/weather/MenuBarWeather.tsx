// SPDX-License-Identifier: Apache-2.0
import { useEffect, useState } from 'react';
import type { components } from '@onemind/sdk';
import { useGateway, viaSdk } from '../../lib/gateway';
import { useSignedIn } from '../../session';

type WeatherView = components['schemas']['WeatherView'];

/** The menu bar reads the weather rarely: once, then every 15 minutes, shared across remounts. */
export const MENU_WEATHER_TTL_MS = 15 * 60_000;

const cache = new Map<string, { at: number; view: WeatherView | undefined }>();
export function clearMenuWeatherCache() { cache.clear(); }

/**
 * The weather item of the top bar. It owns its read, so pages without the item
 * (and boxes without weather set up) send no request. Real readings only: it
 * draws nothing until the box reports a sensor or forecast source AND an observation.
 */
export function MenuBarWeather() {
  const { token, mock, account, principal } = useSignedIn();
  const role = (account ?? principal)?.role;
  const enabled = !mock && (role === 'owner' || role === 'adult');
  const gateway = useGateway(token);
  const key = token ?? '';
  const [view, setView] = useState<WeatherView | undefined>(() => cache.get(key)?.view);
  useEffect(() => {
    if (!enabled) return;
    let alive = true;
    const load = async () => {
      const hit = cache.get(key);
      if (hit && Date.now() - hit.at < MENU_WEATHER_TTL_MS) { setView(hit.view); return; }
      try {
        const v = await viaSdk(() => gateway.call<WeatherView>({ method: 'GET', path: '/v1/weather' }));
        cache.set(key, { at: Date.now(), view: v });
        if (alive) setView(v);
      } catch {
        if (alive) setView(undefined); // an error is not a reading; show nothing
      }
    };
    void load();
    const timer = window.setInterval(() => void load(), MENU_WEATHER_TTL_MS);
    return () => { alive = false; window.clearInterval(timer); };
  }, [enabled, gateway, key]);
  const obs = enabled && (view?.sensor_configured || view?.forecast_configured) ? view?.observation : undefined;
  if (!obs) return null;
  return <a href="onemind://app/weather" title={`Local outdoor sensor, ${new Date(obs.observed_at).toLocaleString()}`}
    aria-label={`Weather, ${Math.round(obs.temp_c)} degrees Celsius outside`}>
    {Math.round(obs.temp_c)} °C
  </a>;
}
