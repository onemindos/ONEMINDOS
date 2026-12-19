# SPDX-License-Identifier: Apache-2.0
"""Remote access, the owner's one setting (reach.py; founder 2026-12-13): both methods through the box's own Headscale,
the passkey on every turn-on or method change, the state (off, connecting, on), and off closing everything it opened:
the router mapping (checked gone), the firewall opening and the relay link. The host service and the router are faked:
nothing here touches a real router, firewall or link."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import pytest

from conftest import OWNER
from onemind_core import reach
from test_mesh_reach import PUBLIC, FakeRouter, router, turn_on, wait_done  # noqa: F401 (fixtures)
from test_net import hs, kube, nc, net_settings  # noqa: F401 (fixtures)

KEY = "A" * 42 + "E="  # a WireGuard public key's shape (44 base64 characters); public, never a secret
PAIRING = f"onemind-relay:v2?host=relay.example.net&port=51821&key={KEY.replace('=', '%3D')}&url=https%3A%2F%2Frelay.example.net"
HUB_KEY = "B" * 42 + "E="


class FakeHost:
    """The host service's Remote access calls (internal/host/remoteaccess.go), recorded and scripted."""

    def __init__(self):
        self.calls: list[tuple] = []
        self.open = False
        self.link = {"state": "none"}

    def call(self, method, path, body=None):
        self.calls.append((method, path, body))
        if path == "/v1/remote-port":
            if method == "PUT":
                self.open = body["open"]
            return 200, {"open": self.open}
        if path == "/v1/relay-link":
            if method == "PUT":
                self.link = {"state": "connecting", "hub_key": HUB_KEY, "detail": "The box is dialing your relay."}
            elif method == "DELETE":
                self.link = {"state": "none"}
            return 200, self.link
        return 404, {}


@pytest.fixture
def host(nc):  # noqa: F811
    h = FakeHost()
    nc.app.state.reach.host = lambda: h
    return h


def test_router_port_opens_the_firewall_and_says_the_address_can_change(nc, router, host):  # noqa: F811
    r = nc.post("/v1/mesh/reach", json={"mode": "port_forward"}, headers=OWNER)
    steps = " ".join(r.json()["plan"]["steps"])
    assert "remote_port" in steps and "can change" in steps and "SSH stay closed" in steps
    assert host.calls == []  # nothing on the box changes before the owner approves
    assert nc.post(f"/v1/actions/{r.json()['id']}/approve", headers=OWNER).status_code == 200
    assert wait_done(nc, r.json()["id"])["state"] == "succeeded"
    assert ("PUT", "/v1/remote-port", {"open": True}) in host.calls and host.open
    v = nc.get("/v1/mesh/reach", headers=OWNER).json()
    assert v["status"]["state"] == "on" and "can change" in v["status"]["detail"]
    assert v["router"]["firewall"]["state"] == "ok"
    t = nc.post("/v1/mesh/reach/test", headers=OWNER).json()
    assert {c["id"]: c for c in t["checks"]}["firewall"]["state"] == "ok"
    host.open = False  # someone flushed the chain by hand: the state says so
    assert nc.get("/v1/mesh/reach", headers=OWNER).json()["status"]["state"] == "connecting"


def test_off_closes_the_router_mapping_and_checks_it_is_gone_the_firewall_and_the_link(nc, router, host, net_settings):  # noqa: F811
    turn_on(nc, mode="port_forward")
    router.calls.clear()
    host.calls.clear()
    off = nc.post("/v1/mesh/reach", json={"mode": "off"}, headers=OWNER).json()
    assert off["mode"] == "off" and off["status"]["state"] == "off"
    assert [reach.UPNPC, "-d", "8444", "TCP"] in router.calls and [reach.UPNPC, "-d", "3478", "UDP"] in router.calls
    assert router.calls[-1] == [reach.UPNPC, "-l"]  # asked the router afterwards
    assert off["closed"]["router"]["state"] == "removed"
    assert ("PUT", "/v1/remote-port", {"open": False}) in host.calls and not host.open
    assert off["closed"]["firewall"]["state"] == "ok"
    assert ("DELETE", "/v1/relay-link", None) in host.calls and off["closed"]["relay_link"]["state"] == "ok"
    audit = [json.loads(line) for line in Path(net_settings.audit_path).read_text().splitlines() if "mesh.reach.changed" in line]
    assert audit[-1]["data"]["closed"] == {"router": "removed", "firewall": "ok", "relay_link": "ok"}


def test_off_says_when_the_router_still_lists_a_forward(nc, router, host):  # noqa: F811
    turn_on(nc, mode="port_forward")
    plain = router.run
    router.run = lambda argv: (0, " 0 TCP  8444->192.0.2.10:8444  'OneMind mesh' '' 0") if argv[1:] == ["-l"] else plain(argv)
    nc.app.state.reach.ports = lambda: reach.RouterPorts(run=router.run, exists=router.exists)
    off = nc.post("/v1/mesh/reach", json={"mode": "off"}, headers=OWNER).json()
    assert off["closed"]["router"]["state"] == "still_there" and "TCP 8444" in off["closed"]["router"]["detail"]


