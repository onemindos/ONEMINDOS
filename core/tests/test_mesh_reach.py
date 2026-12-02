# SPDX-License-Identifier: Apache-2.0
"""Reach from anywhere (reach.py): the owner-approved switch, the router forward through upnpc/natpmpc (faked here:
no real router is touched), off at once, what non-owners see, and the live test's honest verdicts."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from conftest import ADULT, AGENT, OWNER
from onemind_core import reach
from test_net import hs, kube, nc, net_settings  # noqa: F401 (fixtures)

HOME = lambda last: ".".join(["192", "168", "1", str(last)])  # noqa: E731 (a home address, built for hygiene)
PUBLIC = ".".join(["1", "2", "3", "4"])  # any global address; documentation ranges are not global


class FakeRouter:
    """upnpc and natpmpc as the box would see them: every call recorded, answers scripted."""

    def __init__(self, upnp=True, natpmp=False, accepts=True, external=PUBLIC):
        self.calls: list[list[str]] = []
        self.tools = {reach.UPNPC: upnp, reach.NATPMPC: natpmp}
        self.accepts, self.external = accepts, external

    def exists(self, path: str) -> bool:
        return self.tools.get(path, False)

    def run(self, argv: list[str]) -> tuple[int, str]:
        self.calls.append(argv)
        if argv[0] == reach.UPNPC and "-a" in argv:
            return (0, f"external {self.external}:{argv[-3]} {argv[-2]} is redirected to internal x") if self.accepts \
                else (0, "AddPortMapping() failed with code 718")
        if argv[0] == reach.UPNPC and argv[1:] == ["-s"]:
            return 0, f"ExternalIPAddress = {self.external}"
        if argv[0] == reach.NATPMPC and "-a" in argv:
            return (0 if self.accepts else 1), ""
        if argv[0] == reach.NATPMPC:
            return 0, f"Public IP address : {self.external}"
        return 0, ""


@pytest.fixture
def router(monkeypatch):
    r = FakeRouter()
    monkeypatch.setattr(reach, "run_cmd", r.run)
    monkeypatch.setattr(reach, "tool_exists", r.exists)
    # Nothing in these tests leaves the machine: names and probes are scripted per test.
    monkeypatch.setattr(reach, "resolve", lambda host: [])
    monkeypatch.setattr(reach, "tls_probe", lambda *a: False)
    return r


def wait_done(client, aid: str) -> dict:
    for _ in range(200):
        a = client.get(f"/v1/actions/{aid}", headers=OWNER).json()
        if a["state"] in ("succeeded", "failed", "outcome_unknown"):
            return a
        time.sleep(0.02)
    raise AssertionError(f"action {aid} did not finish: {a['state']}")


def turn_on(client, **body) -> dict:
    r = client.post("/v1/mesh/reach", json=body, headers=OWNER)
    assert r.status_code == 202, r.text
    a = r.json()
    assert client.post(f"/v1/actions/{a['id']}/approve", headers=OWNER).status_code == 200
    return wait_done(client, a["id"])


def test_port_forward_waits_for_the_owner_then_asks_the_router(nc, router, net_settings):
    r = nc.post("/v1/mesh/reach", json={"mode": "port_forward"}, headers=OWNER)
    assert r.status_code == 202, r.text
    a = r.json()
    assert a["type"] == "mesh.reach.set" and a["state"] == "awaiting_approval" and a["risk"] == "sensitive"
    assert "8444" in " ".join(a["plan"]["steps"]) and "3478" in " ".join(a["plan"]["steps"])
    assert router.calls == []  # nothing touches the router before an owner approves
    assert nc.post(f"/v1/actions/{a['id']}/approve", headers=AGENT).status_code == 403
    assert nc.post(f"/v1/actions/{a['id']}/approve", headers=OWNER).status_code == 200
    assert wait_done(nc, a["id"])["state"] == "succeeded"
    adds = [c for c in router.calls if "-a" in c]
    assert adds == [[reach.UPNPC, "-e", "OneMind mesh", "-a", "192.0.2.10", "8444", "8444", "TCP", "0"],
                    [reach.UPNPC, "-e", "OneMind mesh", "-a", "192.0.2.10", "3478", "3478", "UDP", "0"]]
    v = nc.get("/v1/mesh/reach", headers=OWNER).json()
    assert v["mode"] == "port_forward" and v["router"]["state"] == "mapped" and v["router"]["external_ip"] == PUBLIC
    assert v["away"] == {"domain": None, "relay": None}  # away from home the apps use the mesh itself
    audit = Path(net_settings.audit_path).read_text()
    assert '"mesh.reach.changed"' in audit


def test_only_an_owner_turns_reach_on_or_off(nc, router):
    assert nc.post("/v1/mesh/reach", json={"mode": "port_forward"}, headers=ADULT).status_code == 403
    assert nc.post("/v1/mesh/reach", json={"mode": "off"}, headers=ADULT).status_code == 403
    assert nc.post("/v1/mesh/reach/test", headers=ADULT).status_code == 403
    assert nc.post("/v1/mesh/reach", json={"mode": "port_forward"}, headers=AGENT).status_code == 403


def test_natpmp_when_the_router_has_no_upnp_and_plain_words_when_it_has_neither(nc, router):
    router.tools = {reach.UPNPC: False, reach.NATPMPC: True}
    assert turn_on(nc, mode="port_forward")["state"] == "succeeded"
    v = nc.get("/v1/mesh/reach", headers=OWNER).json()
    assert v["router"]["method"] == "natpmp" and [reach.NATPMPC, "-a", "8444", "8444", "tcp", "7200"] in router.calls
    nc.app.state.reach.renew()  # NAT-PMP forwards are renewed while on
    assert sum(1 for c in router.calls if c[:3] == [reach.NATPMPC, "-a", "8444"]) == 2

    router.accepts = False
    router.tools = {reach.UPNPC: True, reach.NATPMPC: False}
    done = turn_on(nc, mode="port_forward")
    assert done["state"] == "succeeded"  # the switch is saved; the router's no is said plainly, never hidden
    v = nc.get("/v1/mesh/reach", headers=OWNER).json()
    assert v["router"]["state"] == "failed" and v["router"]["reason"] == "router_refused"
    router.tools = {}
    turn_on(nc, mode="port_forward")
    assert nc.get("/v1/mesh/reach", headers=OWNER).json()["router"]["reason"] == "no_router_tools"


def test_off_applies_at_once_and_takes_the_forwards_away(nc, router, net_settings):
    turn_on(nc, mode="port_forward")
    r = nc.post("/v1/mesh/reach", json={"mode": "off"}, headers=OWNER)
    assert r.status_code == 200 and r.json()["mode"] == "off"
    assert [reach.UPNPC, "-d", "8444", "TCP"] in router.calls and [reach.UPNPC, "-d", "3478", "UDP"] in router.calls


def test_domain_and_relay_addresses_are_strict_and_reach_the_apps(nc, router):
    for bad in ("http://box.example.org", "https://box.local", "https://hub.onemind.internal", f"https://{HOME(4)}",
                "https://100.64.0.9", "https://box.example.org/path", "https://box.example.org:99999"):
        r = nc.post("/v1/mesh/reach", json={"mode": "domain", "domain_url": bad}, headers=OWNER)
        assert r.status_code == 422, bad
    assert nc.post("/v1/mesh/reach", json={"mode": "domain"}, headers=OWNER).status_code == 422
    assert nc.post("/v1/mesh/reach", json={"mode": "relay", "domain_url": "https://a.example.org"},
                   headers=OWNER).status_code == 422
    assert turn_on(nc, mode="domain", domain_url="https://Box.Example.org:8443/")["state"] == "succeeded"
    # anyone signed in sees where the apps may dial, not the owner's router details
    seen = nc.get("/v1/mesh/reach", headers=ADULT).json()
    assert seen["away"] == {"domain": "https://box.example.org:8443", "relay": None}
    assert "router" not in seen and "params" not in seen
    assert router.calls == []  # a domain never touches the router
    turn_on(nc, mode="relay", relay_url="https://relay.example.net:443")
    assert nc.get("/v1/mesh/reach", headers=ADULT).json()["away"] == {"domain": None, "relay": "https://relay.example.net"}


def test_port_forward_needs_the_mesh_on(nc, router):
    assert nc.put("/v1/mesh/settings", json={"enabled": False}, headers=OWNER).status_code == 200
    r = nc.post("/v1/mesh/reach", json={"mode": "port_forward"}, headers=OWNER)
    assert r.status_code == 409 and r.json()["reason"] == "mesh_off"


def test_the_live_test_never_claims_more_than_it_saw(nc, router, monkeypatch):
    assert nc.post("/v1/mesh/reach/test", headers=OWNER).json()["result"] == "off"
    turn_on(nc, mode="port_forward")
    t = nc.post("/v1/mesh/reach/test", headers=OWNER).json()
    by = {c["id"]: c for c in t["checks"]}
    assert t["result"] == "blocked" and "mobile data" in t["proof"]
    assert by["router"]["state"] == "ok" and by["public_address"]["state"] == "ok"
    assert by["name"]["state"] == "fail" and "founder call 2" in by["name"]["text"]  # control.onemind.internal
    assert by["firewall"]["state"] == "fail" and "host.nft" in by["firewall"]["text"]
    assert nc.get("/v1/mesh/reach", headers=OWNER).json()["last_test"]["result"] == "blocked"


def test_live_test_verdicts(tmp_path):
    ca = tmp_path / "ca.crt"
    st = {"mode": "port_forward", "params": {"public_name": "home.example.org"},
          "router": {"state": "mapped", "external_ip": "100.64.3.4"}}
    cg = reach.live_test(st, control_url="https://control.onemind.internal:8444", ca_file=ca,
                         router=reach.RouterPorts(run=lambda a: (0, ""), exists=lambda p: False),
                         lookup=lambda h: ["100.64.3.4"], probe=lambda *a: True)
    assert {c["id"]: c["state"] for c in cg["checks"]}["public_address"] == "fail"
    assert "carrier-grade NAT" in " ".join(c["text"] for c in cg["checks"])

    dom = {"mode": "domain", "params": {"domain_url": "https://box.example.org:8443"}, "router": None}
    seen: list = []
    ok = reach.live_test(dom, control_url="https://x.example", ca_file=ca, router=reach.RouterPorts(lambda a: (0, ""), lambda p: False),
                         lookup=lambda h: [PUBLIC], probe=lambda *a: seen.append(a) or True)
    assert ok["result"] == "works_from_inside"
    assert seen[0][:3] == (PUBLIC, 8443, "hub.onemind.internal"), "the probe checks the box's own certificate name"
    private = reach.live_test(dom, control_url="https://x.example", ca_file=ca, router=reach.RouterPorts(lambda a: (0, ""), lambda p: False),
                              lookup=lambda h: [HOME(9)], probe=lambda *a: True)
    assert private["result"] == "blocked"  # a domain pointing home-only is not reach from anywhere


def test_router_tools_run_without_a_shell_and_survive_a_missing_binary():
    assert reach.run_cmd(["/nonexistent/upnpc", "-s"]) == (127, "")
    assert reach.RouterPorts._ip("junk ExternalIPAddress = 999.1.1.1") is None
    assert reach.address_kind(HOME(1)) == "private" and reach.address_kind(None) == "unknown"
