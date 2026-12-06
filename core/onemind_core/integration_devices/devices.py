# SPDX-License-Identifier: Apache-2.0
"""The one device registry: every device a joined integration brings, in one table with one record shape.

Devices arrive by two doors and land in the same row:
- **the bridge intake** (lane J1): an integration posts `asset` `device` values (identity, state, battery,
  position) to POST /v1/bridges/<app>/events; registry.sync_bridge_device projects them into the row;
- **the device door** (lane J3): PUT /v1/integration-devices/<id> registers a device and POST .../telemetry
  publishes its position and battery.

Every reader takes the same rows: GET /v1/integrations/devices and the Fabric (J1 view, `to_view`), GET
/v1/integration-devices for the map, the Devices panel and Legacy, and GET /v1/integration-devices/cot for the
TAK bridge (J3 view, `to_device`). registry.py holds the queries, the bridge projection and the data migration.

A device with no fix is listed but never drawn: nothing here invents a position. `simulated` marks a
simulator (J2) so no screen ever shows it as real data.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Annotated, Any, Literal
from xml.sax.saxutils import quoteattr

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import JSON, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from ..jsonbody import JsonBody
from ..ledger import Base, iso

DEVICE_ID = r"^[a-z0-9][a-z0-9._-]{0,63}$"  # an id the device door registers; bridge ids follow the intake's pattern
DeviceType = Literal["robot", "drone", "vehicle", "sensor", "camera", "radio", "gateway"]
Health = Literal["ok", "degraded", "offline"]
TRAIL_MAX = 50
COMMANDS_MAX = 20  # pending commands per device; a full outbox refuses a new one (never drops an approved one)
COMMAND_TTL_S = 300  # an approved command the adapter has not collected (or confirmed) by then has expired
CommandState = Literal["queued", "delivered"]
# CoT 2525 types: a drone is an air track, a robot or vehicle a ground track, the rest a ground sensor.
COT_TYPE: dict[str, str] = {
    "drone": "a-f-A-M-F-Q", "robot": "a-f-G-E-V", "vehicle": "a-f-G-E-V-C",
    "sensor": "a-f-G-E-S", "camera": "a-f-G-E-S", "radio": "a-f-G-E-S-R", "gateway": "a-f-G-E-S",
}
# A bridge device reports a contract state (integrations.STATES); the map's health badge reads it as this.
HEALTH_OF_STATE: dict[str, Health] = {"offline": "offline", "fault": "degraded", "idle": "ok", "moving": "ok",
                                      "working": "ok", "charging": "ok", "safe": "ok"}


class IntegrationDeviceRow(Base):
    """One device. `id` is unique across integrations (the bridge intake already refuses an asset id another
    source publishes, and the door refuses an id another integration holds)."""
    __tablename__ = "integration_devices"
    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    record: Mapped[dict] = mapped_column(JSON)  # a DeviceRecord
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DeviceRecord(BaseModel):
    """The one shape of a device in the registry (integration_devices.record)."""
    model_config = ConfigDict(extra="ignore")
    name: str
    type: DeviceType | None = None  # None: the integration has not sent an identity that fits the contract
    integration_id: str
    source: Literal["door", "bridge"] = "door"  # door: registered by PUT; bridge: only the intake knows it
    simulated: bool = False
    capabilities: list[str] = []
    actuate: list[dict[str, Any]] = []  # declared integration.actuate commands (sdk/contracts/integrations.md)
    state: str | None = None  # integrations.STATES
    health: Health | None = None
    battery: float | None = None
    fix: dict[str, Any] | None = None  # lat, lon, alt, heading, speed, accuracy, at
    trail: list[list[float]] = []  # [lat, lon] oldest first, at most TRAIL_MAX
    outbox: list[dict[str, Any]] = []  # pending device.command entries (a QueuedCommand each), oldest first
    last_seen: str | None = None


def record_of(row: IntegrationDeviceRow) -> DeviceRecord:
    return DeviceRecord.model_validate(row.record)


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
    health: Health | None = None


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
    health: Health | None = None
    battery: float | None = None
    fix: Fix | None = None
    trail: list[list[float]] = []  # [lat, lon] oldest first, at most TRAIL_MAX
    updated_at: str


class DeviceCommand(JsonBody):
    """device.command: a person approves, every time. `command` is the adapter's own verb (goto, stop, open)."""
    model_config = ConfigDict(extra="forbid")
    device_id: Annotated[str, Field(pattern=DEVICE_ID)]
    command: Annotated[str, Field(pattern=r"^[a-z][a-z0-9._-]{0,39}$")]
    args: Annotated[dict[str, Annotated[str, Field(max_length=120)] | float | int | bool], Field(max_length=8)] = {}


