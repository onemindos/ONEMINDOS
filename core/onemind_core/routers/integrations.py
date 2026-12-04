# SPDX-License-Identifier: Apache-2.0
"""The integration door (lane J1): which device integrations are joined and the devices they registered.

The rules live in core/onemind_core/integrations.py; the contract is sdk/contracts/integrations.md. Devices come
from the one device registry (integration_devices/registry.py) that GET /v1/integration-devices reads too, so
both lists, the Fabric and the TAK feed show the same devices. An
actuate command is not a route of its own: it is POST /v1/actions type integration.actuate, so a person
approves it at that moment. Stop reaches every integration through POST /v1/stop."""

from __future__ import annotations

from typing import Any

from fastapi import Depends, FastAPI
from pydantic import BaseModel

from ..auth import Principal
from ..context import Gateway
from ..errors import error_responses
from ..identity.scopes import register_route_scope
from ..integration_devices.registry import shared
from ..integrations import Integrations

ORDER = 343  # after bridges (342) and integration_devices (254), whose registry it shares
TAGS = ["integrations"]

register_route_scope("GET,HEAD", r"/v1/integrations(/devices)?", ("monitoring:read",))
# The bearer token and the scope above, named in the contract (openapi-lint rule `security`).
SECURITY = {"security": [{"bearer": ["monitoring:read"]}]}


class IntegrationView(BaseModel):
    id: str
    name: str
    devices: int
    simulated: bool


class DeviceView(BaseModel):
    """A device as the Fabric, OneMap and the CLI show it; `simulated` marks a simulator, never real data."""
    id: str
    kind: str
    integration: str
    type: str | None
    name: str
    state: str | None
    battery: float | None
    position: dict[str, Any] | None
    simulated: bool
    commands: list[str]
    last_seen: str | None


def register(app: FastAPI, gw: Gateway) -> None:
    svc = Integrations(gw, shared(app, gw))
    app.state.integrations = svc

    @app.get("/v1/integrations", operation_id="integrations.list", tags=TAGS, response_model=list[IntegrationView],
             responses=error_responses(401, 403), openapi_extra=SECURITY)
    def list_integrations(p: Principal = Depends(gw.principal)):
        """Every running device integration with the number of devices it registered (owners and adults)."""
        svc.reader(p)
        return svc.listing()

    @app.get("/v1/integrations/devices", operation_id="integrations.devices", tags=TAGS,
             response_model=list[DeviceView], responses=error_responses(401, 403), openapi_extra=SECURITY)
    def list_devices(p: Principal = Depends(gw.principal)):
        """Every device in the device registry: type, state, battery, position and its actuate commands, from
        the latest values each integration posted or registered at the device door (owners and adults)."""
        svc.reader(p)
        return svc.devices()