def test_off_with_natpmp_or_no_tools_never_claims_more_than_it_knows():
    calls = []
    nat = reach.RouterPorts(run=lambda a: calls.append(a) or (0, ""), exists=lambda p: p == reach.NATPMPC)
    assert nat.unmap()["state"] == "removed" and [reach.NATPMPC, "-a", "8444", "8444", "tcp", "0"] in calls
    refused = reach.RouterPorts(run=lambda a: (1, ""), exists=lambda p: p == reach.NATPMPC)
    assert refused.unmap()["state"] == "unknown"
    assert reach.RouterPorts(run=lambda a: (0, ""), exists=lambda p: False).unmap()["state"] == "unknown"


def test_own_relay_from_its_pairing_text(nc, router, host):  # noqa: F811
    r = nc.post("/v1/mesh/reach", json={"mode": "relay", "relay_pairing": PAIRING}, headers=OWNER)
    assert r.status_code == 202, r.text
    steps = " ".join(r.json()["plan"]["steps"])
    assert "relay.example.net (UDP 51821" in steps and "sign-in page" in steps and "as the internet" in steps
    assert nc.post(f"/v1/actions/{r.json()['id']}/approve", headers=OWNER).status_code == 200
    done = wait_done(nc, r.json()["id"])
    assert done["state"] == "succeeded"
    assert ("PUT", "/v1/relay-link", {"pairing": PAIRING}) in host.calls
    msg = json.dumps(done)
    assert f"--peer-key {HUB_KEY}" in msg and "--address 198.18.255.253/30" in msg and "--listen-port 51821" in msg
    assert "hub.onemind.internal=198.18.255.254:443" in msg and "control.onemind.internal=198.18.255.254:8444" in msg
    assert router.calls == []  # the relay method never touches the home router
    v = nc.get("/v1/mesh/reach", headers=OWNER).json()
    assert v["away"]["relay"] == "https://relay.example.net" and v["status"]["state"] == "connecting"
    host.link = {"state": "on", "last_handshake": "2026-12-14T05:00:00Z", "detail": "The link to your relay is up."}
    v = nc.get("/v1/mesh/reach", headers=OWNER).json()
    assert v["status"]["state"] == "on" and v["status"]["last_handshake"] == "2026-12-14T05:00:00Z"
    mesh = nc.get("/v1/mesh", headers=OWNER).json()
    assert mesh["relay"]["state"] == "on" and "does not work yet" not in mesh["relay"]["detail"]


def test_switching_method_closes_what_the_old_one_opened(nc, router, host):  # noqa: F811
    turn_on(nc, mode="port_forward")
    router.calls.clear()
    host.calls.clear()
    turn_on(nc, mode="relay", relay_pairing=PAIRING)
    assert [reach.UPNPC, "-d", "8444", "TCP"] in router.calls
    assert ("PUT", "/v1/remote-port", {"open": False}) in host.calls and not host.open
    host.calls.clear()
    other = PAIRING.replace("relay.example.net", "relay2.example.net")
    turn_on(nc, mode="relay", relay_pairing=other)
    assert [c[:2] for c in host.calls if c[1] == "/v1/relay-link"] == [("DELETE", "/v1/relay-link"), ("PUT", "/v1/relay-link")]


@pytest.mark.parametrize("body", [
    {"mode": "relay", "relay_pairing": PAIRING.replace("relay.example.net&", "relay.local&")},
    {"mode": "relay", "relay_pairing": PAIRING.replace("host=relay.example.net", "host=" + ".".join(["10", "0", "0", "9"]))},
    {"mode": "relay", "relay_pairing": PAIRING.replace("v2", "v1")},
    {"mode": "relay", "relay_pairing": PAIRING + "&code=x"},
    {"mode": "relay", "relay_pairing": PAIRING.replace("51821", "0")},
    {"mode": "relay", "relay_pairing": PAIRING.replace("https%3A", "http%3A")},
    {"mode": "relay", "relay_pairing": PAIRING, "relay_url": "https://other.example.net"},
    {"mode": "port_forward", "relay_pairing": PAIRING},
])
def test_bad_pairing_texts_are_refused_before_anything_is_filed(nc, host, body):  # noqa: F811
    assert nc.post("/v1/mesh/reach", json=body, headers=OWNER).status_code == 422
    assert host.calls == []


def test_turning_on_needs_the_passkey_every_time_once_passkeys_are_active(nc, router, host, monkeypatch):  # noqa: F811
    ident = nc.app.state.identity
    monkeypatch.setattr(ident, "passkeys_active", lambda: True)
    monkeypatch.setattr(ident, "cfg", dataclasses.replace(ident.cfg, require_passkey_approval=False))
    for body in ({"mode": "port_forward"}, {"mode": "relay", "relay_pairing": PAIRING}):
        r = nc.post("/v1/mesh/reach", json=body, headers=OWNER)
        refused = nc.post(f"/v1/actions/{r.json()['id']}/approve", headers=OWNER)
        assert refused.status_code == 401 and refused.json()["reason"] == "step_up_required", refused.text
    assert router.calls == [] and host.calls == []  # nothing opened without the passkey
    off = nc.post("/v1/mesh/reach", json={"mode": "off"}, headers=OWNER)
    assert off.status_code == 200  # taking exposure away needs no passkey


def test_the_relay_plan_says_devices_are_never_sent_home_and_which_relay_ports_to_open(nc, host):  # noqa: F811
    r = nc.post("/v1/mesh/reach", json={"mode": "relay", "relay_pairing": PAIRING}, headers=OWNER)
    steps = " ".join(r.json()["plan"]["steps"])
    assert "never at your home address" in steps and "TCP 443 and 8444 on the relay machine" in steps
