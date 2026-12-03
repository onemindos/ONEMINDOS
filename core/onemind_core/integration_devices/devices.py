# SPDX-License-Identifier: Apache-2.0
"""Integration devices (J3): what a joined integration's hardware looks like to OneMind.

An integration (a drone adapter, a rover, a radio gateway) registers each device it brings and then
publishes position and battery. This module holds the shapes and the row; routers/integration_devices.py
is the door, and the map, the Devices panel, Legacy and the TAK bridge all read the same rows.

A device with no fix is listed but never drawn: nothing here invents a position. `simulated` marks a
simulator (J2) so no screen ever shows it as real data.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Annotated, Literal
from xml.sax.saxutils import quoteattr

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import JSON, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from ..jsonbody import JsonBody
from ..ledger import Base, iso

DEVICE_ID = r"^[a-z0-9][a-z0-9._-]{0,63}$"
DeviceType = Literal["robot", "drone", "vehicle", "sensor", "camera", "radio", "gateway"]
TRAIL_MAX = 50
COMMANDS_MAX = 20
# CoT 2525 types: a drone is an air track, a robot or vehicle a ground track, the rest a ground sensor.
COT_TYPE: dict[str, str] = {
    "drone": "a-f-A-M-F-Q", "robot": "a-f-G-E-V", "vehicle": "a-f-G-E-V-C",
    "sensor": "a-f-G-E-S", "camera": "a-f-G-E-S", "radio": "a-f-G-E-S-R", "gateway": "a-f-G-E-S",
}


class IntegrationDeviceRow(Base):
    __tablename__ = "integration_devices"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    record: Mapped[dict] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DeviceRegistration(JsonBody):
    model_config = ConfigDict(extra="forbid")
    name: Annotated[str, Field(min_length=1, max_length=80)]
    type: DeviceType
    integration_id: Annotated[str, Field(pattern=DEVICE_ID)]
    simulated: bool = False
    capabilities: Annotated[list[Annotated[str, Field(pattern=r"^[a-z][a-z0-9._-]{0,39}$")]], Field(max_length=16)] = []


class Telemetry(JsonBody):
    model_config = ConfigDict(extra="forbid")
    lat: Annotated[float, Field(ge=-90, le=90)] | None = None
    lon: Annotated[float, Field(ge=-180, le=180)] | None = None
    alt: Annotated[float, Field(ge=-1000, le=100000)] | None = None
    heading: Annotated[float, Field(ge=0, lt=360)] | None = None
    speed: Annotated[float, Field(ge=0, le=1000)] | None = None
    battery: Annotated[int, Field(ge=0, le=100)] | None = None
    health: Literal["ok", "degraded", "offline"] | None = None


class Fix(BaseModel):
    lat: float
    lon: float
    alt: float | None = None
    heading: float | None = None
    speed: float | None = None
    at: str


class IntegrationDevice(BaseModel):
    id: str
    name: str
    type: DeviceType
    integration_id: str
    simulated: bool
    capabilities: list[str]
    health: Literal["ok", "degraded", "offline"] | None = None
    battery: int | None = None
    fix: Fix | None = None
    trail: list[list[float]] = []  # [lat, lon] oldest first, at most TRAIL_MAX
    updated_at: str


class DeviceCommand(JsonBody):
    """device.command: a person approves, every time. `command` is the adapter's own verb (goto, stop, open)."""
    model_config = ConfigDict(extra="forbid")
    device_id: Annotated[str, Field(pattern=DEVICE_ID)]
    command: Annotated[str, Field(pattern=r"^[a-z][a-z0-9._-]{0,39}$")]
    args: Annotated[dict[str, Annotated[str, Field(max_length=120)] | float | int | bool], Field(max_length=8)] = {}


def to_device(row: IntegrationDeviceRow) -> IntegrationDevice:
    r = row.record
    return IntegrationDevice(
        id=row.id, name=r["name"], type=r["type"], integration_id=r["integration_id"],
        simulated=r.get("simulated", False), capabilities=r.get("capabilities", []), health=r.get("health"),
        battery=r.get("battery"), fix=r.get("fix"), trail=r.get("trail", []), updated_at=iso(row.updated_at),
    )


def with_telemetry(record: dict, t: Telemetry, at: datetime) -> dict:
    """The record after one telemetry message. A position needs both lat and lon; a partial one is ignored."""
    out = dict(record)
    for key in ("battery", "health"):
        if getattr(t, key) is not None:
            out[key] = getattr(t, key)
    if t.lat is not None and t.lon is not None:
        out["fix"] = {"lat": t.lat, "lon": t.lon, "alt": t.alt, "heading": t.heading, "speed": t.speed, "at": iso(at)}
        out["trail"] = [*record.get("trail", []), [t.lat, t.lon]][-TRAIL_MAX:]
    return out


def cot_event(d: IntegrationDevice, now: datetime, stale_s: int = 120) -> str | None:
    """One CoT event for a device with a fix (what TAK draws as a track), None when it has no position.
    Simulators say so in the callsign, so a TAK user never mistakes one for a real asset."""
    if d.fix is None:
        return None
    callsign = f"{d.name} (SIM)" if d.simulated else d.name
    stale = now + timedelta(seconds=stale_s)
    alt = d.fix.alt if d.fix.alt is not None else 9999999.0
    track = (f'<track course="{d.fix.heading or 0:.1f}" speed="{d.fix.speed or 0:.1f}"/>'
             if d.fix.heading is not None or d.fix.speed is not None else "")
    return (f'<event version="2.0" uid={quoteattr("onemind." + d.id)} type="{COT_TYPE[d.type]}" how="m-g" '
            f'time="{iso(now)}" start="{d.fix.at}" stale="{iso(stale)}">'
            f'<point lat="{d.fix.lat:.6f}" lon="{d.fix.lon:.6f}" hae="{alt:.1f}" ce="9999999" le="9999999"/>'
            f'<detail><contact callsign={quoteattr(callsign)}/>'
            f'<remarks>{d.type} via {d.integration_id}{" · simulator" if d.simulated else ""}</remarks>{track}</detail></event>')
