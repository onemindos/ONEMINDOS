# SPDX-License-Identifier: Apache-2.0
"""'Check my connection' (I26): a real gateway asks a real host service socket for an mtr report. The JSON is what
internal/mtr emits (recorded from `mtr --report --json` on the research box); documentation addresses only."""

from __future__ import annotations

import json
import os
import socketserver
import tempfile
import threading
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import ADULT, AGENT, OWNER
from onemind_core.app import create_app
from onemind_core.hostmtr import parse_report, valid_target
from onemind_core.netconf import NetSettings

GOOD = {
    "schema": "onemind.mtr/v1", "target": "1.1.1.1", "ok": True,
    "hops": [
        {"n": 1, "host": "192.0.2.1", "loss_pct": 0.0, "sent": 10, "last_ms": 0.9, "avg_ms": 1.1, "best_ms": 0.8, "worst_ms": 2.0},
        {"n": 2, "host": "???", "loss_pct": 100.0, "sent": 10, "last_ms": 0.0, "avg_ms": 0.0, "best_ms": 0.0, "worst_ms": 0.0},
        {"n": 3, "host": "198.51.100.7", "loss_pct": 10.0, "sent": 10, "last_ms": 9.5, "avg_ms": 9.9, "best_ms": 9.1, "worst_ms": 12.4},
    ],
}
NO_NET = {"schema": "onemind.mtr/v1", "target": "1.1.1.1", "ok": False, "problem": "no_network",
          "message": "The box has no network route right now. Check the cable or Wi-Fi, then try again.", "hops": []}


class _Handler(socketserver.StreamRequestHandler):
    def handle(self):
        line = self.rfile.readline().decode()
        while self.rfile.readline().strip():
            pass
        self.server.seen.append(line.split(" ")[1] if " " in line else line)
        status, body = self.server.answer if line.startswith("GET /v1/network/mtr?target=") else (404, {})
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.wfile.write(f"HTTP/1.1 {status} X\r\nContent-Type: application/json\r\nContent-Length: {len(raw)}\r\nConnection: close\r\n\r\n".encode() + raw)


class _Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


@pytest.fixture
def host():
    d = tempfile.mkdtemp(prefix="mt")
    srv = _Server(os.path.join(d, "h.sock"), _Handler)
    srv.answer, srv.seen = (200, GOOD), []
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    srv.path = os.path.join(d, "h.sock")
    yield srv
    srv.shutdown()
    srv.server_close()


def box(settings, clock, executor, sock: str):
    return TestClient(create_app(replace(settings, sections={"net": NetSettings(host_socket=Path(sock))}), clock=clock, executor=executor))


def test_owner_gets_hops_and_loss_and_the_default_target(settings, clock, executor, host):
    r = box(settings, clock, executor, host.path).post("/v1/network/check", headers=OWNER)
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["ok"] and b["problem"] is None and b["dropped"] == 0
    assert [h["host"] for h in b["hops"]] == ["192.0.2.1", "???", "198.51.100.7"]
    assert b["hops"][2]["loss_pct"] == 10.0 and b["hops"][2]["avg_ms"] == 9.9
    assert host.seen == ["/v1/network/mtr?target=1.1.1.1"]


def test_a_named_target_is_passed_on_encoded(settings, clock, executor, host):
    c = box(settings, clock, executor, host.path)
    assert c.post("/v1/network/check", headers=OWNER, json={"target": "example.com"}).status_code == 200
    assert host.seen[-1] == "/v1/network/mtr?target=example.com"


@pytest.mark.parametrize("bad", ["-c1", "a b", "x;rm -rf", "fe80::1%eth0", "a..b", "x" * 300, "host\n"])
def test_a_bad_target_is_refused_before_the_host_is_asked(settings, clock, executor, host, bad):
    r = box(settings, clock, executor, host.path).post("/v1/network/check", headers=OWNER, json={"target": bad})
    assert r.status_code == 422 and host.seen == []


def test_no_network_is_a_plain_answer_not_an_error(settings, clock, executor, host):
    host.answer = (200, NO_NET)
    b = box(settings, clock, executor, host.path).post("/v1/network/check", headers=OWNER).json()
    assert b["ok"] is False and b["problem"] == "no_network" and b["hops"] == [] and "no network route" in b["message"]


@pytest.mark.parametrize("who", [ADULT, AGENT])
def test_only_the_owner_may_check(settings, clock, executor, host, who):
    r = box(settings, clock, executor, host.path).post("/v1/network/check", headers=who)
    assert r.status_code in (401, 403) and host.seen == []


def test_unreachable_host_service_and_garbage_are_said_not_hidden(settings, clock, executor, host):
    c = box(settings, clock, executor, "/nonexistent/h.sock")
    assert c.post("/v1/network/check", headers=OWNER).json()["problem"] == "host_service_unreachable"
    c = box(settings, clock, executor, host.path)
    host.answer = (500, {})
    assert c.post("/v1/network/check", headers=OWNER).json()["problem"] == "host_service_error"
    host.answer = (200, b"not json")
    assert c.post("/v1/network/check", headers=OWNER).json()["problem"] == "bad_response"


def test_every_hop_is_rechecked_and_bad_ones_dropped():
    bad = dict(GOOD, hops=GOOD["hops"] + [
        {"n": 4, "host": "a\nb", "loss_pct": 0, "sent": 10}, {"n": 5, "host": "x", "loss_pct": 150, "sent": 10},
        {"n": 0, "host": "x", "loss_pct": 0, "sent": 10}, {"n": 6, "host": "x", "loss_pct": 0, "sent": 10, "avg_ms": "fast"}, "junk"])
    r = parse_report(bad, "1.1.1.1")
    assert r.ok and len(r.hops) == 3 and r.dropped == 5
    assert parse_report({"schema": "other", "hops": []}, "t").problem == "bad_response"
    assert parse_report(dict(NO_NET, problem="rm -rf"), "t").problem == "failed"


def test_target_rules():
    for ok in ("1.1.1.1", "2001:db8::1", "example.com", "box.local", "example.com."):
        assert valid_target(ok), ok
    for bad in ("", "-x", "a b", "fe80::1%eth0", "a..b", None, 5):
        assert not valid_target(bad), bad


def test_openapi_describes_the_route(client):
    op = client.get("/openapi.json").json()["paths"]["/v1/network/check"]["post"]
    assert op["operationId"] == "network.check"
