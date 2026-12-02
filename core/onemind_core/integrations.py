# SPDX-License-Identifier: Apache-2.0
"""One door for devices (lane J1): an integration is a plugin with a device bridge.

Contract: sdk/contracts/integrations.md. Schema: sdk/schema/onemind.integration.schema.json.

Nothing here is a second plugin system. An *integration* is an installed app whose approved
install snapshot (plugins.models.PluginInstallRow) has a plugin principal with a backend and a
bridge that emits `asset` `device` (sdk/contracts/connectors.md). So it already has its own key
(the plugin token), the owner's install approval with its grants, revocation, and the bridge
intake that publishes `onemind.asset.device.<id>.<field>` for OneMap. This module adds the three
things a device needs on top:

1. **Devices**: the latest identity, state, battery and position of each device, read from the
   bridge's latest-per-entity store (the record), for the Fabric, OneMap and the CLI.
2. **Actuate**: the action type `integration.actuate`, registered physical, so a person approves
   every command that moves or switches something, at that moment, with passkey and hold, never a
   standing approval or an automation, and never while the motion lockout or a Stop holds it. Only
   after approval the gateway sends the command once to the adapter with a dispatch token bound to
   the body (plugins.dispatch). Read and write commands stay the app's own manifest tools.
3. **Stop**: StopService calls `stop_all` for a Stop of everything or of physical; every
   integration gets the stop, no approval needed, and its target is confirmed only when the
   adapter answers that every device reached its safe state.
"""

from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker
from pydantic import BaseModel, ConfigDict, Field

from . import subjects
from .actions import FeatureAction
from .auth import Principal
from .bridges import BridgeRepository, may_read
from .errors import ApiError
from .executors import ExecResult
from .plugins import dispatch

ACTUATE = "integration.actuate"
ASSET_CLASS = "device"
SCHEMA_FILE = "onemind.integration.schema.json"
STATES = frozenset({"idle", "moving", "working", "charging", "safe", "fault", "offline"})  # #/$defs/telemetry state
_HOLE = re.compile(r"\{([a-z][a-z0-9_]{0,39})\}")


@lru_cache(maxsize=1)
def schema() -> dict:
    for base in subjects._SCHEMA_DIR_CANDIDATES:
        if (base / SCHEMA_FILE).is_file():
            return json.loads((base / SCHEMA_FILE).read_text())
    raise subjects.RegistryError(f"{SCHEMA_FILE} not found")


def problems(definition: str, obj: object) -> list[str]:
    """Plain reasons `obj` does not fit `#/$defs/<definition>`; empty when it fits."""
    doc = schema()
    validator = Draft202012Validator({"$ref": f"#/$defs/{definition}", "$defs": doc["$defs"]},
                                     format_checker=FormatChecker())
    return [f"{'.'.join(str(x) for x in e.absolute_path) or definition}: {e.message}"[:200]
            for e in sorted(validator.iter_errors(obj), key=lambda e: list(e.absolute_path))]


def is_integration(manifest: object) -> bool:
    """The integration kind of the plugin system: a plugin principal with a backend and a device bridge."""
    try:
        spec = manifest["spec"]
        plugin, bridge = spec["plugin"], spec["extensions"]["bridge"]
        return (plugin.get("principal") is True and isinstance(plugin.get("backend"), dict)
                and any(e.get("kind") == "asset" and e.get("name") == ASSET_CLASS for e in bridge["emits"]))
    except (AttributeError, KeyError, TypeError):
        return False


def stop_subject(app_id: str) -> str:
    """The bus copy of a stop for one integration (kind plugin, gateway publisher)."""
    return f"onemind.plugin.{app_id}.stop"


class ActuateParams(BaseModel):
    """POST /v1/actions type integration.actuate: one declared command on one device."""
    model_config = ConfigDict(extra="forbid")
    app_id: str = Field(pattern=r"^[a-z0-9]([a-z0-9-]{0,57}[a-z0-9])?$")
    device_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")
    command: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,39}$")
    args: dict[str, Any] = Field(default_factory=dict)


