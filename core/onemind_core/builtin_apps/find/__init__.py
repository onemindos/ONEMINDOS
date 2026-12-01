# SPDX-License-Identifier: Apache-2.0
"""Private, per-install Find state. Coordinates never enter the shared search index or bus."""

from datetime import datetime, timedelta
from hashlib import sha256
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ...devices.service import device_id
from ...errors import ApiError
from ...identity import ctx_of
from ...jsonbody import JsonBody
from ...executors import ExecResult
from ..records import atomic_write

RING = "find.ring"


class FindLocation(BaseModel):
    latitude: float
    longitude: float
    recorded_at: datetime


class FindConsent(BaseModel):
    location_enabled: bool
    ring_enabled: bool
    ring_pending: bool
    ring_id: UUID | None


class FindDevice(BaseModel):
    id: str
    label: str
    kind: Literal["phone", "browser", "app", "unknown"]
    last_seen_at: datetime | None
    current: bool
    location: FindLocation | None
    location_enabled: bool
    ring_available: bool


class FindView(BaseModel):
    devices: list[FindDevice]
    current: FindConsent | None


class FindUpdate(JsonBody):
    model_config = ConfigDict(extra="forbid")
    location_enabled: bool | None = None
    ring_enabled: bool | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90, allow_inf_nan=False)
    longitude: float | None = Field(default=None, ge=-180, le=180, allow_inf_nan=False)
    acknowledge_ring: UUID | None = None

    @model_validator(mode="after")
    def complete_position(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be sent together")
        if self.latitude is not None and self.location_enabled is not None:
            raise ValueError("enable location before sending coordinates")
        return self


class FindState(BaseModel):
    location_enabled: bool = False
    ring_epoch: UUID | None = None
    location: FindLocation | None = None
    ring_id: UUID | None = None
    ring_until: datetime | None = None
    last_key: str | None = None
    last_body: str | None = None

    def consent(self, now: datetime) -> FindConsent:
        pending = self.ring_epoch is not None and self.ring_until is not None and self.ring_until > now
        return FindConsent(location_enabled=self.location_enabled, ring_enabled=self.ring_epoch is not None,
                           ring_pending=pending, ring_id=self.ring_id if pending else None)


class Find:
    def __init__(self, app, gw):
        self.app = app
        self.gw = gw
        self.builtins = app.state.builtin_apps
        self.entry = self.builtins.registry["find"]
        self.records = self.builtins.records
        self.devices = app.state.my_devices

    def session(self, request, p):
        ctx = ctx_of(request)
        if not (ctx and ctx.session and ctx.user and p.is_owner and self.builtins.allows(self.entry, request, p)):
            raise self.app.state.identity.deny(p, "open Find", reason="session_required", tell=True)
        return ctx.session

    @staticmethod
    def current_id(session):
        if session.install_id and session.transport == "bearer":
            return device_id(session.user_id, f"install:{session.install_id}")
        return None

    def path(self, id):
        return self.records.app_dir(self.entry) / f"{id}.json"

    def read(self, id):
        try:
            return FindState.model_validate_json(self.path(id).read_bytes())
        except FileNotFoundError:
            return FindState()

    def write(self, id, state):
        atomic_write(self.path(id), state.model_dump_json())

    def view(self, session):
        current_id = self.current_id(session)
        with self.records.locked(self.entry):
            devices = self.devices.devices(session.user_id, session.id)
            result = []
            for device in devices:
                state = self.read(device.id)
                result.append(FindDevice(id=device.id, label=device.label, kind=device.kind, current=device.current,
                                         last_seen_at=device.last_seen(), location=state.location,
                                         location_enabled=state.location_enabled, ring_available=state.ring_epoch is not None))
            current = self.read(current_id).consent(self.gw.clock()) if current_id else None
        return FindView(devices=result, current=current)

    def update(self, session, body, p, key):
        id = self.current_id(session)
        if not id:
            raise self.app.state.identity.deny(p, "change this device’s Find settings", reason="paired_install_required", tell=True)
        now = self.gw.clock()
        with self.records.locked(self.entry):
            if not any(d.id == id and d.current for d in self.devices.devices(session.user_id, session.id)):
                raise self.app.state.identity.deny(p, "change this device’s Find settings", reason="device_unpaired", tell=True)
            state = self.read(id)
            signature = sha256(body.model_dump_json().encode()).hexdigest()
            if state.last_key == key:
                if signature != state.last_body:
                    raise ApiError(409, "conflict", "this key was used for another Find update")
                return state.consent(now)
            before = state.model_copy()
            if body.location_enabled is not None:
                state.location_enabled = body.location_enabled
                if not state.location_enabled:
                    state.location = None
            if body.ring_enabled is False:
                state.ring_epoch = state.ring_id = state.ring_until = None
            elif body.ring_enabled and state.ring_epoch is None:
                state.ring_epoch = uuid4()
            if body.latitude is not None:
                if not state.location_enabled:
                    raise ApiError(409, "conflict", "location sharing is off on this device")
                state.location = FindLocation(latitude=body.latitude, longitude=body.longitude, recorded_at=now)
            if body.acknowledge_ring:
                if body.acknowledge_ring != state.consent(now).ring_id:
                    raise ApiError(409, "conflict", "this sound request is no longer pending")
                state.ring_id = state.ring_until = None
            if state != before:
                state.last_key = key
                state.last_body = signature
                self.write(id, state)
                self.gw.events.publish_event("find", "device_updated", {}, principal=p.as_dict())
        return state.consent(now)

    def remove_device(self, request, p, id):
        if not self.records.app_dir(self.entry).is_dir():
            return self.devices.remove(ctx_of(request), p, id)
        with self.records.locked(self.entry):
            result = self.devices.remove(ctx_of(request), p, id)
            if result["removed"]:
                self.path(id).unlink(missing_ok=True)
            return result

    def eligible(self, user_id, id):
        if not any(d.id == id for d in self.devices.devices(user_id)):
            raise ApiError(404, "not_found", "paired device not found")
        state = self.read(id)
        if state.ring_epoch is None:
            raise ApiError(409, "conflict", "ring requests are off on that device")
        return state

    def request_ring(self, session, id, p, key):
        with self.records.locked(self.entry):
            state = self.eligible(session.user_id, id)
            epoch = str(state.ring_epoch)
        return self.gw.actions.request_feature(
            p, RING, {"device_id": id, "ring_epoch": epoch},
            idempotency_key=f"find-ring:{p.id}:{key}", expires_at=self.gw.clock() + timedelta(minutes=5),
            pending_cap=True,
        )[0]

    def queue_ring(self, action, finish):
        requester = action.requested_by
        approved = self.gw.actions.get(action.id).get("decided_by") or {}
        if approved.get("id") != requester["id"] or "find" in self.gw.disabled_apps():
            finish(ExecResult("failed", "the person who owns the device must approve"))
            return
        id = action.params["device_id"]
        now = self.gw.clock()
        with self.records.locked(self.entry):
            try:
                state = self.eligible(requester["id"], id)
                if str(state.ring_epoch) != action.params["ring_epoch"] or state.consent(now).ring_pending:
                    raise ApiError(409, "conflict", "device consent changed or a ring is already pending")
                state.ring_id = uuid4()
                state.ring_until = now + timedelta(minutes=2)
                self.write(id, state)
            except ApiError as exc:
                finish(ExecResult("failed", exc.message))
                return
        self.gw.events.publish_event("find", "ring_queued", {}, principal=requester)
        finish(ExecResult("succeeded", "ring request queued for the device"))
