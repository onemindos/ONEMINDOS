# SPDX-License-Identifier: Apache-2.0
"""Lane J1, the integration door: devices from the bridge intake, actuate through Approvals, Stop to every
integration. Real plugin tokens and the real intake; only the adapter's HTTP answer is a stand-in."""

from __future__ import annotations

import base64
import copy
import json
from datetime import timedelta

import httpx
import pytest
from jsonschema import Draft202012Validator

from conftest import ADULT, AGENT, GUEST, OWNER, action_body
from onemind_core import integrations
from onemind_core.plugins import dispatch
from test_bridge_intake import MANIFEST as FEED, install, post
from test_physical_actions import AGENT_P, OWNER_P, PASSKEY_HOLD, _refused
from test_stop import apply

APP = "yard-rover"
MANIFEST = copy.deepcopy(FEED)
MANIFEST["metadata"] |= {"id": APP, "name": "Yard rover"}
MANIFEST["spec"]["plugin"] = {"principal": True, "secret": "rover-token", "backend": {"service": "rover", "port": 8080}}
MANIFEST["spec"]["extensions"]["bridge"]["emits"] = [{"kind": "asset", "name": "device"}]
MANIFEST["spec"]["extensions"]["bridge"]["limits"]["maxEventBytes"] = 8192
DRIVE = {"name": "drive_to", "title": "Drive to a point", "plan": "Drive to {lat}, {lon} at up to {speed_mps} m/s",
         "units": {"speed_mps": "m/s"},
         "input": {"type": "object", "additionalProperties": False, "required": ["lat", "lon", "speed_mps"],
                   "properties": {"lat": {"type": "number"}, "lon": {"type": "number"},
                                  "speed_mps": {"type": "number", "minimum": 0, "maximum": 2}}}}
IDENTITY = {"type": "robot", "name": "Simulated rover", "standard": "vendor", "simulator": True, "commands": [DRIVE]}


def dev(field, rev=1, **extra):
    return {"id": "yard-rover-1", "revision": rev, "kind": "asset", "name": "device", "field": field,
            "time": "2026-12-02T10:00:00Z", "quality": "simulated", **extra}


@pytest.fixture
def joined(client, clock):
    headers, _ = install(client, clock, app_id=APP, manifest=MANIFEST)
    r = post(client, headers, dev("identity", value=IDENTITY), dev("state", value="idle"),
             dev("battery", value=87, unit="%"), dev("position", position={"lat": 52.1, "lon": 4.3, "heading_deg": 90}),
             app_id=APP)
    assert r.json()["accepted"] == 4, r.text
    return headers


