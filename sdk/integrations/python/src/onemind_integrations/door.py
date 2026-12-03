# SPDX-License-Identifier: Apache-2.0
"""The integration's side of the door: register devices and post their telemetry (sdk/contracts/integrations.md).

An integration is a plugin app, so it already has what an agent gets from the Agent SDK's join flow: its own
key (ONEMIND_PLUGIN_TOKEN, minted at the owner's install approval) and the gateway address. Telemetry goes
through the bridge intake, POST /v1/bridges/<app_id>/events; the gateway stamps the source and licence and
publishes onemind.asset.device.<id>.<field>, which OneMap and the Fabric read. No NATS client is needed."""

from __future__ import annotations

import os
import re
import ssl
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import httpx

APP_ID = re.compile(r"^[a-z0-9]([a-z0-9-]{0,57}[a-z0-9])?$")
DEVICE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")
TYPES = ("robot", "drone", "vehicle", "sensor", "camera", "radio", "gateway")
STATES = ("idle", "moving", "working", "charging", "safe", "fault", "offline")


class DoorError(RuntimeError):
    """The gateway refused or did not take a batch; the message names the reason, never a value."""


@dataclass(frozen=True)
class Command:
    """One actuate command (#/$defs/command_decl): every call is approved by a person at that moment."""
    name: str
    title: str
    plan: str  # the sentence on the approval card; {arg} holes are filled from the arguments
    input: dict  # a closed JSON Schema 2020-12 object
    units: dict[str, str] = field(default_factory=dict)

    def declaration(self) -> dict:
        out = {"name": self.name, "title": self.title, "plan": self.plan, "input": self.input}
        return out | ({"units": dict(self.units)} if self.units else {})


@dataclass(frozen=True)
class Device:
    """A device's identity (#/$defs/device). Prefix the id with the app id: ids are unique on the box."""
    id: str
    type: str
    name: str
    vendor: str | None = None
    model: str | None = None
    standard: str | None = None
    simulator: bool = False
    capabilities: tuple[str, ...] = ()
    commands: tuple[Command, ...] = ()

    def __post_init__(self):
        if not DEVICE_ID.fullmatch(self.id) or self.type not in TYPES or not 0 < len(self.name) <= 80:
            raise ValueError("a device needs an id of letters, digits, _ and -, a known type and a name")

    def identity(self) -> dict:
        out: dict[str, Any] = {"type": self.type, "name": self.name}
        out |= {k: v for k, v in (("vendor", self.vendor), ("model", self.model), ("standard", self.standard)) if v}
        if self.simulator:
            out["simulator"] = True
        if self.capabilities:
            out["capabilities"] = list(self.capabilities)
        if self.commands:
            out["commands"] = [c.declaration() for c in self.commands]
        return out


class Door:
    """One integration's connection to its gateway."""

    def __init__(self, gateway_url: str, token: str, app_id: str, *, http: httpx.Client | None = None,
                 clock=time.time):
        if not APP_ID.fullmatch(app_id):
            raise ValueError("invalid app id")
        self.app_id, self.clock = app_id, clock
        self.http = http or httpx.Client(base_url=gateway_url, timeout=10, follow_redirects=False, trust_env=False)
        self._headers = {"Authorization": "Bearer " + token}
        self._devices: dict[str, Device] = {}
        self._revisions: dict[tuple[str, str], int] = {}

    @classmethod
    def from_env(cls, app_id: str | None = None) -> "Door":
        """The plugin Secret the gateway writes at install: ONEMIND_GATEWAY_URL, ONEMIND_PLUGIN_TOKEN and,
        when the box uses its own CA, ONEMIND_GATEWAY_CA. The app id comes from ONEMIND_APP_ID if not given."""
        url, token = os.environ["ONEMIND_GATEWAY_URL"], os.environ["ONEMIND_PLUGIN_TOKEN"]
        ca = os.environ.get("ONEMIND_GATEWAY_CA")
        verify: ssl.SSLContext | bool = ssl.create_default_context(cadata=ca) if ca else True
        http = httpx.Client(base_url=url, timeout=10, follow_redirects=False, trust_env=False, verify=verify)
        return cls(url, token, app_id or os.environ["ONEMIND_APP_ID"], http=http)

    # ---- devices and telemetry -------------------------------------------------------------
    def register(self, device: Device) -> None:
        """Post the device's identity; repeat it whenever its commands or name change."""
        self._devices[device.id] = device
        self.post([self._event(device.id, "identity", value=device.identity())])

    def position(self, device_id: str, lat: float, lon: float, *, alt_m: float | None = None,
                 heading_deg: float | None = None, speed_mps: float | None = None) -> dict:
        if lat == 0 and lon == 0:
            raise ValueError("0,0 is refused: it is almost always a missing fix")
        pos = {"lat": lat, "lon": lon} | {k: v for k, v in (("alt_m", alt_m), ("heading_deg", heading_deg)) if v is not None}
        return self._event(device_id, "position", position=pos,
                           **({"value": {"speed_mps": speed_mps}} if speed_mps is not None else {}))

    def state(self, device_id: str, state: str) -> dict:
        if state not in STATES:
            raise ValueError(f"state must be one of {', '.join(STATES)}")
        return self._event(device_id, "state", value=state)

    def battery(self, device_id: str, percent: float) -> dict:
        return self._event(device_id, "battery", value=round(max(0.0, min(100.0, percent)), 1), unit="%")

    def post(self, events: list[dict]) -> dict:
        """Send up to 100 events; raises DoorError when the gateway refuses one or the whole batch."""
        r = self.http.post(f"/v1/bridges/{self.app_id}/events", json={"events": events}, headers=self._headers)
        if r.status_code != 200:
            raise DoorError(f"the gateway answered {r.status_code} to the telemetry batch")
        report = r.json()
        if report.get("rejected"):
            raise DoorError("; ".join(x.get("reason", "refused") for x in report["rejected"])[:300])
        return report

    def _event(self, device_id: str, field_: str, **extra) -> dict:
        device = self._devices.get(device_id)
        if device is None:
            raise ValueError("register the device before posting its values")
        # Strictly higher for every new value of the same field (the intake keeps latest-wins by revision).
        key = (device_id, field_)
        rev = max(int(self.clock() * 1000), self._revisions.get(key, -1) + 1)
        self._revisions[key] = rev
        return {"id": device_id, "revision": rev, "kind": "asset", "name": "device", "field": field_,
                "time": datetime.fromtimestamp(self.clock(), UTC).isoformat(),
                "quality": "simulated" if device.simulator else "live", **extra}
