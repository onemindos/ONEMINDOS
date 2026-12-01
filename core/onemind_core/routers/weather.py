# SPDX-License-Identifier: Apache-2.0
"""Weather app reads the requested hub's own observation and last available forecast."""
from fastapi import Depends, FastAPI, Request

from ..auth import Principal
from ..builtin_apps.weather import Weather, WeatherView
from ..context import Gateway
from ..errors import error_responses
from ..eventstream import may_read_assets
from ..identity import ctx_of
from ..identity.scopes import register_route_scope

ORDER = 269
ROUTE = "/v1/weather"
register_route_scope("GET,HEAD", ROUTE, ("assets:read",))


def register(app: FastAPI, gw: Gateway):
    weather = Weather(gw, app.state.builtin_apps)
    app.state.weather = weather
    gw.on_startup(weather.start)
    gw.on_shutdown(weather.stop)

    @app.get(ROUTE, operation_id="weather.get", tags=["weather"], response_model=WeatherView,
             openapi_extra={"security": [{"bearer": ["assets:read"]}]}, responses=error_responses(401, 403))
    def get_weather(request: Request, p: Principal = Depends(gw.principal)):
        """Return configured sources, one local observation and the optional cached forecast."""
        ctx = ctx_of(request)
        if (not weather.entry or not app.state.builtin_apps.allows(weather.entry, request, p)
                or not may_read_assets(p, ctx.scopes if ctx is not None else None)):
            raise app.state.identity.deny(p, "read weather", reason="app_access", tell=True)
        return weather.view(lambda value: all(check(request, p, value) for check in gw.asset_filters))
