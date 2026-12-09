# SPDX-License-Identifier: Apache-2.0
"""Integration devices (J3): register, telemetry with trail and heading, CoT for TAK, and the approval-only command."""
import xml.etree.ElementTree as ET

from conftest import ADULT, AGENT, GUEST, OWNER, action_body

BASE = "/v1/integration-devices"
DRONE = {"name": "Loop drone", "type": "drone", "integration_id": "sim-adapter", "simulated": True, "capabilities": ["goto"]}


def register(client, device_id="drone-1", **over):
    reply = client.put(f"{BASE}/{device_id}", json={**DRONE, **over}, headers=OWNER)
    assert reply.status_code == 200, reply.text
    return reply.json()


def test_only_an_owner_writes_and_a_device_without_a_fix_has_no_position(client):
    assert client.put(f"{BASE}/drone-1", json=DRONE, headers=GUEST).status_code == 403
    assert client.put(f"{BASE}/drone-1", json=DRONE, headers=AGENT).status_code == 403
    assert client.get(BASE).status_code == 401
    register(client)
    # reads are owners and adults (the reader gate); a guest is refused, not shown an empty or partial list
    assert client.get(BASE, headers=GUEST).status_code == 403
    assert client.get(BASE + "/cot", headers=GUEST).status_code == 403
    [device] = client.get(BASE, headers=ADULT).json()
    assert device["fix"] is None and device["trail"] == [] and device["simulated"] is True
    assert ET.fromstring(client.get(BASE + "/cot", headers=ADULT).text).findall("event") == []


def test_telemetry_keeps_a_trail_heading_and_battery_and_ignores_a_half_position(client):
    register(client)
    for i in range(55):
        body = {"lat": 40 + i / 1000, "lon": 170.0, "heading": 90.0, "speed": 4.5, "battery": 80, "health": "ok"}
        assert client.post(f"{BASE}/drone-1/telemetry", json=body, headers=OWNER).status_code == 200
    client.post(f"{BASE}/drone-1/telemetry", json={"lat": 1.0, "battery": 79}, headers=OWNER)
    [device] = client.get(BASE, headers=OWNER).json()
    assert len(device["trail"]) == 50 and device["trail"][-1] == [40.054, 170.0]
    assert device["fix"]["heading"] == 90.0 and device["battery"] == 79
    assert client.post(f"{BASE}/nope/telemetry", json={"battery": 1}, headers=OWNER).status_code == 404
    assert client.post(f"{BASE}/drone-1/telemetry", json={"lat": 91, "lon": 0}, headers=OWNER).status_code == 422


def test_cot_marks_simulators_and_carries_position_and_track(client):
    register(client)
    register(client, "rover-1", name="Real rover", type="robot", simulated=False)
    for d in ("drone-1", "rover-1"):
        client.post(f"{BASE}/{d}/telemetry", json={"lat": 40.5, "lon": 170.25, "heading": 270.0, "speed": 2.0}, headers=OWNER)
    client.put(f"{BASE}/quiet-1", json={**DRONE, "name": "No fix", "type": "sensor"}, headers=OWNER)
    events = {e.get("uid"): e for e in ET.fromstring(client.get(BASE + "/cot", headers=OWNER).text).findall("event")}
    assert set(events) == {"onemind.drone-1", "onemind.rover-1"}
    drone, rover = events["onemind.drone-1"], events["onemind.rover-1"]
    assert drone.get("type") == "a-f-A-M-F-Q" and rover.get("type") == "a-f-G-E-V"
    assert drone.find("detail/contact").get("callsign") == "Loop drone (SIM)"
    assert rover.find("detail/contact").get("callsign") == "Real rover"
    assert drone.find("point").get("lat") == "40.500000" and drone.find("detail/track").get("course") == "270.0"


def test_a_command_is_a_physical_action_a_person_files_and_never_an_agent(client, clock):
    register(client)
    def body(key="k1", **params):
        b = action_body(clock, type_="device.command", key=key)
        b["params"] = {"device_id": "drone-1", "command": "goto", "args": {"lat": 40.1, "lon": 170.1}, **params}
        return b
    assert client.post("/v1/actions", json=body(device_id="ghost"), headers=OWNER).status_code == 409
    assert client.post("/v1/actions", json=body(), headers=AGENT).status_code == 403
    filed = client.post("/v1/actions", json=body(), headers=OWNER)
    assert filed.status_code in (200, 201), filed.text
    action = filed.json()
    assert action["state"] == "awaiting_approval"
    # Nothing reaches the adapter before a person approves it.
    assert client.get(f"{BASE}/drone-1/commands", headers=OWNER).json() == []


