# SPDX-License-Identifier: Apache-2.0
"""Keys and TPM (I27): a real gateway reads GET /v1/keys from a stand-in for `onemindd host serve` over a real
Unix socket. Owner only; the host's answer is checked again; an unreachable or old host reads as unavailable."""

from __future__ import annotations

import http.server
import json
import os
import shutil
import socketserver
import tempfile
import threading
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import ADULT, AGENT, GUEST, OWNER
from onemind_core.app import create_app
from onemind_core.hostlink import HostLinkSettings
from onemind_core.identity.scopes import required_scopes
from onemind_core.netconf import NetSettings
from onemind_core.routers.hostkeys import parse_keys

PCR = "3d458cfe55cc03ea1f443f1562beec8df51c75e14a9fcf9a7234a13f198e7969"
BODY = {
    "schema": "onemind.host.keys/v1", "at": "2026-12-02T12:00:00Z",
    "tpm": {"present": True, "pcr7_sha256": PCR},
    "fido": {"available": True, "keys": [{"vendor_id": "1050", "product_id": "0407", "name": "Yubico YubiKey OTP+FIDO+CCID"}]},
    "nvme": {"available": True, "drives": [{"device": "/dev/nvme0", "model": "Samsung SSD 980", "crypto_erase": False, "block_erase": True, "overwrite": False}]},
}


class FakeHost:
    def __init__(self, body=BODY):
        self.dir = tempfile.mkdtemp(prefix="hk")  # short: AF_UNIX paths are limited to about 100 bytes
        self.path = os.path.join(self.dir, "host.sock")
        host = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                code, doc = (200, host.body) if self.path == "/v1/keys" and host.body is not None else (404, {})
                raw = json.dumps(doc).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(raw)

        class S(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
            daemon_threads = True

        self.body = body
        self.server = S(self.path, H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        shutil.rmtree(self.dir, ignore_errors=True)


@contextmanager
def box(settings, clock, sock: str):
    s = replace(settings, sections={"net": NetSettings(host_socket=Path(sock)), "hostlink": HostLinkSettings(socket=Path(sock))})
    with TestClient(create_app(s, clock=clock)) as c:
        yield c


@pytest.fixture
def host():
    h = FakeHost()
    yield h
    h.close()


def test_the_owner_sees_the_tpm_the_keys_and_the_drives(settings, clock, host):
    with box(settings, clock, host.path) as c:
        r = c.get("/v1/system/hardware-keys", headers=OWNER)
        assert r.status_code == 200, r.text
        v = r.json()
        assert v["available"] is True and v["tpm"] == {"present": True, "pcr7_sha256": PCR, "problem": None}
        assert v["security_keys_available"] is True and v["security_keys"][0]["name"] == "Yubico YubiKey OTP+FIDO+CCID"
        assert v["nvme_drives"] == [{"device": "/dev/nvme0", "model": "Samsung SSD 980", "crypto_erase": False,
                                     "block_erase": True, "overwrite": False, "sanitize": True}]
        for who in (ADULT, GUEST, AGENT):
            assert c.get("/v1/system/hardware-keys", headers=who).status_code == 403


def test_an_unreachable_host_reads_as_unavailable(settings, clock):
    with box(settings, clock, "/nonexistent/host.sock") as c:
        v = c.get("/v1/system/hardware-keys", headers=OWNER).json()
        assert v["available"] is False and v["reason"] == "host_service_unreachable" and v["tpm"] is None


def test_an_old_host_service_without_the_route_reads_as_unavailable(settings, clock):
    h = FakeHost(body=None)
    try:
        with box(settings, clock, h.path) as c:
            v = c.get("/v1/system/hardware-keys", headers=OWNER).json()
            assert v["available"] is False and v["reason"] == "host_service_error"
    finally:
        h.close()


def test_the_gateway_checks_the_host_s_answer_again():
    now = datetime(2026, 12, 2, tzinfo=timezone.utc)
    assert parse_keys("nope", now).reason == "bad_response" and parse_keys({"schema": "other"}, now).reason == "bad_response"
    v = parse_keys({"schema": "onemind.host.keys/v1", "tpm": {"present": True, "pcr7_sha256": "XYZ"},
                    "fido": {"keys": [{"vendor_id": "zzzz", "product_id": "0407"}, {"vendor_id": "1050", "product_id": "0407", "name": "bad\x00name"}]},
                    "nvme": {"available": True, "drives": [{"device": "/dev/sda"}, {"device": "../nvme0"}]}}, now)
    assert v.tpm.pcr7_sha256 is None and v.security_keys_available is False
    assert [(k.vendor_id, k.name) for k in v.security_keys] == [("1050", None)]
    assert v.nvme_available is True and v.nvme_drives == []


def test_the_route_is_owner_scoped():
    assert required_scopes("GET", "/v1/system/hardware-keys") == ("system:admin",)
