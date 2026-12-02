# SPDX-License-Identifier: Apache-2.0
import asyncio
from dataclasses import replace

import httpx
import pytest

from conftest import AGENT, OWNER, make_client
from onemind_core.builtin_apps.weather import WeatherSettings


def test_weather_uses_only_the_selected_nonsimulated_sensor(settings, clock):
    section = WeatherSettings(asset_id="outdoors")
    cfg = replace(settings, sections={**settings.sections, "weather": section})
    with make_client(cfg, clock) as client:
        assert client.get("/v1/weather", headers=AGENT).status_code == 403
        assert client.get("/v1/weather", headers=OWNER).json() == {
            "sensor_configured": True, "forecast_configured": False, "observation": None, "forecast": None,
        }
        state = client.app.state.assets
        point = {"schema": "onemind.datapoint/v1", "time": clock().isoformat(), "source": {},
                 "quality": "simulated", "unit": "Cel", "value": 12.5}
        key = "sensor.outdoors.temperature"
        assert state.ingest(key, 1, {**point, "nats_subject": f"onemind.asset.{key}"})
        assert client.get("/v1/weather", headers=OWNER).json()["observation"] is None
        assert state.ingest(key, 2, {**point, "quality": "live", "nats_subject": f"onemind.asset.{key}"})
        assert client.get("/v1/weather", headers=OWNER).json()["observation"]["temp_c"] == 12.5
        client.app.state.gateway.asset_filters.append(lambda *_: False)
        assert client.get("/v1/weather", headers=OWNER).json()["observation"] is None


def test_forecast_uses_https_and_licensed_separate_origin():
    for origin in ("https://api.open-meteo.com", "http://weather.example", "https://weather.example/?q=value"):
        with pytest.raises(ValueError):
            WeatherSettings(forecast_origin=origin, latitude=0, longitude=0).validate()


def test_forecast_keeps_the_last_good_cache(settings, clock):
    with make_client(settings, clock) as client:
        weather = client.app.state.weather  # No network worker was configured for this fixture.
        weather.settings = WeatherSettings(forecast_origin="https://weather.example", latitude=0, longitude=0)

        def respond(request):
            assert request.url.path == "/v1/forecast"
            assert request.url.params["daily"] == "temperature_2m_min,temperature_2m_max"
            assert request.url.params["timezone"] == "UTC"
            return httpx.Response(200, json={
                "daily_units": {"temperature_2m_min": "°C", "temperature_2m_max": "°C"},
                "daily": {"time": ["2026-12-01"], "temperature_2m_min": [4], "temperature_2m_max": [9]},
            })

        async def run():
            async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as source:
                await weather.refresh(source)
            async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(503))) as offline:
                with pytest.raises(httpx.HTTPStatusError):
                    await weather.refresh(offline)

        asyncio.run(run())
        assert weather.view().forecast.days[0].max_c == 9
        assert weather.path.is_file()
