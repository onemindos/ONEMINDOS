<!-- SPDX-License-Identifier: Apache-2.0 -->
# F5 Weather provider

2026-12-01 · Implements the optional forecast decision in D-035.

The box starts with local observations only. It reads an explicitly selected
outdoor sensor from the existing asset stream and carries the observation time.
Forecasts are independently optional. OneMind speaks the Open-Meteo forecast API
to an operator-supplied, separate self-hosted instance. Keep the most recent
successful forecast in the built-in app store and show when it was fetched.

Open-Meteo limits its hosted free API to non-commercial use. Its self-hosting
guide permits the software in both personal and commercial deployments. The
engine is AGPL-3.0-or-later and forecast data is CC BY 4.0. The app credits
Open-Meteo, preserves the source times, and links to the data licence. OneMind
uses the HTTPS API, adding no engine code or package to its binaries.

MET Norway's Locationforecast offers open data under the terms it publishes
and is an alternative HTTP adapter if needed. F5 uses Open-Meteo as requested.
The deployment remains usable when the forecast engine, its upstream data, or
the internet is unavailable.

Set `ONEMIND_WEATHER_ASSET_ID` to the outdoor sensor's NATS asset ID.
The app reads `onemind.asset.sensor.<id>.temperature` in Celsius. When a
separate instance is ready, use `ONEMIND_WEATHER_FORECAST_ORIGIN` for its HTTPS
origin, and set `ONEMIND_WEATHER_LATITUDE` and `ONEMIND_WEATHER_LONGITUDE` to the
forecast site. The configured engine receives those coordinates. Settings are
applied on gateway restart.

[Open-Meteo hosted API terms](https://open-meteo.com/en/terms) ·
[Open-Meteo self-hosting and licence](https://github.com/open-meteo/open-meteo/blob/main/docs/getting-started.md) ·
[Open-Meteo forecast contract](https://open-meteo.com/en/docs) ·
[MET Norway terms](https://api.met.no/doc/TermsOfService)