class Integrations:
    def __init__(self, gw):
        self.gw = gw
        self.repo = BridgeRepository(gw.db)
        gw.actions.register_type(ACTUATE, FeatureAction(
            risk="actuate", run=self.run, requesters=frozenset({"person", "agent"}), params_model=ActuateParams,
            check_request=self.check_request, check=self.check, physical=True,
            limits_for=self.limits, preview_for=self.preview,
        ))

    # ---- what is joined ---------------------------------------------------------------------
    def installed(self) -> dict[str, dict]:
        """Installed, running integrations by app id (a stopped or removed one is left out)."""
        out = {}
        for app_id, manifest in self.repo.installs().items():
            state = self.gw.repo.get_app_state(app_id)
            if state is not None and state.status == "installed" and is_integration(manifest):
                out[app_id] = manifest
        return out

    @staticmethod
    def may_read(p: Principal) -> bool:
        """Device values are public-class assets: owners and adults read them (as GET /v1/bridges/<id>/latest)."""
        return may_read(p, "public")

    def reader(self, p: Principal) -> None:
        if not self.may_read(p):
            self.gw.events.publish_event("authz", "denied", {"attempted": "read integrations", "reason": "people_only"},
                                         principal=p.as_dict(), severity="warning")
            raise ApiError(403, "permission_denied", "only owners and adults read integrations")

    def listing(self) -> list[dict]:
        """GET /v1/integrations: each running integration and how many devices it registered."""
        devices = self.devices()
        return [{"id": app_id, "name": (m.get("metadata") or {}).get("name") or app_id,
                 "devices": sum(d["integration"] == app_id for d in devices),
                 "simulated": any(d["simulated"] for d in devices if d["integration"] == app_id)}
                for app_id, m in sorted(self.installed().items())]

    def fabric_nodes(self) -> list[dict]:
        """GET /v1/fabric: each device as a Fabric node of kind device, beside the hub, workers and leaves."""
        return [{"node_id": d["id"], "kind": "device", "type": d["type"], "hostname": d["name"],
                 "integration": d["integration"], "state": d["state"] or "unknown", "simulated": d["simulated"],
                 "last_seen": d["last_seen"]} for d in self.devices()]

    def devices(self) -> list[dict]:
        """Every device of every running integration, from the bridge's latest values (the record)."""
        found: dict[tuple[str, str], dict] = {}
        for app_id in sorted(self.installed()):
            for row in self.repo.latest(app_id):
                if row.kind != "asset" or row.name != ASSET_CLASS or row.datapoint is None:
                    continue
                d = found.setdefault((app_id, row.entity), {
                    "id": row.entity, "kind": "device", "integration": app_id, "type": None, "name": row.entity,
                    "state": None, "battery": None, "position": None, "simulated": False, "commands": [],
                    "last_seen": None})
                dp = row.datapoint
                d["simulated"] = d["simulated"] or dp.get("quality") == "simulated"
                d["last_seen"] = max(d["last_seen"] or "", dp.get("time") or "") or None
                if row.field == "identity" and not problems("device", dp.get("value")):
                    ident = dp["value"]
                    d.update(type=ident["type"], name=ident["name"], simulated=d["simulated"] or bool(ident.get("simulator")),
                             commands=[c["name"] for c in ident.get("commands", [])])
                elif row.field == "state" and dp.get("value") in STATES:
                    d["state"] = dp["value"]
                elif row.field == "battery" and type(dp.get("value")) in (int, float) and 0 <= dp["value"] <= 100:
                    d["battery"] = dp["value"]
                elif row.field == "position" and isinstance(dp.get("position"), dict):
                    d["position"] = dp["position"]
        return [found[k] for k in sorted(found)]

    def _identity(self, app_id: str, device_id: str) -> dict | None:
        for row in self.repo.latest(app_id):
            if (row.kind, row.name, row.entity, row.field) == ("asset", ASSET_CLASS, device_id, "identity"):
                value = (row.datapoint or {}).get("value")
                return value if not problems("device", value) else None
        return None

    def _declared(self, params: dict) -> tuple[dict, dict, dict]:
        """(manifest backend, device identity, command declaration), or ApiError."""
        manifest = self.installed().get(params["app_id"])
        if manifest is None:
            raise ApiError(404, "not_found", "no running integration with that id")
        device = self._identity(params["app_id"], params["device_id"])
        if device is None:
            raise ApiError(404, "not_found", "that integration has not registered this device")
        matches = [c for c in device.get("commands", []) if c["name"] == params["command"]]
        if len(matches) != 1:
            raise ApiError(404, "not_found", "the device declares no such actuate command")
        dispatch.validate_data(matches[0]["input"], params["args"])
        return manifest["spec"]["plugin"]["backend"], device, matches[0]

    # ---- the physical action ----------------------------------------------------------------
    def check_request(self, params: dict, _principal) -> None:
        self._declared(params)

    def check(self, action) -> str | None:
        try:
            self._declared(action.params)
        except ApiError as exc:
            return exc.message
        return None

    def limits(self, params: dict) -> list[dict]:
        """Device, command and each plain argument with its declared unit; part of plan_sha256, so a
        device that changes its declaration before approval makes the owner read the plan again."""
        try:
            _, device, decl = self._declared(params)
        except ApiError:
            return [{"name": "device", "value": "not available", "unit": None}]
        units = decl.get("units") or {}
        out = [{"name": "device", "value": f"{device['name']} ({device['type']})", "unit": None},
               {"name": "command", "value": decl["title"], "unit": None}]
        out += [{"name": k[:64], "value": v if not isinstance(v, str) else v[:200], "unit": units.get(k)}
                for k, v in sorted(params["args"].items()) if isinstance(v, (str, int, float, bool))]
        return out[:20]

    def preview(self, params: dict) -> dict | None:
        try:
            _, _, decl = self._declared(params)
        except ApiError:
            return None
        args = params["args"]
        text = _HOLE.sub(lambda m: str(args.get(m.group(1), m.group(0)))[:40], decl["plan"])
        return {"kind": "text", "text": text}

    def run(self, action, finish) -> None:
        try:
            backend, _, _ = self._declared(action.params)  # last look after approval, before I/O
        except ApiError as exc:
            finish(ExecResult("failed", exc.message))
            return
        p = action.params
        body = {"schema": "onemind.integration.command/v1", "action_id": action.id, "device_id": p["device_id"],
                "command": p["command"], "args": p["args"], "plan_sha256": action.plan_sha256}
        try:
            answer = self._post(p["app_id"], backend, "actuate", body, action.id)
        except ApiError:
            finish(ExecResult("outcome_unknown", "the adapter did not confirm the command; check the device before asking again"))
            return
        if problems("result", answer) or answer["action_id"] != action.id:
            finish(ExecResult("outcome_unknown", "the adapter answered with an invalid result; check the device"))
        elif answer["state"] == "succeeded":
            finish(ExecResult("succeeded", "the adapter confirmed the command"))
        else:
            finish(ExecResult("failed", f"the adapter {answer['state']} the command: {answer.get('detail', '')}"[:300]))

    # ---- Stop ----------------------------------------------------------------------------------
    def stop_all(self, stop_id: str, level: str) -> list[dict]:
        """Send the stop to every running integration; a target is confirmed only when it answers safe."""
        body = {"schema": "onemind.integration.stop/v1", "stop_id": stop_id, "level": level}
        joined = sorted(self.installed().items())
        if not joined:
            return []
        with ThreadPoolExecutor(max_workers=min(8, len(joined))) as pool:  # one slow adapter never delays the rest
            return list(pool.map(lambda item: self._stop_one(item[0], item[1], body), joined))

    def _stop_one(self, app_id: str, manifest: dict, body: dict) -> dict:
        try:  # the bus copy is best effort; the adapter's HTTP answer is the confirmation
            self.gw.bus.publish_threadsafe(stop_subject(app_id), json.dumps(body, separators=(",", ":")).encode())
        except Exception:  # noqa: BLE001
            pass
        try:
            answer = self._post(app_id, manifest["spec"]["plugin"]["backend"], "stop", body, None)
        except ApiError:
            answer = None
        if answer is None or problems("stopped", answer) or answer["stop_id"] != body["stop_id"]:
            return _target(app_id, False, "The adapter did not confirm its safe state")
        if not answer["safe"]:
            return _target(app_id, False, f"The adapter reports a device not safe: {answer.get('detail', '')}"[:300])
        return _target(app_id, True, "Every device of this integration reports its safe state")

    def _post(self, app_id: str, backend: dict, verb: str, body: dict, action_id: str | None) -> dict:
        """One bounded call to the adapter, signed with the plugin dispatch key and bound to `body`."""
        url = dispatch.backend_url(app_id, backend, verb, route="integration")
        token = dispatch.dispatch_token(self.gw, app_id, verb, body, action_id)
        try:
            with dispatch.client() as http, http.stream("POST", url, content=dispatch.canonical(body), headers={
                    "Authorization": "Bearer " + token, "Content-Type": "application/json"}) as response:
                if response.status_code != 200:
                    raise ValueError("adapter returned a non-success status")
                data = bytearray()
                for chunk in response.iter_bytes():
                    if len(data) + len(chunk) > dispatch.MAX_BYTES:
                        raise ValueError("adapter answer exceeds 64 KiB")
                    data.extend(chunk)
                answer = json.loads(data)
                if not isinstance(answer, dict):
                    raise ValueError("adapter answer must be an object")
                return answer
        except Exception as exc:
            raise ApiError(503, "unavailable", "integration adapter call failed") from exc


def _target(app_id: str, confirmed: bool, detail: str) -> dict:
    return {"kind": "integration", "id": app_id, "status": "confirmed" if confirmed else "unconfirmed", "detail": detail}
