# SPDX-License-Identifier: Apache-2.0
"""The one device registry: devices from the bridge intake (J1) and the device door (J3) live in one table and
show in both lists, the Fabric and the TAK feed; the data migration brings both old shapes in, idempotently."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import timedelta

from sqlalchemy import delete, select

from conftest import ADULT, GUEST, OWNER
from onemind_core.bridges import BridgeLatestRow
from onemind_core.integration_devices.devices import IntegrationDeviceRow
from onemind_core.integration_devices.registry import reconcile
from test_bridge_intake import install, post
from test_integrations import APP, MANIFEST, dev, joined  # noqa: F401 (the fixture)
from test_physical_actions import OWNER_P, PASSKEY_HOLD

J3 = "/v1/integration-devices"
J1 = "/v1/integrations/devices"
DRONE = {"name": "Loop drone", "type": "drone", "integration_id": "sim-adapter", "simulated": True, "capabilities": ["goto"]}


def _db(client):
    return client.app.state.gateway.db


def _rows(client) -> dict[str, dict]:
    with _db(client).session() as s:
        return {r.id: r.record for r in s.scalars(select(IntegrationDeviceRow))}


def test_a_bridge_device_is_listed_drawn_and_sent_to_tak_from_the_same_row(client, joined):  # noqa: F811
    [device] = client.get(J3, headers=ADULT).json()
    assert device | {"updated_at": None} == {
        "id": "yard-rover-1", "name": "Simulated rover", "type": "robot", "integration_id": APP, "simulated": True,
        "capabilities": [], "health": "ok", "battery": 87, "trail": [[52.1, 4.3]], "updated_at": None,
        "fix": {"lat": 52.1, "lon": 4.3, "alt": None, "heading": 90, "speed": None, "at": "2026-12-02T10:00:00Z"}}
    [event] = ET.fromstring(client.get(J3 + "/cot", headers=ADULT).text).findall("event")
    assert event.get("uid") == "onemind.yard-rover-1" and event.get("type") == "a-f-G-E-V"
    assert event.find("detail/contact").get("callsign") == "Simulated rover (SIM)"
    assert list(_rows(client)) == ["yard-rover-1"], "one row, not one per door"
    # A newer position moves the same row and grows its trail; the same position again does not.
    post(client, joined, dev("position", rev=2, position={"lat": 52.2, "lon": 4.3}), app_id=APP)
    post(client, joined, dev("position", rev=3, position={"lat": 52.2, "lon": 4.3}), app_id=APP)
    [device] = client.get(J3, headers=OWNER).json()
    assert device["trail"] == [[52.1, 4.3], [52.2, 4.3]] and device["fix"]["lat"] == 52.2
    assert client.get(J1, headers=OWNER).json()[0]["position"] == {"lat": 52.2, "lon": 4.3}


def test_removing_the_integration_hides_its_bridge_devices_everywhere(client, clock, joined):  # noqa: F811
    client.app.state.repo.set_app_state(APP, "removed", clock())
    for path in (J1, J3):
        assert client.get(path, headers=OWNER).json() == []
    assert ET.fromstring(client.get(J3 + "/cot", headers=OWNER).text).findall("event") == []


def test_a_door_device_shows_in_the_j1_list_and_the_fabric(client):
    assert client.put(f"{J3}/drone-1", json=DRONE, headers=OWNER).status_code == 200
    client.post(f"{J3}/drone-1/telemetry", json={"lat": 40.5, "lon": 170.25, "heading": 45.0, "battery": 70,
                                                 "health": "degraded"}, headers=OWNER)
    [device] = client.get(J1, headers=ADULT).json()
    assert device | {"last_seen": None} == {
        "id": "drone-1", "kind": "device", "integration": "sim-adapter", "type": "drone", "name": "Loop drone",
        "state": None, "battery": 70, "position": {"lat": 40.5, "lon": 170.25, "heading_deg": 45.0},
        "simulated": True, "commands": [], "last_seen": None}
    assert device["last_seen"]
    fabric = client.get("/v1/fabric", headers=ADULT).json()
    assert [d["node_id"] for d in fabric["devices"]] == ["drone-1"]
    for path in (J1, J3):
        assert client.get(path, headers=GUEST).status_code == 403


def test_the_door_never_takes_another_integrations_id_and_merges_its_own(client, joined):  # noqa: F811
    taken = client.put(f"{J3}/yard-rover-1", json={**DRONE, "integration_id": "someone-else"}, headers=OWNER)
    assert taken.status_code == 409 and taken.json()["reason"] == "device_id_taken"
    mine = client.put(f"{J3}/yard-rover-1", json={**DRONE, "name": "Rover", "type": "robot", "integration_id": APP},
                      headers=OWNER)
    assert mine.status_code == 200, mine.text
    [device] = client.get(J1, headers=OWNER).json()
    assert device["name"] == "Rover" and device["commands"] == ["drive_to"], "the declared actuate commands stay"
    # Registered at the door now: a later bridge value re-applies what the bridge says (its identity) and never
    # blanks a door value it does not send.
    with _db(client).session.begin() as s:
        s.execute(delete(BridgeLatestRow).where(BridgeLatestRow.field == "identity"))
    post(client, joined, dev("battery", rev=2, value=50, unit="%"), app_id=APP)
    [device] = client.get(J1, headers=OWNER).json()
    assert (device["name"], device["type"], device["battery"]) == ("Rover", "robot", 50)


def test_a_bridge_device_without_an_identity_is_listed_but_not_drawn(client, clock):
    headers, _ = install(client, clock, app_id=APP, manifest=MANIFEST)
    post(client, headers, dev("state", value="idle"), app_id=APP)
    [device] = client.get(J1, headers=OWNER).json()
    assert device["type"] is None and device["state"] == "idle"
    assert client.get(J3, headers=OWNER).json() == [], "with no type there is nothing to draw it as"
    assert client.post(f"{J3}/yard-rover-1/telemetry", json={"battery": 1}, headers=OWNER).status_code == 409


def test_an_approved_device_command_waits_in_the_outbox(client, clock):
    from conftest import action_body
    assert client.put(f"{J3}/drone-1", json=DRONE, headers=OWNER).status_code == 200
    body = action_body(clock, type_="device.command", key="k1")
    body["params"] = {"device_id": "drone-1", "command": "goto", "args": {"lat": 40.1, "lon": 170.1}}
    action = client.post("/v1/actions", json=body, headers=OWNER).json()
    out = client.app.state.actions.approve(OWNER_P, action["id"], action["plan_sha256"], extra=PASSKEY_HOLD)
    assert out["state"] == "dispatched", out  # queued, not done: only the adapter's ack finishes it
    [entry] = client.get(f"{J3}/drone-1/commands", headers=OWNER).json()
    assert {k: entry[k] for k in ("action_id", "command", "args", "state")} == {
        "action_id": action["id"], "command": "goto", "args": {"lat": 40.1, "lon": 170.1}, "state": "queued"}
    assert _rows(client)["drone-1"]["outbox"] and "commands" not in _rows(client)["drone-1"]


def test_the_migration_brings_both_old_shapes_into_one_table_and_is_idempotent(client, clock, joined):  # noqa: F811
    db = _db(client)
    with db.session.begin() as s:  # the state before the registry was one: J1 devices only in bridges_latest,
        s.execute(delete(IntegrationDeviceRow))  # and a J3 row with its approved commands under `commands`
        s.add(IntegrationDeviceRow(id="drone-1", updated_at=clock.now - timedelta(hours=1), record={
            **DRONE, "battery": 64, "trail": [[40.0, 170.0]],
            "fix": {"lat": 40.0, "lon": 170.0, "alt": None, "heading": None, "speed": None, "at": "2026-12-01T09:00:00Z"},
            "commands": [{"action_id": "act_1", "command": "goto", "args": {}}]}))
    first = reconcile(db, clock.now)
    assert first == {"door_rows": 1, "created": 1, "updated": 0, "same": 0, "conflict": 0}
    after = _rows(client)
    assert after["drone-1"]["source"] == "door" and after["drone-1"]["outbox"] == [
        {"action_id": "act_1", "command": "goto", "args": {}}] and "commands" not in after["drone-1"]
    assert after["drone-1"]["last_seen"] == "2026-12-01T09:00:00Z"
    assert after["yard-rover-1"]["source"] == "bridge" and after["yard-rover-1"]["actuate"][0]["name"] == "drive_to"
    assert reconcile(db, clock.now + timedelta(minutes=5)) == {"door_rows": 0, "created": 0, "updated": 0,
                                                               "same": 1, "conflict": 0}
    assert _rows(client) == after, "a second run changes nothing"
    assert [d["id"] for d in client.get(J1, headers=OWNER).json()] == ["drone-1", "yard-rover-1"]
    assert [d["id"] for d in client.get(J3, headers=OWNER).json()] == ["drone-1", "yard-rover-1"]
    # The migrated entry is kept in the row, but an entry from before the command lifecycle (no state, and its
    # action already closed) is never handed to an adapter: a stale physical command must not move a device late.
    assert _rows(client)["drone-1"]["outbox"][0]["action_id"] == "act_1"
    assert client.get(f"{J3}/drone-1/commands", headers=OWNER).json() == []


def test_the_migration_leaves_an_id_another_integration_holds(client, clock, joined):  # noqa: F811
    db = _db(client)
    with db.session.begin() as s:
        s.execute(delete(IntegrationDeviceRow))
        s.add(IntegrationDeviceRow(id="yard-rover-1", updated_at=clock.now,
                                   record={**DRONE, "integration_id": "someone-else"}))
    assert reconcile(db, clock.now)["conflict"] == 1
    assert _rows(client)["yard-rover-1"]["integration_id"] == "someone-else"
