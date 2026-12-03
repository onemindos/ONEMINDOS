# SPDX-License-Identifier: Apache-2.0
"""The integration SDK against the contract schema, with tokens signed the way the gateway signs them
(core/onemind_core/plugins/dispatch.py dispatch_token). The gateway end to end is in core/tests/test_integrations.py."""

import base64
import hashlib
import json
import uuid
from pathlib import Path

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from jsonschema import Draft202012Validator, FormatChecker

from onemind_integrations import Adapter, DispatchVerifier, Door, DoorError, SimulatedRover

SCHEMA = json.loads((Path(__file__).parents[3] / "schema" / "onemind.integration.schema.json").read_text())
APP, NOW = "yard-rover", 1_764_700_000.0
KEY = Ed25519PrivateKey.generate()
PUBLIC = KEY.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)


def fits(definition, obj):
    v = Draft202012Validator({"$ref": f"#/$defs/{definition}", "$defs": SCHEMA["$defs"]}, format_checker=FormatChecker())
    return [e.message for e in v.iter_errors(obj)]


def canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def token(verb, body: bytes, *, aud=f"plugin:{APP}", action_id=None, exp=NOW + 60, key=KEY):
    b64 = lambda raw: base64.urlsafe_b64encode(raw).decode().rstrip("=")  # noqa: E731
    claims = {"aud": aud, "tool": verb, "args_sha256": "sha256:" + hashlib.sha256(body).hexdigest(),
              "iat": int(NOW), "exp": int(exp), "jti": uuid.uuid4().hex} | ({"action_id": action_id} if action_id else {})
    head = f"{b64(canonical({'alg': 'EdDSA', 'typ': 'JWT'}))}.{b64(canonical(claims))}"
    return "Bearer " + head + "." + b64(key.sign(head.encode()))


@pytest.fixture
def sent():
    return []


@pytest.fixture
def door(sent):
    def handle(request):
        sent.append((request.url.path, request.headers["Authorization"], json.loads(request.content)))
        return httpx.Response(200, json={"accepted": 1, "duplicates": 0, "rejected": [], "paused": False})
    http = httpx.Client(base_url="https://box.test", transport=httpx.MockTransport(handle))
    return Door("https://box.test", "om_plg_test", APP, http=http, clock=lambda: NOW)


@pytest.fixture
def rover():
    return SimulatedRover(f"{APP}-1", 52.1, 4.3)


@pytest.fixture
def adapter(rover):
    return Adapter(DispatchVerifier(PUBLIC, APP, clock=lambda: NOW), actuate=rover.actuate, stop=rover.stop)


def test_the_rover_registers_as_a_simulator_and_every_value_fits_the_contract(door, sent, rover):
    door.register(rover.device)
    path, auth, body = sent[0]
    assert path == f"/v1/bridges/{APP}/events" and auth == "Bearer om_plg_test"
    [identity] = body["events"]
    assert fits("telemetry", identity) == [] and identity["value"]["simulator"] is True
    events = rover.telemetry(door) + rover.telemetry(door)
    assert all(fits("telemetry", e) == [] for e in events), [fits("telemetry", e) for e in events]
    assert {e["quality"] for e in events} == {"simulated"}, "a simulator never posts live data"
    positions = [e["revision"] for e in events if e["field"] == "position"]
    assert positions[1] > positions[0], "each new value of a field has a higher revision"


def test_a_refused_batch_raises_with_the_gateways_reason():
    http = httpx.Client(base_url="https://box.test", transport=httpx.MockTransport(lambda r: httpx.Response(
        200, json={"accepted": 0, "duplicates": 0, "rejected": [{"index": 0, "id": "x", "reason": "asset device/x belongs to another source"}], "paused": False})))
    d = Door("https://box.test", "t", APP, http=http, clock=lambda: NOW)
    with pytest.raises(DoorError, match="belongs to another source"):
        d.register(SimulatedRover("x", 1.0, 1.0).device)
    with pytest.raises(ValueError):
        d.position("x", 0, 0)


def _command(action_id="act_1", **args):
    return canonical({"schema": "onemind.integration.command/v1", "action_id": action_id, "device_id": f"{APP}-1",
                      "command": "drive_to", "args": args or {"lat": 52.1009, "lon": 4.3, "speed_mps": 1.0},
                      "plan_sha256": "sha256:" + "a" * 64})


def test_an_approved_drive_moves_the_rover_and_answers_a_result(adapter, rover):
    body = _command()
    status, out = adapter.handle("actuate", token("actuate", body, action_id="act_1"), body)
    assert status == 200 and fits("result", out) == [] and out["state"] == "succeeded"
    rover.step(50)
    assert rover.mode == "moving" and 52.1 < rover.lat < 52.1009 and rover.heading == 0.0
    rover.step(100)
    assert (rover.lat, rover.mode) == (52.1009, "idle"), "it stops at the approved point"


@pytest.mark.parametrize("auth, status", [
    (lambda b: None, 401),
    (lambda b: token("actuate", b), 403),                                    # no approved action
    (lambda b: token("actuate", b, action_id="act_2"), 403),                 # another action
    (lambda b: token("stop", b, action_id="act_1"), 403),                    # another verb
    (lambda b: token("actuate", b, aud="plugin:other", action_id="act_1"), 403),
    (lambda b: token("actuate", b + b" ", action_id="act_1"), 403),         # not bound to this body
    (lambda b: token("actuate", b, action_id="act_1", exp=NOW - 1), 401),
    (lambda b: token("actuate", b, action_id="act_1", key=Ed25519PrivateKey.generate()), 401),
])
def test_actuate_is_refused_without_a_valid_approved_token(adapter, rover, auth, status):
    body = _command()
    assert adapter.handle("actuate", auth(body), body)[0] == status
    assert rover.target is None and rover.mode == "idle"


def test_a_token_and_an_action_run_only_once(adapter):
    body = _command()
    auth = token("actuate", body, action_id="act_1")
    assert adapter.handle("actuate", auth, body)[0] == 200
    assert adapter.handle("actuate", auth, body)[0] == 409
    assert adapter.handle("actuate", token("actuate", body, action_id="act_1"), body)[0] == 409


def test_stop_halts_the_rover_and_reports_its_safe_state(adapter, rover):
    body = _command()
    adapter.handle("actuate", token("actuate", body, action_id="act_1"), body)
    stop = canonical({"schema": "onemind.integration.stop/v1", "stop_id": "stop_1", "level": "safe_state"})
    status, out = adapter.handle("stop", token("stop", stop), stop)
    assert status == 200 and fits("stopped", out) == []
    assert out["safe"] is True and out["devices"] == [{"id": f"{APP}-1", "state": "safe"}]
    lat = rover.lat
    rover.step(100)
    assert (rover.lat, rover.speed, rover.mode) == (lat, 0.0, "safe")


def test_a_stop_handler_that_fails_reports_not_safe(rover):
    def broken(_level):
        raise RuntimeError("motor controller unreachable")
    adapter = Adapter(DispatchVerifier(PUBLIC, APP, clock=lambda: NOW), actuate=rover.actuate, stop=broken)
    stop = canonical({"schema": "onemind.integration.stop/v1", "stop_id": "stop_1", "level": "freeze"})
    status, out = adapter.handle("stop", token("stop", stop), stop)
    assert status == 200 and out["safe"] is False and fits("stopped", out) == []
