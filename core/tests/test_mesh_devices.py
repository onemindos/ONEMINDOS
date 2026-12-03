# SPDX-License-Identifier: Apache-2.0
"""mesh.device.add end to end (NETWORKING.md §5.5): request, plan, owner approval, the one-time key handed
to the requester once, device listing, removal and key revocation. Headscale is the fake from test_mesh.py;
every key is minted by it at test time."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import ADULT, AGENT, GUEST, OWNER, OWNER_BOUND, ScriptedExecutor
from onemind_core.app import create_app
from onemind_core.automation import registry
from onemind_core.netconf import MeshSettings
from test_mcp import rpc
from test_net import hs, kube, nc, net_settings  # noqa: F401 (fixtures)


def add(client, headers=OWNER, **body):
    return client.post("/v1/mesh/devices", json={"label": "Pixel", **body}, headers=headers)


def approve(client, aid):
    r = client.post(f"/v1/actions/{aid}/approve", headers=OWNER)
    assert r.status_code == 200, r.text
    return r.json()


def audit_text(settings) -> str:
    return Path(settings.audit_path).read_text()


def test_owner_adds_a_phone_and_collects_the_key_once(nc, hs, net_settings, clock):
    r = add(nc)
    assert r.status_code == 202, r.text
    a = r.json()
    assert a["type"] == "mesh.device.add" and a["state"] == "awaiting_approval"
    assert a["params"] == {"person_id": "owner", "method": "auth_key", "label": "Pixel"}
    assert a["risk"] == "sensitive" and a["plan_sha256"]
    assert "Pixel" in a["plan"]["summary"] and "single use" in " ".join(a["plan"]["steps"])
    assert r.headers["location"] == f"/v1/actions/{a['id']}"
    assert hs.keys == {}  # nothing is minted before an owner approves

    # an agent never approves, and no standing approval can cover this type
    assert nc.post(f"/v1/actions/{a['id']}/approve", headers=AGENT).status_code == 403
    assert registry.policy_may_cover("mesh.device.add", a["params"], "sensitive") is not None

    done = approve(nc, a["id"])
    assert done["state"] == "succeeded", done
    (key_row,) = hs.keys.values()
    assert key_row["aclTags"] == [] and not key_row["reusable"] and not key_row["ephemeral"]
    assert key_row["user"]["name"] == "person-owner"
    # the key is in no action, listing or audit line
    assert key_row["key"] not in json.dumps(done)
    assert key_row["key"] not in nc.get(f"/v1/actions/{a['id']}", headers=OWNER).text
    listing = nc.get("/v1/mesh/devices", headers=OWNER).json()
    assert listing["pending_keys"] == [{"action_id": a["id"], "label": "Pixel",
                                        "expires_at": listing["pending_keys"][0]["expires_at"]}]
    assert key_row["key"] not in json.dumps(listing)

    got = nc.post("/v1/mesh/devices/key", json={"action_id": a["id"]}, headers=OWNER)
    assert got.status_code == 200 and got.headers["cache-control"] == "no-store"
    k = got.json()
    assert k["auth_key"] == key_row["key"] and k["user"] == "person-owner" and k["label"] == "Pixel"
    assert k["control_url"] == "https://control.onemind.internal:8444"
    # once only
    again = nc.post("/v1/mesh/devices/key", json={"action_id": a["id"]}, headers=OWNER)
    assert again.status_code == 404 and again.json()["reason"] == "mesh_key_gone"
    assert nc.get("/v1/mesh/devices", headers=OWNER).json()["pending_keys"] == []
    audit = audit_text(net_settings)
    assert key_row["key"] not in audit and hs.api_key not in audit
    for event in ('"mesh.key.minted"', '"mesh.key.collected"', '"action.approved"', '"mesh.policy.applied"'):
        assert event in audit, event
    # the person's group reaches the hub: the policy now names their Headscale user
    policy = json.loads(hs.policy)
    assert policy["groups"]["group:owners"] == ["person-owner@"]


def test_an_adult_adds_only_their_own_device_and_only_they_collect_it(nc, hs):
    assert add(nc, ADULT, person_id="owner").status_code == 403
    r = add(nc, ADULT, label="Laptop")
    assert r.status_code == 202, r.text
    a = r.json()
    assert a["params"]["person_id"] == "adult" and a["requested_by"] == {"id": "adult", "kind": "person"}
    assert nc.post(f"/v1/actions/{a['id']}/approve", headers=ADULT).status_code == 403  # owner only
    assert approve(nc, a["id"])["state"] == "succeeded"
    # the owner approved it but cannot take the adult's key
    assert nc.post("/v1/mesh/devices/key", json={"action_id": a["id"]}, headers=OWNER).status_code == 403
    k = nc.post("/v1/mesh/devices/key", json={"action_id": a["id"]}, headers=ADULT).json()
    assert k["user"] == "person-adult"
    assert json.loads(hs.policy)["groups"]["group:adults"] == ["person-adult@"]


def test_guests_and_agents_cannot_ask(nc, clock):
    assert add(nc, GUEST).status_code == 403
    assert add(nc, AGENT, person_id="owner").status_code == 403
    body = {"type": "mesh.device.add", "params": {"person_id": "owner", "label": "Pixel"},
            "idempotency_key": "agent-try", "expires_at": (clock.now + timedelta(hours=1)).isoformat()}
    assert nc.post("/v1/actions", json=body, headers=AGENT).status_code == 403


def test_the_generic_action_route_files_it_with_the_same_checks(nc, clock):
    def body(params, key):
        return {"type": "mesh.device.add", "params": params, "idempotency_key": key,
                "expires_at": (clock.now + timedelta(hours=1)).isoformat()}

    ok = nc.post("/v1/actions", json=body({"person_id": "owner", "label": "Tablet"}, "k1"), headers=OWNER)
    assert ok.status_code in (200, 201, 202), ok.text
    assert ok.json()["state"] == "awaiting_approval"
    bad = nc.post("/v1/actions", json=body({"person_id": "owner", "label": "iPhone", "method": "register"}, "k2"),
                  headers=OWNER)
    assert bad.status_code == 422 and "auth_id" in bad.text
    other = nc.post("/v1/actions", json=body({"person_id": "owner", "label": "x"}, "k3"), headers=ADULT)
    assert other.status_code == 403
    unknown = nc.post("/v1/actions", json=body({"person_id": "nobody", "label": "x"}, "k4"), headers=OWNER)
    assert unknown.status_code == 409 and unknown.json()["reason"] == "mesh_person_unknown"


def test_with_the_mesh_off_nothing_is_filed(net_settings, clock):
    off = replace(net_settings, sections={**net_settings.sections, "mesh": MeshSettings(enabled=False)})
    client = TestClient(create_app(off, clock=clock, executor=ScriptedExecutor()))
    r = add(client)
    assert r.status_code == 409 and r.json()["reason"] == "mesh_off"
    assert client.get("/v1/mesh/devices", headers=OWNER).json() == {
        "mesh": "off", "control": "off", "devices": [], "pending_keys": []}


def test_ios_registration_by_auth_id(nc, hs, net_settings):
    hs.pending["pending-iphone"] = "iphone"
    r = add(nc, ADULT, label="iPhone", method="register", auth_id="pending-iphone")
    assert r.status_code == 202, r.text
    assert "pending-iphone" in " ".join(r.json()["plan"]["steps"])
    assert approve(nc, r.json()["id"])["state"] == "succeeded"
    devices = nc.get("/v1/mesh/devices", headers=ADULT).json()["devices"]
    assert [(d["label"], d["person_id"], d["mine"]) for d in devices] == [("iphone", "adult", True)]
    assert hs.keys == {}  # no key minted for a registration
    assert '"mesh.device.registered"' in audit_text(net_settings)
    # a registration the device no longer shows fails the action, plainly
    r = add(nc, ADULT, label="iPad", method="register", auth_id="gone-gone-gone")
    assert approve(nc, r.json()["id"])["state"] == "failed"


def test_registration_approval_is_bound_to_the_plan_and_applies_once(nc, hs, net_settings):
    """mesh-vm M-7 (#1647): a client that names no legacy header must send plan_sha256 (G-03). Without it the
    approval is 409 plan_unchecked and nothing is registered; with it the device joins once, and a repeat
    approval is 409 conflict without registering it again."""
    hs.pending["pending-phone"] = "m7-phone"
    filed = add(nc, label="m7-phone", method="register", auth_id="pending-phone").json()
    r = nc.post(f"/v1/actions/{filed['id']}/approve", headers=OWNER_BOUND)
    assert r.status_code == 409 and r.json()["reason"] == "plan_unchecked", r.text
    assert nc.get(f"/v1/actions/{filed['id']}", headers=OWNER).json()["state"] == "awaiting_approval"
    assert nc.get("/v1/mesh/devices", headers=OWNER).json()["devices"] == []
    ok = nc.post(f"/v1/actions/{filed['id']}/approve", headers=OWNER_BOUND, json={"plan_sha256": filed["plan_sha256"]})
    assert ok.status_code == 200 and ok.json()["state"] == "succeeded", ok.text
    again = nc.post(f"/v1/actions/{filed['id']}/approve", headers=OWNER_BOUND, json={"plan_sha256": filed["plan_sha256"]})
    assert again.status_code == 409 and "not awaiting_approval" in again.text, again.text
    devices = nc.get("/v1/mesh/devices", headers=OWNER).json()["devices"]
    assert [d["label"] for d in devices] == ["m7-phone"]


def test_listing_and_removal_follow_whose_device_it_is(nc, hs, net_settings):
    hs.users["50"] = {"id": "50", "name": "person-owner"}
    hs.users["51"] = {"id": "51", "name": "person-adult"}
    mine = hs.add_node("owner-phone", user="person-owner")
    theirs = hs.add_node("adult-laptop", user="person-adult")
    machine = hs.add_node("node-abc", tags=["tag:onemind-worker", "tag:onemind-k3s"])
    owner_view = nc.get("/v1/mesh/devices", headers=OWNER).json()
    assert owner_view["mesh"] == "on" and owner_view["control"] == "up"
    assert {d["label"] for d in owner_view["devices"]} == {"owner-phone", "adult-laptop"}  # never machines
    adult_view = nc.get("/v1/mesh/devices", headers=ADULT).json()
    assert [d["label"] for d in adult_view["devices"]] == ["adult-laptop"]

    assert nc.delete(f"/v1/mesh/devices/{mine['id']}", headers=ADULT).status_code == 403
    assert nc.delete(f"/v1/mesh/devices/{machine['id']}", headers=OWNER).status_code == 404  # machines: node.remove
    assert nc.delete("/v1/mesh/devices/not-a-number", headers=OWNER).status_code == 404
    assert machine["id"] in hs.nodes and mine["id"] in hs.nodes
    assert nc.delete(f"/v1/mesh/devices/{theirs['id']}", headers=ADULT).status_code == 204
    assert nc.delete(f"/v1/mesh/devices/{mine['id']}", headers=OWNER).status_code == 204
    assert set(hs.nodes) == {machine["id"]}
    assert audit_text(net_settings).count('"mesh.node.removed"') == 2
    hs.down = True
    assert nc.get("/v1/mesh/devices", headers=OWNER).json()["control"] == "down"


def test_an_unused_key_can_be_revoked_and_expires_on_its_own(nc, hs, clock, net_settings):
    a = add(nc).json()
    approve(nc, a["id"])
    (key_row,) = hs.keys.values()
    assert nc.delete(f"/v1/mesh/devices/key/{a['id']}", headers=ADULT).status_code == 403
    assert nc.delete(f"/v1/mesh/devices/key/{a['id']}", headers=OWNER).status_code == 204
    assert key_row["expiration"] == "1970-01-01T00:00:00Z"  # expired in Headscale
    assert nc.post("/v1/mesh/devices/key", json={"action_id": a["id"]}, headers=OWNER).status_code == 404
    assert '"mesh.key.expired"' in audit_text(net_settings)

    b = add(nc, label="Watch").json()
    approve(nc, b["id"])
    clock.advance(11 * 60)  # past the 10-minute key
    late = nc.post("/v1/mesh/devices/key", json={"action_id": b["id"]}, headers=OWNER)
    assert late.status_code == 404 and late.json()["reason"] == "mesh_key_gone"


def test_a_request_goes_stale_when_the_mesh_is_turned_off(nc):
    a = add(nc).json()
    assert nc.put("/v1/mesh/settings", json={"enabled": False}, headers=OWNER).status_code == 200
    r = nc.post(f"/v1/actions/{a['id']}/approve", headers=OWNER)
    assert r.status_code == 409 and r.json()["error"] == "stale_precondition"


def test_get_mesh_read_tool_returns_the_rest_body(nc, hs):
    hs.users["9"] = {"id": "9", "name": "onemind-machines"}
    hs.add_node("hub", tags=["tag:onemind-hub", "tag:onemind-k3s"])
    hs.add_node("owner-phone", user="person-owner")
    r = rpc(nc, "tools/call", {"name": "get_mesh", "arguments": {}})
    assert r.status_code == 200, r.text
    res = r.json()["result"]
    assert res["isError"] is False, res
    body = nc.get("/v1/mesh", headers=AGENT).json()
    assert body["devices"] and res["structuredContent"] == body
    assert "100.64." not in json.dumps(res)  # never addresses to an agent


def test_person_ids_from_identity_map_to_lowercase_headscale_users():
    from onemind_core.mesh import person_user

    assert person_user("usr01JABCDEFGHJKMNPQRSTVWXYZ") == "person-usr01jabcdefghjkmnpqrstvwxyz"
    with pytest.raises(Exception):
        person_user("not an id")


@pytest.mark.parametrize("label", ["", "x" * 41, "<script>", "a/b"])
def test_bad_labels_are_refused(nc, label):
    assert add(nc, label=label).status_code == 422


def test_a_repeat_with_the_same_idempotency_key_acts_once_and_never_shows_the_key_twice(nc, hs, net_settings):
    a = add(nc).json()
    approve(nc, a["id"])
    (key_row,) = hs.keys.values()
    once = {**OWNER, "Idempotency-Key": "collect-1"}
    first = nc.post("/v1/mesh/devices/key", json={"action_id": a["id"]}, headers=once)
    assert first.status_code == 200 and first.json()["auth_key"] == key_row["key"]
    again = nc.post("/v1/mesh/devices/key", json={"action_id": a["id"]}, headers=once)
    assert again.status_code == 409 and again.json()["reason"] == "mesh_key_collected"
    assert key_row["key"] not in again.text
    assert audit_text(net_settings).count('"mesh.key.collected"') == 1

    b = add(nc, label="Watch").json()
    approve(nc, b["id"])
    rv = {**OWNER, "Idempotency-Key": "revoke-1"}
    assert nc.delete(f"/v1/mesh/devices/key/{b['id']}", headers=rv).status_code == 204
    assert nc.delete(f"/v1/mesh/devices/key/{b['id']}", headers=rv).status_code == 204  # same answer, nothing new
    assert nc.delete(f"/v1/mesh/devices/key/{b['id']}", headers=OWNER).status_code == 404  # no key: plainly gone
    assert audit_text(net_settings).count('"mesh.key.expired"') == 1
    # the same key for another target is refused, not silently replayed
    other = nc.delete(f"/v1/mesh/devices/key/{a['id']}", headers=rv)
    assert other.status_code == 409 and other.json()["reason"] == "idempotency_key_reused"

    hs.users["50"] = {"id": "50", "name": "person-owner"}
    phone = hs.add_node("owner-phone", user="person-owner")
    rm = {**OWNER, "Idempotency-Key": "remove-1"}
    assert nc.delete(f"/v1/mesh/devices/{phone['id']}", headers=rm).status_code == 204
    assert nc.delete(f"/v1/mesh/devices/{phone['id']}", headers=rm).status_code == 204
    assert audit_text(net_settings).count('"mesh.node.removed"') == 1
    # a key is the caller's own: another person repeating it is a new request (and here, refused or gone)
    assert nc.delete(f"/v1/mesh/devices/{phone['id']}", headers={**ADULT, "Idempotency-Key": "remove-1"}).status_code == 404
