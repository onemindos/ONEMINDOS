# SPDX-License-Identifier: Apache-2.0
"""The phone as a light node (G8): what a paired phone says about itself, and the sensors it lends.

A phone is not a machine: it runs no workloads and publishes no NATS heartbeat. It reports over HTTPS from
a signed-in app session, `PUT /v1/me/phone-node`, and the box keeps the latest report per app install in
memory (a restart empties it and the phone's next report fills it again; nothing is invented).

Position is kept only while the report says `share_position` (the person's own switch on the phone); a
report without it clears the stored fix. `last_seen` is the gateway's clock, as for machines (nodes.py).

Lending a sensor is a request, never a switch: the box (an owner or an agent) asks for camera, microphone,
GPS or notifications; the request waits on the phone until the person allows or denies it there, and it
lapses after REQUEST_TTL_S. Allowing lends that one sensor for GRANT_TTL_S and nothing runs in between."""

from __future__ import annotations

import secrets
import threading
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from .jsonbody import JsonBody
from .ledger import iso
from .nodes import node_status

SENSORS = ("camera", "microphone", "gps", "notifications")
Sensor = Literal["camera", "microphone", "gps", "notifications"]
Network = Literal["wifi", "cellular", "ethernet", "offline", "other"]
REQUEST_TTL_S = 120
GRANT_TTL_S = 300
MAX_PHONES = 64
MAX_REQUESTS = 32