@pytest.fixture
def adapter(monkeypatch):
    """The integration's backend: records every call and answers with what the test sets."""
    calls, answers = [], {}

    def handle(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        claims = json.loads(base64.urlsafe_b64decode(request.headers["Authorization"].split(".")[1] + "=="))
        calls.append({"url": str(request.url), "body": body, "claims": claims})
        verb = request.url.path.rsplit("/", 1)[1]
        answer = answers.get(verb)
        return answer(body) if callable(answer) else httpx.Response(503)

    monkeypatch.setattr(dispatch, "client", lambda: httpx.Client(transport=httpx.MockTransport(handle)))
    return calls, answers


def test_schema_is_valid_and_names_the_integration_kind():
    Draft202012Validator.check_schema(integrations.schema())
    assert integrations.problems("device", IDENTITY) == []
    assert integrations.problems("device", {**IDENTITY, "type": "submarine"})
    assert integrations.is_integration(MANIFEST)
    assert not integrations.is_integration(FEED), "a bridge with no device emit is not an integration"
    no_backend = copy.deepcopy(MANIFEST)
    del no_backend["spec"]["plugin"]["backend"]
    assert not integrations.is_integration(no_backend), "without a backend nothing can receive stop"


def test_devices_are_read_from_the_intake_and_marked_simulated(client, clock, joined):
    r = client.get("/v1/integrations/devices", headers=OWNER)
    assert r.status_code == 200, r.text
    assert r.json() == [{"id": "yard-rover-1", "kind": "device", "integration": APP, "type": "robot",
                         "name": "Simulated rover", "state": "idle", "battery": 87,
                         "position": {"lat": 52.1, "lon": 4.3, "heading_deg": 90}, "simulated": True,
                         "commands": ["drive_to"], "last_seen": "2026-12-02T10:00:00Z"}]
    assert client.get("/v1/integrations", headers=ADULT).json() == [
        {"id": APP, "name": "Yard rover", "devices": 1, "simulated": True}]
    for headers in (GUEST, AGENT):
        assert client.get("/v1/integrations/devices", headers=headers).status_code == 403
    # Removing the app takes it out of the door at once.
    client.app.state.repo.set_app_state(APP, "removed", clock())
    assert client.get("/v1/integrations/devices", headers=OWNER).json() == []


def test_an_identity_that_breaks_the_contract_registers_no_type_or_command(client, clock):
    headers, _ = install(client, clock, app_id=APP, manifest=MANIFEST)
    post(client, headers, dev("identity", value={"type": "submarine", "name": "x"}), dev("state", value="flying"),
         dev("battery", value=180, unit="%"), app_id=APP)
    [device] = client.get("/v1/integrations/devices", headers=OWNER).json()
    assert device["type"] is None and device["commands"] == []
    assert device["state"] is None and device["battery"] is None, "values outside the contract are not shown"


def _file(client, clock, command="drive_to", args=None, key="k1"):
    params = {"app_id": APP, "device_id": "yard-rover-1", "command": command,
              "args": args if args is not None else {"lat": 52.2, "lon": 4.4, "speed_mps": 1.5}}
    return client.app.state.actions.request_feature(AGENT_P, integrations.ACTUATE, params, idempotency_key=key,
                                                    expires_at=clock.now + timedelta(minutes=10))


def test_actuate_waits_for_a_person_and_shows_the_plan_with_units(client, clock, joined, adapter):
    calls, _ = adapter
    action, created = _file(client, clock)
    assert created and action["state"] == "awaiting_approval" and calls == []
    card = action["approval"]
    assert card["physical"] is True and card["hold"] is True
    assert card["preview"]["text"] == "Drive to 52.2, 4.4 at up to 1.5 m/s"
    assert {"name": "speed_mps", "value": 1.5, "unit": "m/s"} in card["limits"]
    assert {"name": "device", "value": "Simulated rover (robot)", "unit": None} in card["limits"]
    assert _refused(lambda: client.app.state.actions.approve(AGENT_P, action["id"], action["plan_sha256"],
                                                             extra=PASSKEY_HOLD)).status == 403


@pytest.mark.parametrize("command, args", [("self_destruct", {}), ("drive_to", {"lat": 1, "lon": 2, "speed_mps": 9})])
def test_undeclared_commands_and_arguments_out_of_range_are_refused(client, clock, joined, command, args):
    body = action_body(clock, type_=integrations.ACTUATE)
    body["params"] = {"app_id": APP, "device_id": "yard-rover-1", "command": command, "args": args}
    r = client.post("/v1/actions", headers=OWNER, json=body)
    assert r.status_code in (404, 422), r.text
    assert not [a for a in client.app.state.repo.list(states={"awaiting_approval"}) if a.type == integrations.ACTUATE]


def test_approved_actuate_is_sent_once_with_a_bound_token(client, clock, joined, adapter):
    calls, answers = adapter
    answers["actuate"] = lambda b: httpx.Response(200, json={
        "schema": "onemind.integration.result/v1", "action_id": b["action_id"], "state": "succeeded"})
    action, _ = _file(client, clock)
    out = client.app.state.actions.approve(OWNER_P, action["id"], action["plan_sha256"], extra=PASSKEY_HOLD)
    assert out["state"] == "succeeded"
    [call] = calls
    assert call["url"] == f"http://rover.app-{APP}.svc.cluster.local:8080/onemind/v1/integration/actuate"
    assert call["body"]["schema"] == "onemind.integration.command/v1" and call["body"]["action_id"] == action["id"]
    assert integrations.problems("command", call["body"]) == []
    assert call["claims"]["tool"] == "actuate" and call["claims"]["action_id"] == action["id"]
    assert call["claims"]["aud"] == f"plugin:{APP}" and call["claims"]["args_sha256"] == dispatch.arguments_hash(call["body"])


@pytest.mark.parametrize("answer, outcome", [
    (lambda b: httpx.Response(200, json={"schema": "onemind.integration.result/v1", "action_id": "other", "state": "succeeded"}),
     "outcome_unknown"),
    (lambda b: httpx.Response(200, json={"schema": "onemind.integration.result/v1", "action_id": b["action_id"],
                                         "state": "refused", "detail": "stopped"}), "failed"),
    (None, "outcome_unknown"),
])
def test_an_adapter_that_does_not_confirm_never_reads_as_success(client, clock, joined, adapter, answer, outcome):
    adapter[1]["actuate"] = answer
    action, _ = _file(client, clock)
    out = client.app.state.actions.approve(OWNER_P, action["id"], action["plan_sha256"], extra=PASSKEY_HOLD)
    assert out["state"] == outcome


def _stopped(safe):
    return lambda b: httpx.Response(200, json={"schema": "onemind.integration.stopped/v1", "stop_id": b["stop_id"], "safe": safe})


@pytest.mark.parametrize("answer, status", [(_stopped(True), "confirmed"), (_stopped(False), "unconfirmed"),
                                            (None, "unconfirmed")])
def test_stop_reaches_every_integration_and_confirms_only_a_safe_state(client, clock, joined, adapter, answer, status):
    calls, answers = adapter
    answers["stop"] = answer
    sent = []
    client.app.state.bus.publish_threadsafe = lambda subject, data: sent.append((subject, json.loads(data)))
    r = apply(client, "category", "physical", level="safe_state", duration="15m")
    assert r.status_code == 200, r.text
    [target] = [t for t in r.json()["targets"] if t["kind"] == "integration"]
    assert target["id"] == APP and target["status"] == status
    [call] = calls
    assert call["url"].endswith("/onemind/v1/integration/stop") and call["claims"]["tool"] == "stop"
    assert call["body"] == {"schema": "onemind.integration.stop/v1", "stop_id": r.json()["id"], "level": "safe_state"}
    assert (integrations.stop_subject(APP), call["body"]) in sent


def test_a_pause_of_everything_still_reaches_integrations(client, clock, joined, adapter):
    adapter[1]["stop"] = _stopped(True)
    targets = apply(client, "everything", level="pause").json()["targets"]
    assert {"kind": "integration", "id": APP, "status": "confirmed",
            "detail": "Every device of this integration reports its safe state"} in targets


def test_no_actuate_command_is_approved_or_sent_while_a_stop_holds(client, clock, joined, adapter):
    calls, answers = adapter
    answers["stop"] = _stopped(True)
    stop = apply(client, "category", "physical", level="freeze").json()  # until resumed
    calls.clear()
    action, _ = _file(client, clock)
    e = _refused(lambda: client.app.state.actions.approve(OWNER_P, action["id"], action["plan_sha256"], extra=PASSKEY_HOLD))
    assert (e.status, e.reason) == (409, "stop_active") and calls == []
    assert stop["active"] is True
