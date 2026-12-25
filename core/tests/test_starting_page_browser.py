# SPDX-License-Identifier: Apache-2.0
"""WO-135, with a real browser: the image's starting.html, opened as a file, against a running gateway.

Runs where a Chromium or Chrome is installed (or named by ONEMIND_TEST_CHROMIUM) and is skipped elsewhere. The page
asks http://localhost:8080, so the browser is told to dial the test's own port for that name; the gateway sees the
same Host header and a loopback connection, as on the box.
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import pytest
import uvicorn

from onemind_core.app import create_app

PAGE = Path(__file__).resolve().parents[2] / "os/rootfs/layers/onemind/usr/share/onemind/screen/starting.html"
BROWSER = os.environ.get("ONEMIND_TEST_CHROMIUM") or next(
    (p for p in map(shutil.which, ("chromium", "google-chrome", "chrome-headless-shell")) if p), None)
CORP = b"cross-origin-resource-policy"


@pytest.mark.skipif(BROWSER is None, reason="no Chromium or Chrome on this machine (ONEMIND_TEST_CHROMIUM names one)")
@pytest.mark.parametrize("as_before", [False, True], ids=["the-gateway", "with-the-old-header"])
def test_the_starting_page_opens_the_dashboard(settings, clock, tmp_path, as_before):
    gateway, asked = create_app(settings, clock=clock), []

    async def app(scope, receive, send):
        async def seen(msg):
            if msg["type"] == "http.response.start":
                asked.append((scope["path"], scope.get("query_string", b"").decode(), msg["status"]))
                if as_before:   # the control: what every answer said before WO-135
                    msg = {**msg, "headers": [(k, b"same-origin" if k == CORP else v) for k, v in msg["headers"]]}
            await send(msg)
        await gateway(scope, receive, seen if scope["type"] == "http" else send)

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        page = subprocess.Popen(
            [BROWSER, "--headless", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
             "--disable-background-networking", f"--user-data-dir={tmp_path / 'profile'}", "--remote-debugging-port=0",
             f"--host-resolver-rules=MAP localhost:8080 127.0.0.1:{port}",
             PAGE.as_uri() + "?next=%2F%3Fkiosk%3D1"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            health = lambda: sum(1 for path, _, status in asked if path == "/healthz" and status == 200)
            opened = lambda: ("/", "kiosk=1", 200) in asked
            end = time.monotonic() + 60
            while time.monotonic() < end and not opened() and health() < 4:
                time.sleep(0.1)
        finally:
            page.terminate()
            page.wait(timeout=20)
            server.should_exit = True
            thread.join(timeout=20)
    assert health() >= 1, asked
    if as_before:
        assert not opened() and health() >= 4, asked      # it keeps asking and stays: the fault
    else:
        assert opened() and health() == 1, asked          # the first answer opens the dashboard
