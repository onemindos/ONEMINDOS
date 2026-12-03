# SPDX-License-Identifier: Apache-2.0
from uuid import uuid4

from conftest import AGENT
from test_identity import csrf, setup_owner
from test_my_devices import NEW_PHONE, OLD_PHONE, bearer, hc, phone_login  # noqa: F401 (fixture)

REPORT = {"label": "Pixel 9", "battery_pct": 81, "charging": False, "storage_free_bytes": 10, "storage_total_bytes": 100,
          "network": "wifi", "lends": ["gps", "camera"]}


def phone(hc, install=OLD_PHONE):
    client, result = phone_login(hc, install_id=install)
    return client, bearer(result)


def key(h):
    return {**h, "Idempotency-Key": str(uuid4())}


def phone_id(hc):
    return hc.get("/v1/phone-nodes").json()[0]["id"]


def test_report_shows_up_for_the_owner_only(hc):
    setup_owner(hc)
    assert hc.get("/v1/phone-nodes").json() == []
    client, h = phone(hc)
    r = client.put("/v1/me/phone-node", headers=key(h), json=REPORT)
    assert r.status_code == 200, r.text
    node = hc.get("/v1/phone-nodes").json()[0]
    assert node["kind"] == "phone" and node["status"] == "online" and node["battery_pct"] == 81
    assert node["position"] is None and node["lends"] == ["gps", "camera"]
    assert hc.get("/v1/phone-nodes", headers=AGENT).status_code == 403
    # a browser session is not a phone
    assert hc.put("/v1/me/phone-node", headers=key(csrf(hc)), json=REPORT).status_code == 403


def test_position_only_with_share_and_is_cleared(hc):
    setup_owner(hc)
    client, h = phone(hc)
    fix = {"latitude": 1.5, "longitude": 2.5, "accuracy_m": 8}
    assert client.put("/v1/me/phone-node", headers=key(h), json={**REPORT, **fix}).status_code == 422
    assert client.put("/v1/me/phone-node", headers=key(h), json={**REPORT, "latitude": 1.5}).status_code == 422
    assert client.put("/v1/me/phone-node", headers=key(h), json={**REPORT, **fix, "share_position": True}).status_code == 200
    assert hc.get("/v1/phone-nodes").json()[0]["position"]["latitude"] == 1.5
    assert client.put("/v1/me/phone-node", headers=key(h), json=REPORT).status_code == 200
    assert hc.get("/v1/phone-nodes").json()[0]["position"] is None
    assert client.put("/v1/me/phone-node", headers=key(h), json={**REPORT, "battery_pct": 101}).status_code == 422
    assert client.put("/v1/me/phone-node", headers=key(h), json={**REPORT, "serial": "x"}).status_code == 422


def test_offline_network_and_age_change_status(hc, clock):
    setup_owner(hc)
    client, h = phone(hc)
    assert client.put("/v1/me/phone-node", headers=key(h), json={**REPORT, "network": "offline"}).status_code == 200
    assert hc.get("/v1/phone-nodes").json()[0]["status"] == "offline"
    assert client.put("/v1/me/phone-node", headers=key(h), json=REPORT).status_code == 200
    clock.advance(seconds=60)
    assert hc.get("/v1/phone-nodes").json()[0]["status"] == "stale"
    clock.advance(seconds=120)
    assert hc.get("/v1/phone-nodes").json()[0]["status"] == "offline"


def test_sensor_request_waits_for_the_phone(hc, clock):
    setup_owner(hc)
    client, h = phone(hc)
    client.put("/v1/me/phone-node", headers=key(h), json=REPORT)
    pid = phone_id(hc)
    route = f"/v1/phone-nodes/{pid}/sensor-requests"
    # a sensor the phone does not lend is refused
    assert hc.post(route, headers=key(csrf(hc)), json={"sensor": "microphone", "reason": "listen"}).status_code == 409
    ask = hc.post(route, headers=key(csrf(hc)), json={"sensor": "gps", "reason": "find the keys"})
    assert ask.status_code == 200, ask.text
    rid = ask.json()["id"]
    assert ask.json()["state"] == "pending"
    again = hc.post(route, headers=key(csrf(hc)), json={"sensor": "gps", "reason": "find the keys"})
    assert again.json()["id"] == rid  # one prompt, not two
    assert hc.get("/v1/phone-nodes").json()[0]["grants"] == []  # nothing lent yet
    waiting = client.get("/v1/me/phone-node/requests", headers=h).json()
    assert [w["id"] for w in waiting] == [rid]
    # only the phone answers: the box side cannot
    assert hc.post(f"/v1/me/phone-node/requests/{rid}", headers=key(csrf(hc)), json={"allow": True}).status_code == 403
    done = client.post(f"/v1/me/phone-node/requests/{rid}", headers=key(h), json={"allow": True})
    assert done.json()["state"] == "allowed"
    assert hc.get("/v1/phone-nodes").json()[0]["grants"][0]["sensor"] == "gps"
    assert client.post(f"/v1/me/phone-node/requests/{rid}", headers=key(h), json={"allow": False}).status_code == 409
    clock.advance(seconds=301)
    assert hc.get("/v1/phone-nodes").json()[0]["grants"] == []


def test_denied_and_lapsed_requests_lend_nothing(hc, clock):
    setup_owner(hc)
    client, h = phone(hc)
    client.put("/v1/me/phone-node", headers=key(h), json=REPORT)
    route = f"/v1/phone-nodes/{phone_id(hc)}/sensor-requests"
    rid = hc.post(route, headers=key(csrf(hc)), json={"sensor": "camera", "reason": "look"}).json()["id"]
    assert client.post(f"/v1/me/phone-node/requests/{rid}", headers=key(h), json={"allow": False}).json()["state"] == "denied"
    rid2 = hc.post(route, headers=key(csrf(hc)), json={"sensor": "gps", "reason": "look"}).json()["id"]
    clock.advance(seconds=121)
    assert client.get("/v1/me/phone-node/requests", headers=h).json() == []
    assert client.post(f"/v1/me/phone-node/requests/{rid2}", headers=key(h), json={"allow": True}).status_code == 409
    assert hc.get("/v1/phone-nodes").json()[0]["grants"] == []


def test_turning_lending_off_drops_grants(hc):
    setup_owner(hc)
    client, h = phone(hc)
    client.put("/v1/me/phone-node", headers=key(h), json=REPORT)
    route = f"/v1/phone-nodes/{phone_id(hc)}/sensor-requests"
    rid = hc.post(route, headers=key(csrf(hc)), json={"sensor": "gps", "reason": "x"}).json()["id"]
    client.post(f"/v1/me/phone-node/requests/{rid}", headers=key(h), json={"allow": True})
    client.put("/v1/me/phone-node", headers=key(h), json={**REPORT, "lends": []})
    assert hc.get("/v1/phone-nodes").json()[0]["grants"] == []
