# SPDX-License-Identifier: Apache-2.0
"""V-04: every long-lived log/record stream judges its caller again while it is open, like GET /v1/events.

A real gateway talks to a real stand-in host service over a Unix socket (services and journal logs), to
the monitoring kube seam (app logs) and to a live server (data records). The stream is held open by a
source that never ends on its own, so a stream that returns at all was ended by the re-check. The
principal guard used for the host-socket and kube streams is the same hook the agent kill switch uses;
the data stream is ended by the real kill switch.
"""

from __future__ import annotations

import http.server
import shutil
import socketserver
import tempfile
import threading
import time
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import AGENT, OWNER
from onemind_core import streamguard
from onemind_core.app import create_app
from onemind_core.errors import ApiError
from onemind_core.hostlink import HostLinkSettings
from onemind_core.netconf import NetSettings
from test_datagrants import granted, live, sse, write  # noqa: F401 - live is a pytest fixture
from test_monitoring import FakeKube, install, mon, mclient, pod  # noqa: F401 - mclient is a pytest fixture

WAIT_S = 20  # generous: a cut stream returns within about one interval
END = "event: end\ndata: credential_revoked\n\n"


@pytest.fixture(autouse=True)
def fast_recheck(monkeypatch):
    monkeypatch.setattr(streamguard, "RECHECK_S", 0.1)


class HeldHost:
    """Answers any GET with one log line, then holds the connection open until close()."""

    def __init__(self):
        self.dir = tempfile.mkdtemp(prefix="sr")  # short: AF_UNIX paths are limited to about 100 bytes
        self.path = f"{self.dir}/host.sock"
        self.release = threading.Event()
        self.opened = threading.Event()
        host = self

        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"

            def log_message(self, *a):
                pass

            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.end_headers()
                self.wfile.write(b"first line\n")
                self.wfile.flush()
                host.opened.set()
                host.release.wait(WAIT_S)

        class S(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
            daemon_threads = True

        self.server = S(self.path, H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.release.set()
        self.server.shutdown()
        self.server.server_close()
        shutil.rmtree(self.dir, ignore_errors=True)


class Revoke:
    """A principal guard (the hook the agent kill switch uses) that refuses once switched on."""

    def __init__(self, client: TestClient):
        self.on = False
        client.app.state.gateway.principal_guards.append(self)

    def __call__(self, request, p):
        if self.on:
            raise ApiError(401, "unauthenticated", "the credential was revoked")


@contextmanager
def box(settings, clock, sock: str):
    s = replace(settings, sections={"net": NetSettings(host_socket=Path(sock)), "hostlink": HostLinkSettings(socket=Path(sock))})
    with TestClient(create_app(s, clock=clock)) as c:
        yield c


def get_in_thread(c: TestClient, url: str, headers: dict):
    out: dict = {}

    def run():
        r = c.get(url, headers=headers)
        out["status"], out["body"] = r.status_code, r.text

    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t, out


@pytest.mark.parametrize("url", ["/v1/system/services/onemind-gateway.service/logs?follow=true", "/v1/system/journal?follow=true"])
def test_a_revoked_caller_ends_a_quiet_host_log_stream(settings, clock, url):
    host = HeldHost()
    try:
        with box(settings, clock, host.path) as c:
            revoke = Revoke(c)
            t, out = get_in_thread(c, url, OWNER)
            assert host.opened.wait(WAIT_S)
            t.join(0.5)
            assert t.is_alive(), "the stream must stay open while the caller is valid"
            revoke.on = True
            t.join(WAIT_S)
            assert not t.is_alive(), "the stream outlived the credential"
            assert out["status"] == 200 and out["body"].endswith(END) and "data: first line" in out["body"]
            # the slot was given back: a new stream is judged afresh and refused
            assert c.get(url, headers=OWNER).status_code == 401
    finally:
        host.close()


def test_a_valid_caller_keeps_a_host_log_stream_until_the_host_ends_it(settings, clock):
    host = HeldHost()
    try:
        with box(settings, clock, host.path) as c:
            t, out = get_in_thread(c, "/v1/system/journal?follow=true", OWNER)
            assert host.opened.wait(WAIT_S)
            t.join(0.6)  # several re-checks pass
            assert t.is_alive()
            host.release.set()
            t.join(WAIT_S)
            assert out["body"].endswith("event: end\ndata: stream closed\n\n")
    finally:
        host.close()


def test_a_revoked_caller_ends_an_app_log_stream(mclient, clock):  # noqa: F811
    install(mclient, clock)
    held = threading.Event()
    killed = threading.Event()

    class Holding(FakeKube):
        from contextlib import contextmanager as _cm

        @_cm
        def follow(self, ns, pod, container, tail, max_s, guard=None):
            guard.attach(killed.set)  # what kubectl's process kill does

            def lines():
                yield "started"
                held.set()
                killed.wait(WAIT_S)

            yield lines()

    k = Holding()
    k.pods_by_ns["app-uptime-kuma"] = [pod("web-1")]
    mon(mclient).kube = k
    revoke = Revoke(mclient)
    t, out = get_in_thread(mclient, "/v1/apps/uptime-kuma/logs?follow=1", OWNER)
    assert held.wait(WAIT_S)
    t.join(0.5)
    assert t.is_alive()
    revoke.on = True
    t.join(WAIT_S)
    assert not t.is_alive(), "the stream outlived the credential"
    assert out["status"] == 200 and out["body"].endswith(END) and "data: started" in out["body"]


def test_the_agent_kill_switch_ends_an_open_data_stream(live, clock):  # noqa: F811
    granted(live, clock, "g-kill", data_class="location", read=True, grantee={"kind": "agent", "id": "hermes"})
    with live.stream("GET", "/v1/data/classes/location/stream", headers=AGENT) as r:
        events = sse(r)
        assert write(live).status_code == 201
        assert next(events)[0] == "record"
        started = time.monotonic()
        assert live.put("/v1/agents/kill-switch", json={"on": True, "reason": "test"}, headers=OWNER).status_code == 200
        assert next(events) == ("end", {"reason": "credential_revoked"})
    assert time.monotonic() - started < 5
