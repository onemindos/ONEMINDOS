# SPDX-License-Identifier: Apache-2.0
"""Integration devices (J3): the device door, served from the one device registry.

PUT /v1/integration-devices/{id} registers a device, POST .../telemetry publishes position and battery,
GET lists them (map, Devices panel, Legacy), GET /cot gives the same devices as CoT for the TAK bridge.
The rows are the same ones GET /v1/integrations/devices and the Fabric read (integration_devices/registry.py):
a device an integration joined through the bridge intake is listed, drawn and sent to TAK here too.
Moving anything is `device.command`, a physical action: a person approves it every time, with a passkey
and a hold, and the approved command waits in the device's outbox for its adapter. Only an owner (or a
token an owner minted with integrations:write) writes; AI never files a command (requesters: person only).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI, Path, Response
from ..actions import FeatureAction
from ..auth import Principal
from ..bridges import may_read
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..executors import ExecResult
from ..identity.scopes import register_route_scope
from ..integration_devices.devices import (COMMANDS_MAX, DEVICE_ID, DeviceCommand, DeviceRegistration, IntegrationDevice,
                                           IntegrationDeviceRow, Telemetry, cot_event, record_of, to_device,
                                           with_telemetry)
from ..integration_devices.registry import normalize_door_record, shared
from ..ledger import iso

ORDER = 254
BASE = "/v1/integration-devices"
register_route_scope("GET,HEAD", BASE, ("nodes:read",))
register_route_scope("GET,HEAD", BASE + "/cot", ("nodes:read",))
register_route_scope("GET,HEAD", BASE + "/[^/]+/commands", ("integrations:write",))  # the adapter polls its approved commands
register_route_scope("PUT,POST,DELETE", BASE + "/.*", ("integrations:write",))
READ = {"security": [{"bearer": ["nodes:read"]}]}
WRITE = {"security": [{"bearer": ["integrations:write"]}]}
DeviceId = Annotated[str, Path(pattern=DEVICE_ID, max_length=64)]


def register(app: FastAPI, gw: Gateway) -> None:
    registry = shared(app, gw)

    def owner(p: Principal = Depends(gw.principal)) -> Principal:
        if not p.is_owner:
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": "write integration devices"})
            raise ApiError(403, "permission_denied", "Only an owner can write integration devices")
        return p

    def reader(p: Principal = Depends(gw.principal)) -> Principal:
        if not may_read(p, "public"):  # public-class assets: owners and adults, as /v1/integrations/devices
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": "read integration devices"})
            raise ApiError(403, "permission_denied", "Only owners and adults read integration devices")
        return p

    def exists(params: dict, _: Principal) -> None:
        with gw.db.session() as s:
            if s.get(IntegrationDeviceRow, params["device_id"]) is None:
                raise ApiError(409, "stale_precondition", "That device is not registered", reason="device_unknown")

    def queue(action, finish) -> None:
        with gw.db.session.begin() as s:
            row = s.get(IntegrationDeviceRow, action.params["device_id"])
            if row is None:
                finish(ExecResult("failed", "The device is no longer registered."))
                return
            sent = [*record_of(row).outbox, {"action_id": action.id, "command": action.params["command"],
                                             "args": action.params.get("args", {})}][-COMMANDS_MAX:]
            row.record = {**row.record, "outbox": sent}
        finish(ExecResult("succeeded", "Approved. The command waits for the device's adapter."))

    gw.actions.register_type("device.command", FeatureAction(
        "actuate", queue, frozenset({"person"}), params_model=DeviceCommand, check_request=exists, physical=True,
        preview_for=lambda p: {"kind": "text", "text": f"Send {p['command']} to {p['device_id']}"},
    ))

    @app.get(BASE, tags=["integrations"], operation_id="integrationdevices.list", responses=error_responses(401, 403), openapi_extra=READ)
    def list_devices(_: Principal = Depends(reader)) -> list[IntegrationDevice]:
        return registry.devices()

    @app.get(BASE + "/cot", tags=["integrations"], operation_id="integrationdevices.cot",
             response_class=Response, responses={200: {"content": {"application/xml": {"schema": {"type": "string"}}}},
                                                 **error_responses(401, 403)}, openapi_extra=READ)
    def cot(_: Principal = Depends(reader)) -> Response:
        """Every device with a position as one CoT event, for the TAK bridge to forward."""
        now = gw.clock()
        events = [e for d in registry.devices() if (e := cot_event(d, now))]
        return Response("<events>" + "".join(events) + "</events>", media_type="application/xml")

    @app.put(BASE + "/{device_id}", tags=["integrations"], operation_id="integrationdevices.register",
             responses=error_responses(401, 403, 409, 422), openapi_extra=WRITE)
    def put_device(device_id: DeviceId, body: DeviceRegistration, p: Principal = Depends(owner)) -> IntegrationDevice:
        now = gw.clock()
        with gw.db.session.begin() as s:
            row = s.get(IntegrationDeviceRow, device_id)
            current = record_of(row).model_dump() if row else {}
            if row is not None and current["integration_id"] != body.integration_id:
                raise ApiError(409, "conflict", "Another integration already registered a device with this id",
                               reason="device_id_taken")
            record = normalize_door_record({**current, **body.model_dump(), "outbox": current.get("outbox", []),
                                            "last_seen": current.get("last_seen") or iso(now)}, now)
            if row is None:
                row = IntegrationDeviceRow(id=device_id, record=record, updated_at=now)
                s.add(row)
            else:
                row.record, row.updated_at = record, now
            s.flush()
            out = to_device(row)
        gw.audit.append("integration.device_registered", p.as_dict(), None,
                        {"device_id": device_id, "type": body.type, "integration_id": body.integration_id})
        return out

    @app.post(BASE + "/{device_id}/telemetry", tags=["integrations"], operation_id="integrationdevices.telemetry",
              responses=error_responses(401, 403, 404, 409, 422), openapi_extra=WRITE)
    def post_telemetry(device_id: DeviceId, body: Telemetry, p: Principal = Depends(owner)) -> IntegrationDevice:
        with gw.db.session.begin() as s:
            row = s.get(IntegrationDeviceRow, device_id)
            if row is None:
                raise ApiError(404, "not_found", "Register the device first")
            if record_of(row).type is None:  # joined through the bridge, no contract identity yet
                raise ApiError(409, "stale_precondition", "The device has no identity yet; register it first",
                               reason="device_unknown")
            row.record, row.updated_at = with_telemetry(row.record, body, gw.clock()), gw.clock()
            s.flush()
            return to_device(row)

    @app.get(BASE + "/{device_id}/commands", tags=["integrations"], operation_id="integrationdevices.commands",
             responses=error_responses(401, 403, 404), openapi_extra=WRITE)
    def commands(device_id: DeviceId, _: Principal = Depends(owner)) -> list[dict]:
        """Approved commands waiting for the adapter, oldest first."""
        with gw.db.session() as s:
            row = s.get(IntegrationDeviceRow, device_id)
            if row is None:
                raise ApiError(404, "not_found", "No such device")
            return record_of(row).outbox

    @app.delete(BASE + "/{device_id}", tags=["integrations"], operation_id="integrationdevices.remove", status_code=204,
                responses=error_responses(401, 403, 404), openapi_extra=WRITE)
    def remove(device_id: DeviceId, p: Principal = Depends(owner)) -> Response:
        with gw.db.session.begin() as s:
            row = s.get(IntegrationDeviceRow, device_id)
            if row is None:
                raise ApiError(404, "not_found", "No such device")
            s.delete(row)
        gw.audit.append("integration.device_removed", p.as_dict(), None, {"device_id": device_id})
        return Response(status_code=204)