class PhoneReport(JsonBody):
    """What the phone sends: only what it chose to share. No serial, MAC, IP or contacts exist here."""
    model_config = {"extra": "forbid"}
    label: str = Field(min_length=1, max_length=80)
    battery_pct: int | None = Field(default=None, ge=0, le=100)
    charging: bool | None = None
    storage_free_bytes: int | None = Field(default=None, ge=0)
    storage_total_bytes: int | None = Field(default=None, ge=0)
    network: Network = "other"
    share_position: bool = False
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    accuracy_m: float | None = Field(default=None, ge=0)
    lends: list[Sensor] = Field(default_factory=list, max_length=4)

    @model_validator(mode="after")
    def _fit(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude go together")
        if self.latitude is not None and not self.share_position:
            raise ValueError("a position needs share_position")
        if (self.storage_free_bytes is not None and self.storage_total_bytes is not None
                and self.storage_free_bytes > self.storage_total_bytes):
            raise ValueError("free storage is more than total")
        return self


class PhonePosition(BaseModel):
    latitude: float
    longitude: float
    accuracy_m: float | None


class SensorGrant(BaseModel):
    sensor: Sensor
    until: str


class PhoneNode(BaseModel):
    id: str
    kind: Literal["phone"] = "phone"
    label: str
    status: Literal["online", "stale", "offline"]
    last_seen: str
    battery_pct: int | None
    charging: bool | None
    storage_free_bytes: int | None
    storage_total_bytes: int | None
    network: Network
    position: PhonePosition | None
    lends: list[Sensor]
    grants: list[SensorGrant]


class SensorRequest(BaseModel):
    id: str
    phone_id: str
    sensor: Sensor
    reason: str
    requested_by: str
    created_at: str
    expires_at: str
    state: Literal["pending", "allowed", "denied", "expired"]


class SensorAsk(JsonBody):
    model_config = {"extra": "forbid"}
    sensor: Sensor
    reason: str = Field(min_length=1, max_length=200)


class SensorAnswer(JsonBody):
    model_config = {"extra": "forbid"}
    allow: bool


class PhoneNodes:
    def __init__(self, clock: Callable[[], datetime]):
        self.clock = clock
        self._lock = threading.Lock()
        self._phones: dict[str, tuple[str, PhoneReport, datetime]] = {}  # id -> owner user id, report, seen
        self._requests: dict[str, dict] = {}
        self._grants: dict[tuple[str, str], datetime] = {}  # (phone id, sensor) -> until

    def report(self, user_id: str, phone_id: str, body: PhoneReport) -> bool:
        """Store one report; False when the table is full of other people's recent phones."""
        now = self.clock()
        with self._lock:
            known = self._phones.get(phone_id)
            if known is not None and known[0] != user_id:
                return False
            if known is None and len(self._phones) >= MAX_PHONES:
                return False
            self._phones[phone_id] = (user_id, body, now)
            if not body.lends:  # lending switched off on the phone: nothing stays granted
                for key in [k for k in self._grants if k[0] == phone_id]:
                    del self._grants[key]
        return True

    def owner_of(self, phone_id: str) -> str | None:
        with self._lock:
            item = self._phones.get(phone_id)
        return item[0] if item else None

    def forget(self, phone_id: str) -> None:
        with self._lock:
            self._phones.pop(phone_id, None)
            for key in [k for k in self._grants if k[0] == phone_id]:
                del self._grants[key]
            for rid in [r for r, v in self._requests.items() if v["phone_id"] == phone_id]:
                del self._requests[rid]

    def _view(self, pid: str, report: PhoneReport, seen: datetime, now: datetime) -> PhoneNode:
        age = (now - seen).total_seconds()
        pos = (PhonePosition(latitude=report.latitude, longitude=report.longitude, accuracy_m=report.accuracy_m)
               if report.share_position and report.latitude is not None and report.longitude is not None else None)
        grants = [SensorGrant(sensor=s, until=iso(u)) for (p, s), u in sorted(self._grants.items())
                  if p == pid and u > now]
        # A phone that said it is offline, or has not reported for a while, is not "online".
        status = "offline" if report.network == "offline" else node_status(age)
        return PhoneNode(id=pid, label=report.label, status=status, last_seen=iso(seen), battery_pct=report.battery_pct,
                         charging=report.charging, storage_free_bytes=report.storage_free_bytes,
                         storage_total_bytes=report.storage_total_bytes, network=report.network, position=pos,
                         lends=list(report.lends), grants=grants)

    def list(self, user_id: str) -> list[PhoneNode]:
        now = self.clock()
        with self._lock:
            return sorted((self._view(p, r, s, now) for p, (u, r, s) in self._phones.items() if u == user_id),
                          key=lambda n: n.id)

    def get(self, user_id: str, phone_id: str) -> PhoneNode | None:
        now = self.clock()
        with self._lock:
            item = self._phones.get(phone_id)
            return self._view(phone_id, item[1], item[2], now) if item and item[0] == user_id else None

    def ask(self, user_id: str, phone_id: str, body: SensorAsk, requested_by: str) -> SensorRequest | str:
        """File a request. Returns the request, or the reason it was refused."""
        now = self.clock()
        with self._lock:
            item = self._phones.get(phone_id)
            if item is None or item[0] != user_id:
                return "unknown"
            if body.sensor not in item[1].lends:
                return "not_lent"
            live = [r for r in self._requests.values() if r["phone_id"] == phone_id and r["state"] == "pending"
                    and r["expires_at"] > now]
            if len(live) >= MAX_REQUESTS:
                return "busy"
            for r in live:
                if r["sensor"] == body.sensor:
                    return self._request_view(r, now)  # the same ask is still waiting: no second prompt
            rid = "psr_" + secrets.token_hex(10)
            self._requests[rid] = {"id": rid, "phone_id": phone_id, "sensor": body.sensor, "reason": body.reason,
                                   "requested_by": requested_by, "created_at": now,
                                   "expires_at": now + timedelta(seconds=REQUEST_TTL_S), "state": "pending"}
            if len(self._requests) > 4 * MAX_REQUESTS:  # keep the table small: drop the oldest finished ones
                done = sorted((r for r in self._requests.values() if r["state"] != "pending"),
                              key=lambda r: r["created_at"])
                for r in done[: len(self._requests) - 4 * MAX_REQUESTS]:
                    del self._requests[r["id"]]
            return self._request_view(self._requests[rid], now)

    @staticmethod
    def _request_view(r: dict, now: datetime) -> SensorRequest:
        state = "expired" if r["state"] == "pending" and r["expires_at"] <= now else r["state"]
        return SensorRequest(id=r["id"], phone_id=r["phone_id"], sensor=r["sensor"], reason=r["reason"],
                             requested_by=r["requested_by"], created_at=iso(r["created_at"]),
                             expires_at=iso(r["expires_at"]), state=state)

    def requests(self, user_id: str, phone_id: str, *, pending_only: bool) -> list[SensorRequest]:
        now = self.clock()
        with self._lock:
            item = self._phones.get(phone_id)
            if item is None or item[0] != user_id:
                return []
            out = [self._request_view(r, now) for r in self._requests.values() if r["phone_id"] == phone_id]
        out.sort(key=lambda r: r.created_at)
        return [r for r in out if r.state == "pending"] if pending_only else out

    def answer(self, user_id: str, phone_id: str, request_id: str, allow: bool) -> SensorRequest | str:
        """The person on the phone decides. Only that phone can; a lapsed request cannot be allowed."""
        now = self.clock()
        with self._lock:
            item = self._phones.get(phone_id)
            r = self._requests.get(request_id)
            if item is None or item[0] != user_id or r is None or r["phone_id"] != phone_id:
                return "unknown"
            if r["state"] != "pending" or r["expires_at"] <= now:
                return "closed"
            r["state"] = "allowed" if allow else "denied"
            if allow:
                self._grants[(phone_id, r["sensor"])] = now + timedelta(seconds=GRANT_TTL_S)
            return self._request_view(r, now)
