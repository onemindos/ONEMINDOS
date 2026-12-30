# SPDX-License-Identifier: Apache-2.0
"""Real gateway approval and audit, with a disposable synthetic host socket."""
from __future__ import annotations

import json
import secrets
from dataclasses import replace
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from socketserver import ThreadingMixIn, UnixStreamServer
from tempfile import TemporaryDirectory
from threading import Event, Thread

import pytest
from fastapi.testclient import TestClient

from conftest import ADULT, AGENT, OWNER
from onemind_core.app import create_app
from onemind_core.identity import IdentitySettings
from onemind_core.netconf import NetSettings
from test_identity import ORIGIN, RP_ID, SoftAuthenticator, csrf, register_passkey, setup_owner
from test_network_change import LOCAL_PEER, audit, box

PATH = "/v1/network/wifi"
NETWORK = {"interface": "wlan-fixture", "ap": "/org/freedesktop/NetworkManager/AccessPoint/7",
           "name": "Fixture Network", "security": "wpa-psk"}
JOIN = {**NETWORK, "zone": "home", "idempotency_key": "wifi-test"}


@pytest.fixture
def wifi_host():
    class Host:
        can_join = True
        zones = ["home"]
        profile = ""
        change = None
        approved = Event()
        calls = 0
        used_password = False
        password = secrets.token_hex(12)

    host = Host()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def send_doc(self, status, document):
            body = json.dumps(document).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path not in (PATH, PATH + "?scan=true"):
                return self.send_doc(404, {})
            return self.send_doc(200, {"available": True, "can_join": host.can_join, "change": host.change,
                                       "networks": [{**NETWORK, "join_zones": host.zones, "profile": host.profile, "zone": "home" if host.profile else None, "strength": 85, "connected": bool(host.change)}]})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            if self.path == PATH + "/join":
                host.calls += 1
                host.used_password = body.pop("password", "") == host.password
                assert body["name"] == NETWORK["name"] and body["zone"] == "home"
                host.change = {"action_id": body["action_id"], "interface": NETWORK["interface"],
                               "name": NETWORK["name"], "address": "192.0.2.31", "zone": "home",
                               "deadline": "2026-11-25T12:02:00Z", "result": "pending_confirmation"}
                self.send_doc(200, host.change)
                host.approved.set()
            elif self.path == PATH + "/keep" and host.change and body["action_id"] == host.change["action_id"]:
                host.change["result"] = "connected"
                self.send_doc(200, host.change)
            else:
                self.send_doc(409, {"reason": "no_pending_change"})

    class Server(ThreadingMixIn, UnixStreamServer):
        daemon_threads = True

    with TemporaryDirectory(prefix="wifi") as tmp:
        host.path = str(Path(tmp) / "host.sock")
        with Server(host.path, Handler) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            try:
                yield host
            finally:
                server.shutdown()