def test_legacy_reads_devices_read_only_and_says_which_are_simulators(settings, clock, executor):
    import json
    from onemind_core.legacy.model import LegacySettings
    from test_legacy_runtime import FakeModel
    from conftest import make_client
    sections = {**settings.sections, "legacy": LegacySettings(model="fake-model")}
    with make_client(settings, clock, executor, sections=sections) as client:
        client.app.state.legacy.model = model = FakeModel()
        register(client)
        client.post(f"{BASE}/drone-1/telemetry", json={"lat": 40.5, "lon": 170.25, "battery": 71}, headers=OWNER)
        reply = client.post("/v1/legacy/turns", headers={**OWNER, "Idempotency-Key": "d1"},
                            json={"prompt": "Where are my drones?"})
        assert reply.status_code == 200, reply.text
        assert json.loads(reply.text.splitlines()[0])["sources"] == ["devices"]
        messages, tools = model.calls[0]
        assert not tools
        data = json.loads(messages[1]["content"].partition(": ")[2])
        [device] = data["devices"]
        assert device["simulated"] is True and device["position"]["lat"] == 40.5 and device["battery"] == 71
        assert "approval" in data["requests"]


# ---- the honest command lifecycle: queued -> delivered -> acknowledged | failed | expired ----------------------------

def _approved_command(client, clock, key="c1", command="goto"):
    from test_physical_actions import OWNER_P, PASSKEY_HOLD
    b = action_body(clock, type_="device.command", key=key)
    b["params"] = {"device_id": "drone-1", "command": command, "args": {"lat": 40.1, "lon": 170.1}}
    filed = client.post("/v1/actions", json=b, headers=OWNER)
    assert filed.status_code in (200, 201), filed.text
    action = filed.json()
    return client.app.state.actions.approve(OWNER_P, action["id"], action["plan_sha256"], extra=PASSKEY_HOLD)


def _state(client, action_id):
    return client.app.state.repo.get(action_id).state


def test_an_approved_command_is_queued_not_reported_as_done(client, clock):
    register(client)
    out = _approved_command(client, clock)
    # Approval only queues it: nothing has reached the device yet, so the action must not say "succeeded".
    assert out["state"] == "dispatched"
    [entry] = client.get(f"{BASE}/drone-1/commands", headers=OWNER).json()
    assert entry["action_id"] == out["id"] and entry["state"] == "queued" and entry["delivered_at"] is None


def test_the_adapter_collects_a_command_exactly_once_and_its_ack_finishes_the_action(client, clock):
    register(client)
    out = _approved_command(client, clock)
    [got] = client.post(f"{BASE}/drone-1/commands/claim", headers=OWNER).json()
    assert got["action_id"] == out["id"] and got["command"] == "goto" and got["state"] == "delivered"
    assert client.post(f"{BASE}/drone-1/commands/claim", headers=OWNER).json() == []  # never handed out twice
    assert _state(client, out["id"]) == "dispatched"  # delivered is still not done
    ack = client.post(f"{BASE}/drone-1/commands/{out['id']}/ack", json={"result": "done"}, headers=OWNER)
    assert ack.status_code == 200, ack.text
    assert _state(client, out["id"]) == "succeeded"
    assert client.get(f"{BASE}/drone-1/commands", headers=OWNER).json() == []
    again = client.post(f"{BASE}/drone-1/commands/{out['id']}/ack", json={"result": "done"}, headers=OWNER)
    assert again.status_code == 404