class QueuedCommand(BaseModel):
    """One approved device.command on its way to the adapter.

    queued: approved, waiting for the adapter to collect it (POST .../commands/claim);
    delivered: handed to the adapter exactly once, waiting for its ack (POST .../commands/{action_id}/ack).
    The action stays `dispatched` until the ack (succeeded or failed) or expiry: a queued command that
    expires was never sent (failed), a delivered one that expires has an unknown effect (outcome_unknown)."""
    action_id: str
    command: str
    args: dict[str, Any] = {}
    state: CommandState
    queued_at: str
    expires_at: str
    delivered_at: str | None = None


class CommandAck(JsonBody):
    """The adapter's answer for one delivered command."""
    model_config = ConfigDict(extra="forbid")
    result: Literal["done", "failed"]
    detail: Annotated[str, Field(max_length=200)] = ""


def to_device(row: IntegrationDeviceRow) -> IntegrationDevice | None:
    """The J3 view (map, Devices panel, Legacy, CoT). None while the device has no contract identity yet:
    with no type there is nothing to draw it as."""
    r = record_of(row)
    if r.type is None:
        return None
    fix = Fix(**{k: r.fix.get(k) for k in ("lat", "lon", "alt", "heading", "speed", "at")}) if r.fix else None
    return IntegrationDevice(
        id=row.id, name=r.name, type=r.type, integration_id=r.integration_id, simulated=r.simulated,
        capabilities=r.capabilities, health=r.health or HEALTH_OF_STATE.get(r.state or ""), battery=r.battery,
        fix=fix, trail=r.trail, updated_at=iso(row.updated_at),
    )


def to_view(row: IntegrationDeviceRow) -> dict:
    """The J1 view (GET /v1/integrations/devices, the Fabric, the CLI); `position` uses the datapoint names."""
    r = record_of(row)
    position = None
    if r.fix:
        position = {"lat": r.fix["lat"], "lon": r.fix["lon"]} | {
            name: r.fix[k] for k, name in (("alt", "alt_m"), ("heading", "heading_deg"), ("accuracy", "accuracy_m"))
            if r.fix.get(k) is not None}
    return {"id": row.id, "kind": "device", "integration": r.integration_id, "type": r.type, "name": r.name,
            "state": r.state, "battery": r.battery, "position": position, "simulated": r.simulated,
            "commands": [c["name"] for c in r.actuate if isinstance(c.get("name"), str)], "last_seen": r.last_seen}


def with_trail(record: dict, fix: dict | None) -> dict:
    """Append the fix to the trail when it moved; the same point twice is one trail entry."""
    if not fix:
        return record
    point = [fix["lat"], fix["lon"]]
    trail = list(record.get("trail") or [])
    if not trail or trail[-1] != point:
        trail = [*trail, point][-TRAIL_MAX:]
    return {**record, "fix": fix, "trail": trail}


def with_telemetry(record: dict, t: Telemetry, at: datetime) -> dict:
    """The record after one telemetry message. A position needs both lat and lon; a partial one is ignored."""
    out = {**record, "last_seen": iso(at)}
    for key in ("battery", "health"):
        if getattr(t, key) is not None:
            out[key] = getattr(t, key)
    if t.lat is not None and t.lon is not None:
        fix = {"lat": t.lat, "lon": t.lon, "alt": t.alt, "heading": t.heading, "speed": t.speed, "at": iso(at)}
        out["fix"] = fix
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