@pytest.mark.parametrize("verifier_lost", [False, True])
def test_owner_passkey_wifi_and_independent_gateway_readback(settings, clock, wifi_host, verifier_lost, monkeypatch):
    configured = replace(settings, sections={
        "identity": IdentitySettings(rp_id=RP_ID, origins=(ORIGIN,), cookie_secure=False),
        "net": NetSettings(host_socket=Path(wifi_host.path)),
    })
    with TestClient(create_app(configured, clock=clock), base_url=ORIGIN, client=LOCAL_PEER) as c:
        setup_owner(c, username="owner-fixture")
        key = SoftAuthenticator()
        register_passkey(c, key)
        assert c.get(PATH + "?scan=true").json()["networks"][0]["name"] == NETWORK["name"]
        response = c.post("https://localhost" + PATH + "/join", headers=csrf(c), json={**JOIN, "password": wifi_host.password})
        assert response.status_code == 202, response.text
        action = response.json()
        assert "password" not in action["params"] and wifi_host.password not in response.text
        assert wifi_host.calls == 0
        aid = action["id"]
        refused = c.post(f"/v1/actions/{aid}/approve", headers=csrf(c))
        assert refused.status_code == 401 and wifi_host.calls == 0
        opts = c.post(f"/v1/actions/{aid}/approve-options", headers=csrf(c))
        assert opts.status_code == 200, opts.text
        dispatches = []
        if verifier_lost:
            monkeypatch.setattr(c.app.state.gateway.actions, "spawn", dispatches.append)
        approved = c.post(f"/v1/actions/{aid}/approve", headers=csrf(c),
                          json={"webauthn": key.assert_(opts.json()["challenge"], flat=True)})
        assert approved.status_code == 200, approved.text
        if verifier_lost:
            wifi_host.zones = []
            assert len(dispatches) == 1
            dispatches[0]()
            assert wifi_host.calls == 0
            records = audit(settings)
            assert any(e["event"] == "action.approved" and e.get("action_id") == aid for e in records)
            assert any(e["event"] == "action.failed" and e.get("action_id") == aid for e in records)
            assert not any(e["event"] == "network.wifi.confirmed" for e in records)
            assert wifi_host.password.encode() not in settings.audit_path.read_bytes()
            return
        assert wifi_host.approved.wait(timeout=5)
        assert wifi_host.calls == 1 and wifi_host.used_password
        # A separate client queries this gateway while the simulated host reports the trial address.
        independent = TestClient(c.app, base_url=ORIGIN, client=LOCAL_PEER, cookies=c.cookies)
        try:
            read = independent.get(PATH)
            assert read.status_code == 200
            trial = read.json()["change"]
            assert trial["address"] == "192.0.2.31" and trial["action_id"] == aid
            confirm = independent.post(PATH + "/keep", headers=csrf(independent),
                                       json={"action_id": aid, "verified_reachable": True})
            assert confirm.status_code == 409, confirm.text
            assert confirm.json()["reason"] == "reachability_unverified"
            assert wifi_host.change["result"] == "pending_confirmation"
        finally:
            independent.close()
        assert not any(e["event"] == "network.wifi.confirmed" and e.get("action_id") == aid for e in audit(settings))
        assert wifi_host.password.encode() not in settings.audit_path.read_bytes()
        db = Path(settings.db_url.removeprefix("sqlite:///"))
        if db.is_file():
            assert all(wifi_host.password.encode() not in f.read_bytes() for f in db.parent.glob(db.name + "*"))


def test_wifi_denies_other_callers_and_missing_firewall(settings, clock, wifi_host):
    with box(settings, clock, wifi_host.path, passkey=False) as c:
        for who in (ADULT, AGENT):
            assert c.get(PATH, headers=who).status_code == 403
            assert c.post("https://localhost" + PATH + "/join", headers=who, json={**JOIN, "password": wifi_host.password}).status_code == 403
            assert c.post(PATH + "/keep", headers=who, json={"action_id": "act-1", "verified_reachable": True}).status_code == 403
        assert c.get(PATH).status_code == 401
        wifi_host.can_join = False
        response = c.post("https://localhost" + PATH + "/join", headers=OWNER, json={**JOIN, "password": wifi_host.password})
        assert response.status_code == 409
        assert wifi_host.calls == 0
        assert "network.wifi.join" not in [e.get("data", {}).get("type") for e in audit(settings)]


def test_wifi_validation_errors_do_not_echo_request_input(settings, clock, wifi_host):
    with box(settings, clock, wifi_host.path, passkey=False) as c:
        response = c.post("https://localhost" + PATH + "/join", headers=OWNER,
                          json={**JOIN, wifi_host.password: "unknown field", "password": {"invalid": wifi_host.password}})
        assert response.status_code == 422 and wifi_host.password not in response.text

@pytest.mark.parametrize("saved", [False, True])
def test_wifi_refuses_wrong_zone_before_filing(settings, clock, wifi_host, saved):
    if saved:
        wifi_host.profile = "/org/freedesktop/NetworkManager/Settings/4"
    with box(settings, clock, wifi_host.path, passkey=False) as c:
        response = c.post("https://localhost" + PATH + "/join", headers=OWNER,
                          json={**JOIN, "zone": "away", "profile": wifi_host.profile,
                                **({} if saved else {"password": wifi_host.password})})
        assert response.status_code == 409, response.text
        assert response.json()["reason"] == "reachability_unavailable"
        assert wifi_host.calls == 0
        assert not any(e["event"] == "action.requested" for e in audit(settings))
