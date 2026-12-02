# SPDX-License-Identifier: Apache-2.0
"""I2: GET /v1/system/position, where this box is, for the box pin on OneMap and the TAK self-position (#1260).

Read only. The gateway asks gpsd (loopback TCP 2947, started by udev when a GNSS receiver is plugged in) for
its JSON stream (gps.py). No receiver, or a receiver without a fix, is a normal answer: no coordinates.
Nothing is ever sent to the receiver."""

from __future__ import annotations

import os
from typing import Literal

from fastapi import Depends, FastAPI
from pydantic import BaseModel, Field

from .. import gps
from ..auth import Principal
from ..context import Gateway
from ..errors import error_responses
from ..identity.scopes import register_route_scope

ORDER = 343  # right after the UPS read route (342): the system read routes sit together

ADDR_ENV = "ONEMIND_GPSD_ADDR"
DEFAULT_ADDR = "127.0.0.1:2947"

# The box's position is device data like the UPS and the node list: the same scope reads it.
register_route_scope("GET,HEAD", r"/v1/system/position", ("nodes:read",))


class BoxPosition(BaseModel):
    present: bool = Field(description="gpsd is running, so a GNSS receiver was plugged in at some point since boot")
    receiver: str | None = Field(description="the receiver's device path, e.g. /dev/ttyACM0; null when none is attached")
    fix: Literal["none", "2d", "3d"] = Field(description="none: no position yet (indoors, or the receiver is still searching)")
    latitude: float | None = Field(description="degrees north (WGS 84); null without a fix")
    longitude: float | None = Field(description="degrees east (WGS 84); null without a fix")
    altitude_m: float | None = Field(description="metres above the ellipsoid; only with a 3D fix")
    speed_mps: float | None = None
    track_deg: float | None = None
    accuracy_m: float | None = Field(description="the receiver's own error estimate in metres, when it gives one")
    time: str | None = Field(description="the receiver's UTC time of the fix, when it gives one")
    satellites_used: int | None = None
    satellites_seen: int | None = None


def register(app: FastAPI, gw: Gateway) -> None:
    @app.get("/v1/system/position", tags=["system"], operation_id="system.position", response_model=BoxPosition,
             responses=error_responses(401, 403), openapi_extra={"security": [{"bearer": ["nodes:read"]}]})
    async def system_position(_: Principal = Depends(gw.principal)):
        """Where this box is, from a GNSS receiver plugged into it (read from gpsd on loopback). present=false
        when no receiver was ever plugged in; fix=none, with no coordinates, until the receiver has a position."""
        return gps.summarise(await gps.read(os.environ.get(ADDR_ENV, DEFAULT_ADDR)))
