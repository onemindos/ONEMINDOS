# SPDX-License-Identifier: Apache-2.0
"""Weather reads the configured outdoor sensor and an optional Open-Meteo forecast."""
import asyncio
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
import json
import logging
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, FiniteFloat, ValidationError

from ...errors import ApiError
from ...sections import config_section
from ..records import atomic_write

log = logging.getLogger(__name__)
FETCH_PERIOD = 30 * 60


@config_section("weather")
@dataclass(frozen=True)
class WeatherSettings:
    asset_id: str | None = None
    forecast_origin: str | None = None
    latitude: float | None = None
    longitude: float | None = None

    def validate(self):
        if not self.forecast_origin:
            return
        url = urlsplit(self.forecast_origin)
        host = (url.hostname or "").rstrip(".")
        if (url.scheme != "https" or not host or url.username is not None or url.password is not None
                or url.path not in ("", "/") or url.query or url.fragment
                or host == "open-meteo.com" or host.endswith(".open-meteo.com")):
            raise ValueError("Weather forecasts require the HTTPS origin of a separate Open-Meteo instance")
        if not (self.latitude is not None and -90 <= self.latitude <= 90
                and self.longitude is not None and -180 <= self.longitude <= 180):
            raise ValueError("Weather forecasts require latitude and longitude within WGS-84 bounds")


class Observation(BaseModel):
    temp_c: FiniteFloat
    observed_at: datetime


class ForecastDay(BaseModel):
    date: date
    min_c: FiniteFloat
    max_c: FiniteFloat


class Forecast(BaseModel):
    fetched_at: datetime
    days: list[ForecastDay]


class WeatherView(BaseModel):
    sensor_configured: bool
    forecast_configured: bool
    observation: Observation | None
    forecast: Forecast | None


class Weather:
    def __init__(self, gw, apps):
        self.gw = gw
        self.settings = gw.settings.section(WeatherSettings)
        self.entry = apps.registry.get("weather")
        self.records = apps.records
        self.path = apps.records.root / "weather" / "forecast.json"
        self.task = None
        self._forecast = None
        config = self.settings
        self._identity = sha256(f"{config.forecast_origin}/{config.latitude}/{config.longitude}".encode()).hexdigest()

    def observation(self, allowed):
        config = self.settings
        if not config.asset_id:
            return None
        key = f"sensor.{config.asset_id}.temperature"
        for value in self.gw.assets.snapshot():
            dp = value.datapoint
            temperature = dp.get("value")
            if (value.key != key or not allowed(value) or dp.get("quality") not in ("live", "stale")
                    or dp.get("unit") not in ("Cel", "°C") or type(temperature) not in (int, float)):
                continue
            try:
                reading = Observation(temp_c=temperature, observed_at=dp["time"])
            except ValidationError:
                return None
            if reading.observed_at.tzinfo and reading.observed_at <= self.gw.clock() + timedelta(minutes=5):
                return reading
        return None

    def view(self, allowed=lambda _: False):
        return WeatherView(sensor_configured=bool(self.settings.asset_id), forecast_configured=bool(self.settings.forecast_origin),
                           observation=self.observation(allowed), forecast=self._forecast)

    async def refresh(self, client):
        config = self.settings
        params = {"latitude": config.latitude, "longitude": config.longitude,
                  "daily": "temperature_2m_min,temperature_2m_max", "forecast_days": 5, "timezone": "UTC"}
        async with client.stream("GET", config.forecast_origin.rstrip("/") + "/v1/forecast", params=params) as response:
            response.raise_for_status()
            raw = bytearray()
            async for chunk in response.aiter_bytes(chunk_size=4096):
                raw.extend(chunk)
                if len(raw) > 32768:
                    raise ValueError("weather response too large")
        payload = json.loads(raw)
        if any(payload["daily_units"][key] != "°C" for key in ("temperature_2m_min", "temperature_2m_max")):
            raise ValueError("forecast temperatures must be in Celsius")
        daily = payload["daily"]
        days = [
            ForecastDay(date=day, min_c=low, max_c=high)
            for day, low, high in zip(daily["time"], daily["temperature_2m_min"], daily["temperature_2m_max"], strict=True)
        ]
        if not 1 <= len(days) <= 5 or any(d.min_c > d.max_c for d in days):
            raise ValueError("invalid daily forecast")
        forecast = Forecast(fetched_at=self.gw.clock(), days=days)
        self.records.available()
        atomic_write(self.path, json.dumps({"origin": self._identity, "forecast": forecast.model_dump(mode="json")}))
        self._forecast = forecast
        self.gw.events.publish_event("weather", "forecast_updated", {"fetched_at": forecast.fetched_at.isoformat()})

    async def poll(self):
        try:
            with self.path.open("rb") as cached:
                saved = json.loads(cached.read(32769))
            if saved.get("origin") == self._identity:
                self._forecast = Forecast.model_validate(saved["forecast"])
        except (OSError, ValueError, KeyError, AttributeError):
            pass
        async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
            while True:
                try:
                    if "weather" not in self.gw.disabled_apps():
                        async with asyncio.timeout(12):
                            await self.refresh(client)
                except (OSError, ApiError, httpx.HTTPError, TypeError, TimeoutError, KeyError, ValueError):
                    log.warning("The configured weather forecast is unavailable")
                await asyncio.sleep(FETCH_PERIOD)

    async def start(self):
        if self.entry and self.settings.forecast_origin:
            self.task = asyncio.create_task(self.poll())

    async def stop(self):
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
