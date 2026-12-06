# SPDX-License-Identifier: Apache-2.0
"""Integration devices (J3): the device door, served from the one device registry.

PUT /v1/integration-devices/{id} registers a device, POST .../telemetry publishes position and battery,
GET lists them (map, Devices panel, Legacy), GET /cot gives the same devices as CoT for the TAK bridge.
The rows are the same ones GET /v1/integrations/devices and the Fabric read (integration_devices/registry.py):
a device an integration joined through the bridge intake is listed, drawn and sent to TAK here too.
Moving anything is `device.command`, a physical action: a person approves it every time, with a passkey
and a hold. Only an owner (or a token an owner minted with integrations:write) writes; AI never files a
command (requesters: person only).

What a command's status says is what happened (alpha truth batch). Approval only queues it, so the action
stays `dispatched`:
- queued: waiting in the device's outbox; GET .../commands shows it;
- delivered: the adapter collected it with POST .../commands/claim, which hands each command out exactly
  once (never twice, never while a Stop holds);
- the adapter's POST .../commands/{action_id}/ack finishes the action `succeeded` (done) or `failed`;
- expiry (COMMAND_TTL_S): a queued command nobody collected ends `failed`, nothing was sent; a delivered
  one never confirmed ends `outcome_unknown`. A gateway restart marks pending ones `outcome_unknown`
  (the generic reconcile), and their outbox entries are dropped, never delivered afterwards.

Two command paths, one per kind of adapter, never both for one device:
- `integration.actuate` (integrations.py) is the push path: an installed integration plugin with a backend
  gets the command at approval over a dispatch-token call and answers in the same call;
- `device.command` (here) is the pull path: a device registered at this door has no reachable backend, so its
  adapter polls with its own integrations:write token and acknowledges.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI, Path, Response
from sqlalchemy import select
from ..actions import FeatureAction
from ..auth import Principal
from ..bridges import may_read
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..executors import ExecResult
from ..identity.scopes import register_route_scope
from datetime import datetime, timedelta

from ..integration_devices.devices import (COMMAND_TTL_S, COMMANDS_MAX, DEVICE_ID, CommandAck, DeviceCommand,
                                           DeviceRegistration, IntegrationDevice, IntegrationDeviceRow, QueuedCommand,
                                           Telemetry, cot_event, record_of, to_device, with_telemetry)
from ..integration_devices.registry import normalize_door_record, shared
from ..ledger import iso

ORDER = 254
BASE = "/v1/integration-devices"
register_route_scope("GET,HEAD", BASE, ("nodes:read",))
register_route_scope("GET,HEAD", BASE + "/cot", ("nodes:read",))
register_route_scope("GET,HEAD", BASE + "/[^/]+/commands", ("integrations:write",))  # the adapter reads its pending commands
register_route_scope("PUT,POST,DELETE", BASE + "/.*", ("integrations:write",))
READ = {"security": [{"bearer": ["nodes:read"]}]}
WRITE = {"security": [{"bearer": ["integrations:write"]}]}
DeviceId = Annotated[str, Path(pattern=DEVICE_ID, max_length=64)]
ActionId = Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]
DEVICE_COMMAND = "device.command"
NOT_SENT = "nothing was sent to the device"
RESTARTED = "The box restarted before this was sent; nothing was sent to the device. Send it again if it is still wanted."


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

    def end(action_id: str, outcome: str, message: str) -> None:
        """Finish a pending device.command (idempotent: an action already ended stays as it is)."""
        gw.actions.finish(action_id, outcome, message)

    def settle(row: IntegrationDeviceRow, now: datetime) -> tuple[list[dict], list[tuple[str, str, str]]]:
        """The outbox without entries that ended: expired ones, and ones whose action is no longer
        dispatched (a restart marked it outcome_unknown). Returns (kept, endings to apply after commit)."""
        kept, endings = [], []
        for entry in record_of(row).outbox:
            action = gw.actions.repo.get(entry.get("action_id", ""))
            if "state" not in entry or action is None or action.state != "dispatched":
                continue  # an entry from before the lifecycle, or an action that already ended: drop it unsent
            if now >= datetime.fromisoformat(entry["expires_at"]):
                if entry["state"] == "queued":
                    endings.append((entry["action_id"], "failed",
                                    f"The adapter did not collect the command in time; {NOT_SENT}."))
                else:
                    endings.append((entry["action_id"], "outcome_unknown",
                                    "The adapter collected the command but never confirmed it; check the device."))
                continue
            kept.append(entry)
        return kept, endings

    def pending(device_id: str, change=None) -> list[dict]:
        """Settle a device's outbox under a row lock, optionally change it, and apply the endings after commit.
        `change(kept, now)` returns (new outbox, result, more endings)."""
        now = gw.clock()
        with gw.db.session.begin() as s:
            row = s.get(IntegrationDeviceRow, device_id, with_for_update=True)
            if row is None:
                raise ApiError(404, "not_found", "No such device")
            kept, endings = settle(row, now)
            result: object = kept
            if change is not None:
                kept, result, more = change(kept, now)
                endings += more
            if kept != record_of(row).outbox:
                row.record = {**row.record, "outbox": kept}
        for ending in endings:
            end(*ending)
        if isinstance(result, ApiError):
            raise result
        return result  # type: ignore[return-value]

    def queue(action, finish) -> None:
        now = gw.clock()
        refused = None
        with gw.db.session.begin() as s:
            row = s.get(IntegrationDeviceRow, action.params["device_id"], with_for_update=True)
            if row is None:
                refused = f"The device is no longer registered; {NOT_SENT}."
            else:
                kept, endings = settle(row, now)
                if len(kept) >= COMMANDS_MAX:
                    refused = f"The device already has {COMMANDS_MAX} commands waiting; {NOT_SENT}."
                else:
                    kept.append(QueuedCommand(
                        action_id=action.id, command=action.params["command"], args=action.params.get("args", {}),
                        state="queued", queued_at=iso(now), expires_at=iso(now + timedelta(seconds=COMMAND_TTL_S)),
                    ).model_dump())
                row.record = {**row.record, "outbox": kept}
        if row is not None:
            for ending in endings:
                end(*ending)
        if refused:
            finish(ExecResult("failed", refused))
        # Otherwise the action stays dispatched: queued, not done, until the adapter acknowledges or it expires.

    def reconcile_after_restart() -> None:
        """Startup: a device.command a previous gateway process left accepted or dispatched. One the adapter never
        collected was never sent, so it ends failed with a plain reason (the person can send it again); one the
        adapter collected but never confirmed has an unknown effect. Its outbox entry goes either way, so a command
        that sat through a restart is never handed out later as if it were fresh."""
        open_ = [a for a in gw.actions.repo.list(states={"accepted", "dispatched"}) if a.type == DEVICE_COMMAND]
        if not open_:
            return
        delivered: set[str] = set()
        ids = {a.id for a in open_}
        with gw.db.session.begin() as s:
            for row in s.execute(select(IntegrationDeviceRow).with_for_update()).scalars().all():
                outbox = record_of(row).outbox
                kept = [e for e in outbox if e.get("action_id") not in ids]
                delivered |= {e["action_id"] for e in outbox if e.get("action_id") in ids and e.get("state") == "delivered"}
                if kept != outbox:
                    row.record = {**row.record, "outbox": kept}
        for a in open_:
            if a.id in delivered:
                gw.actions.finish(a.id, "outcome_unknown", "The box restarted after the device's adapter collected the "
                                  "command and before it confirmed it; check the device.",
                                  from_states=frozenset({"accepted", "dispatched"}))
            else:
                gw.actions.finish(a.id, "failed", RESTARTED, from_states=frozenset({"accepted", "dispatched"}))

    reconcile_after_restart()

    gw.actions.register_type(DEVICE_COMMAND, FeatureAction(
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
    def commands(device_id: DeviceId, _: Principal = Depends(owner)) -> list[QueuedCommand]:
        """Approved commands not yet finished, oldest first, each `queued` or `delivered`. Reading hands
        nothing out: the adapter collects with POST .../commands/claim."""
        return [QueuedCommand(**e) for e in pending(device_id)]

    @app.post(BASE + "/{device_id}/commands/claim", tags=["integrations"], operation_id="integrationdevices.commands_claim",
              responses=error_responses(401, 403, 404), openapi_extra=WRITE)
    def claim(device_id: DeviceId, p: Principal = Depends(owner)) -> list[QueuedCommand]:
        """The adapter collects its queued commands, oldest first. Each is handed out exactly once: it is
        `delivered` from then on and never returned by a later claim. While a Stop holds, queued commands
        end `failed` and none is handed out."""
        def take(kept: list[dict], now: datetime):
            out, endings, left = [], [], []
            for entry in kept:
                if entry["state"] != "queued":
                    left.append(entry)
                    continue
                action = gw.actions.repo.get(entry["action_id"])
                if action is not None and gw.actions.stop_held(action):
                    endings.append((entry["action_id"], "failed", f"A Stop held the command; {NOT_SENT}."))
                    continue
                entry = {**entry, "state": "delivered", "delivered_at": iso(now)}
                out.append(entry)
                left.append(entry)
            return left, out, endings
        taken = pending(device_id, take)
        if taken:
            gw.audit.append("integration.device_commands_delivered", p.as_dict(), None,
                            {"device_id": device_id, "action_ids": [e["action_id"] for e in taken]})
        return [QueuedCommand(**e) for e in taken]

    @app.post(BASE + "/{device_id}/commands/{action_id}/ack", tags=["integrations"],
              operation_id="integrationdevices.commands_ack", responses=error_responses(401, 403, 404, 409, 422),
              openapi_extra=WRITE)
    def ack(device_id: DeviceId, action_id: ActionId, body: CommandAck, p: Principal = Depends(owner)) -> QueuedCommand:
        """The adapter's answer for one delivered command: done finishes the action `succeeded`, failed
        finishes it `failed`. A command it never collected cannot be acknowledged (409)."""
        def answer(kept: list[dict], now: datetime):
            entry = next((e for e in kept if e["action_id"] == action_id), None)
            if entry is None:
                return kept, ApiError(404, "not_found", "No pending command with that id on this device"), []
            if entry["state"] != "delivered":
                return kept, ApiError(409, "stale_precondition", "Collect the command before acknowledging it",
                                      reason="command_not_collected"), []
            if body.result == "done":
                ending = (action_id, "succeeded", "The device's adapter confirmed the command.")
            else:
                ending = (action_id, "failed", f"The device's adapter reported a failure: {body.detail}"[:300])
            return [e for e in kept if e is not entry], entry, [ending]
        entry = pending(device_id, answer)
        gw.audit.append("integration.device_command_acknowledged", p.as_dict(), action_id,
                        {"device_id": device_id, "result": body.result})
        return QueuedCommand(**entry)

    @app.delete(BASE + "/{device_id}", tags=["integrations"], operation_id="integrationdevices.remove", status_code=204,
                responses=error_responses(401, 403, 404), openapi_extra=WRITE)
    def remove(device_id: DeviceId, p: Principal = Depends(owner)) -> Response:
        with gw.db.session.begin() as s:
            row = s.get(IntegrationDeviceRow, device_id)
            if row is None:
                raise ApiError(404, "not_found", "No such device")
            outbox = record_of(row).outbox
            s.delete(row)
        for entry in outbox:  # its pending commands end honestly: queued ones were never sent
            if entry.get("state") == "delivered":
                end(entry["action_id"], "outcome_unknown", "The device was removed after its adapter collected the "
                    "command and before it confirmed it; check the device.")
            elif entry.get("state") == "queued":
                end(entry["action_id"], "failed", f"The device was removed; {NOT_SENT}.")
        gw.audit.append("integration.device_removed", p.as_dict(), None, {"device_id": device_id})
        return Response(status_code=204)