def test_an_adapter_reports_failure_and_cannot_ack_what_it_never_collected(client, clock):
    register(client)
    first = _approved_command(client, clock, key="c1")
    second = _approved_command(client, clock, key="c2", command="stop")
    early = client.post(f"{BASE}/drone-1/commands/{second['id']}/ack", json={"result": "done"}, headers=OWNER)
    assert early.status_code == 409 and early.json()["reason"] == "command_not_collected"
    claimed = client.post(f"{BASE}/drone-1/commands/claim", headers=OWNER).json()
    assert [c["action_id"] for c in claimed] == [first["id"], second["id"]]  # oldest first
    client.post(f"{BASE}/drone-1/commands/{first['id']}/ack", json={"result": "failed", "detail": "no GPS"}, headers=OWNER)
    assert _state(client, first["id"]) == "failed"
    assert "no GPS" in client.app.state.repo.get(first["id"]).result["message"]
    assert client.post(f"{BASE}/drone-1/commands/{first['id']}/ack", json={"result": "done"},
                       headers=AGENT).status_code == 403


def test_a_command_nobody_collects_expires_as_failed_and_an_unconfirmed_one_as_unknown(client, clock):
    from onemind_core.integration_devices.devices import COMMAND_TTL_S
    register(client)
    waiting = _approved_command(client, clock, key="c1")
    clock.advance(COMMAND_TTL_S + 1)
    assert client.post(f"{BASE}/drone-1/commands/claim", headers=OWNER).json() == []  # too late: never delivered
    assert _state(client, waiting["id"]) == "failed"
    assert "nothing was sent" in client.app.state.repo.get(waiting["id"]).result["message"]
    taken = _approved_command(client, clock, key="c2")
    assert len(client.post(f"{BASE}/drone-1/commands/claim", headers=OWNER).json()) == 1
    clock.advance(COMMAND_TTL_S + 1)
    assert client.get(f"{BASE}/drone-1/commands", headers=OWNER).json() == []
    assert _state(client, taken["id"]) == "outcome_unknown"  # the adapter has it but never said what happened


def test_a_stop_keeps_queued_commands_from_reaching_the_adapter(client, clock):
    register(client)
    out = _approved_command(client, clock)
    client.app.state.actions.stop_held = lambda a: True
    assert client.post(f"{BASE}/drone-1/commands/claim", headers=OWNER).json() == []
    assert _state(client, out["id"]) == "failed"


def test_removing_a_device_ends_its_queued_commands_honestly(client, clock):
    register(client)
    out = _approved_command(client, clock)
    assert client.delete(f"{BASE}/drone-1", headers=OWNER).status_code == 204
    assert _state(client, out["id"]) == "failed"


def test_a_full_outbox_refuses_a_command_instead_of_dropping_an_older_one(client, clock):
    from onemind_core.integration_devices.devices import COMMANDS_MAX
    register(client)
    outs = [_approved_command(client, clock, key=f"c{i}") for i in range(COMMANDS_MAX + 1)]
    assert [o["state"] for o in outs[:COMMANDS_MAX]] == ["dispatched"] * COMMANDS_MAX
    assert outs[-1]["state"] == "failed"
    assert len(client.get(f"{BASE}/drone-1/commands", headers=OWNER).json()) == COMMANDS_MAX


def _restart(settings, clock):
    from fastapi.testclient import TestClient
    from onemind_core.app import create_app
    from conftest import ScriptedExecutor
    return TestClient(create_app(settings, clock=clock, executor=ScriptedExecutor()))


def test_a_command_never_sent_before_a_restart_ends_failed_with_a_plain_reason(settings, clock):
    with _restart(settings, clock) as client:
        register(client)
        waiting = _approved_command(client, clock, key="c1")
        taken = _approved_command(client, clock, key="c2")
        claimed = client.post(f"{BASE}/drone-1/commands/claim", headers=OWNER).json()
        assert [c["action_id"] for c in claimed] == [waiting["id"], taken["id"]]
        late = _approved_command(client, clock, key="c3")  # queued after the claim: never collected
    with _restart(settings, clock) as client:
        # Never sent: failed, in words a person understands, not "outcome unknown" and never "queued" forever.
        never = client.app.state.repo.get(late["id"])
        assert never.state == "failed"
        assert "box restarted before this was sent" in never.result["message"]
        # Collected but never confirmed: the device may have acted, so the effect stays unknown.
        assert _state(client, taken["id"]) == "outcome_unknown"
        assert client.get(f"{BASE}/drone-1/commands", headers=OWNER).json() == []
        assert client.post(f"{BASE}/drone-1/commands/claim", headers=OWNER).json() == []
