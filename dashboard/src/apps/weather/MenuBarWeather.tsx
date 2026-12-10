// SPDX-License-Identifier: Apache-2.0
import { useEffect, useState } from 'react';
import type { components } from '@onemind/sdk';
import { useGateway, viaSdk } from '../../lib/gateway';
import { useSignedIn } from '../../session';

type WeatherView = components['schemas']['WeatherView'];

/** The menu bar reads the weather rarely: once, then every 15 minutes, shared across remounts. */
export const MENU_WEATHER_TTL_MS = 15 * 60_000;

const cache = new Map<string, { at: number; view: WeatherView }>();
export function clearMenuWeatherCache() { cache.clear(); }

/** One authorized weather read for either desktop bar. Undefined is loading, null is unavailable. */
export function useMenuWeather(installed: boolean): WeatherView | null | undefined {
  const { token, mock, account, principal } = useSignedIn();
  const role = (account ?? principal)?.role;
  const enabled = installed && !mock && (role === 'owner' || role === 'adult');
  const gateway = useGateway(token);
  const key = token ?? '';
  const [reading, setReading] = useState<{ key: string; view: WeatherView | null }>();
  useEffect(() => {
    if (!enabled) return;
    let alive = true;
    const load = async () => {
      const hit = cache.get(key);
      if (hit && Date.now() - hit.at < MENU_WEATHER_TTL_MS) {
        setReading(prev => prev?.key === key && prev.view === hit.view ? prev : { key, view: hit.view });
        return;
      }
      try {
        const v = await viaSdk(() => gateway.call<WeatherView>({ method: 'GET', path: '/v1/weather' }));
        cache.set(key, { at: Date.now(), view: v });
        if (alive) setReading({ key, view: v });
      } catch {
        if (alive) setReading({ key, view: null });
      }
    };
    void load();
    const timer = window.setInterval(() => void load(), MENU_WEATHER_TTL_MS);
    return () => { alive = false; window.clearInterval(timer); };
  }, [enabled, gateway, key]);
  return enabled ? (reading?.key === key ? reading.view : undefined) : null;
}

export function MenuBarWeather() {
  const view = useMenuWeather(true);
  const obs = view?.sensor_configured || view?.forecast_configured ? view.observation : undefined;
  if (!obs) return null;
  return <a href="onemind://app/weather" title={`Local outdoor sensor, ${new Date(obs.observed_at).toLocaleString()}`}
    aria-label={`Weather, ${Math.round(obs.temp_c)} degrees Celsius outside`}>
    {Math.round(obs.temp_c)} °C
  </a>;
}
