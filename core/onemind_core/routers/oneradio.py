# SPDX-License-Identifier: Apache-2.0
"""OneRadio (founder 2026-12-06): GET /v1/oneradio, the box's radio side in one read-only view (oneradio.py).

Tools from the image's own package list, RTL-SDR receivers and radio cards from the machines' heartbeats, the
OneRadio kits with what this image has, and plain reasons for what is not built yet (kit install, messages on
the map). It opens, probes and sends nothing.
"""

from __future__ import annotations

from fastapi import Depends, FastAPI

from ..apimodels import OneRadioView
from ..auth import Principal
from ..context import Gateway
from ..errors import error_responses
from ..identity.scopes import register_route_scope
from ..oneradio import OneRadioService, OneRadioSettings

# After the radio cards (routers/radios.py, 111): this view reuses app.state.radios.
ORDER = 112

# The receivers and radio cards come from the hardware profile, so reading the view needs what the profile needs.
register_route_scope("GET,HEAD", r"/v1/oneradio", ("nodes:read",))


def register(app: FastAPI, gw: Gateway) -> None:
    registry = gw.registry
    svc = OneRadioService(gw.settings.section(OneRadioSettings))
    app.state.oneradio = svc

    @app.get(
        "/v1/oneradio", tags=["nodes"], operation_id="oneradio.get",
        response_model=OneRadioView, responses=error_responses(401, 403),
        openapi_extra={"security": [{"bearer": ["nodes:read"]}]},
    )
    def get_oneradio(_: Principal = Depends(gw.principal)):
        """OneRadio: the ham radio and LoRa tools in this box's image (with their Debian versions), the RTL-SDR
        receivers and USB radios the machines report, the OneRadio kits (the Debian Hamradio blend tasks and
        Meshtastic) with what this image already has, and why kit install and messages on the map are not
        available yet. Read-only: nothing is opened, probed or sent."""
        nodes = registry.list()
        return svc.view(nodes, app.state.radios.cards(nodes))
