# SPDX-License-Identifier: Apache-2.0
"""WO-135, with a real browser: the image's starting.html, opened as a file, against a running gateway.

Runs where a Chromium or Chrome is installed (or named by ONEMIND_TEST_CHROMIUM) and is skipped elsewhere. The page
asks http://localhost:8080, so the browser is told to dial the test's own port for that name; the gateway sees the
same Host header and a loopback connection, as on the box.

A failure says why: the browser's own messages, when and how it ended, what the machine allows it (its sandbox), what it
had open, and whether the gateway had started and answered. None of that decides whether the test passes.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest
import uvicorn

from onemind_core.app import create_app

PAGE = Path(__file__).resolve().parents[2] / "os/rootfs/layers/onemind/usr/share/onemind/screen/starting.html"
# google-chrome first: on GitHub's Ubuntu machines AppArmor lets it start its sandbox, and the chromium there cannot.
BROWSER = os.environ.get("ONEMIND_TEST_CHROMIUM") or next(
    (p for p in map(shutil.which, ("google-chrome", "chromium", "chrome-headless-shell")) if p), None)
CORP = b"cross-origin-resource-policy"


def answer(url):
    """(status, body) of one direct question, or the kind of error. Never raises."""
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=5) as r:
            return r.status, r.read(20_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, ""
    except Exception as exc:  # noqa: BLE001  (evidence never fails a test)
        return type(exc).__name__, ""


def pages(profile):
    """What the running browser has open: [[type, address, title]], asked over its own debug port, or why not."""
    try:
        port = int((profile / "DevToolsActivePort").read_text().split()[0])
        targets = json.loads(answer(f"http://127.0.0.1:{port}/json/list")[1])
        return [[t.get("type"), t.get("url"), t.get("title")] for t in targets]
    except Exception as exc:  # noqa: BLE001
        return f"not known ({type(exc).__name__})"


def machine(browser):
    """Which browser this is, and what decides whether its sandbox can start here."""
    def read(path):
        try:
            return Path(path).read_text().strip()
        except OSError:
            return "none"
    real = Path(browser).resolve()
    try:
        version = subprocess.run([browser, "--version"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, timeout=10).stdout.decode("utf-8", "replace").strip()[:200]
    except (OSError, subprocess.SubprocessError) as exc:
        version = type(exc).__name__
    helpers = {n: oct((real.parent / n).stat().st_mode & 0o7777) for n in ("chrome-sandbox", "chrome_sandbox")
               if (real.parent / n).exists()}
    return {"browser": browser, "real path": str(real), "version": version, "as root": os.geteuid() == 0,
            "sandbox helper beside it": helpers or "none",
            "kernel.apparmor_restrict_unprivileged_userns": read("/proc/sys/kernel/apparmor_restrict_unprivileged_userns"),
            "kernel.unprivileged_userns_clone": read("/proc/sys/kernel/unprivileged_userns_clone"),
            "user.max_user_namespaces": read("/proc/sys/user/max_user_namespaces")}


def explained(asked, facts, browser, messages):
    """The text of a failure: what the gateway answered in time, the facts, and the browser's own messages, shortened."""
    text = messages.read_text(errors="replace") if messages.exists() else ""
    if len(text) > 6000:
        text = f"{text[:4000]}\n[... {len(text) - 6000} characters left out ...]\n{text[-2000:]}"
    lines = [f"{name}: {value}" for name, value in {**facts, **machine(browser)}.items()]
    return "\n".join([f"answered: {asked}", *lines, "the browser's messages:", text or "(none)"])


def test_a_browser_that_ends_at_once_is_explained(tmp_path):
    said = tmp_path / "browser.log"
    with said.open("wb") as out:
        subprocess.run([sys.executable, "-c", "import sys; sys.exit('No usable sandbox!' + ' ' * 9000 + 'the end')"],
                       stderr=out)
    text = explained([], {"the browser ended": "after 0.1 s with code 1"}, sys.executable, said)
    for part in ("answered: []", "with code 1", "No usable sandbox!", "characters left out", "the end", "version: Python",
                 "kernel.apparmor_restrict_unprivileged_userns: "):
        assert part in text
    assert len(text) < 8000
    assert pages(tmp_path) == "not known (FileNotFoundError)"


@pytest.mark.skipif(BROWSER is None, reason="no Chromium or Chrome on this machine (ONEMIND_TEST_CHROMIUM names one)")
@pytest.mark.parametrize("as_before", [False, True], ids=["the-gateway", "with-the-old-header"])
def test_the_starting_page_opens_the_dashboard(settings, clock, tmp_path, as_before):
    gateway, asked = create_app(settings, clock=clock), []

    async def app(scope, receive, send):
        async def seen(msg):
            if msg["type"] == "http.response.start":
                asked.append((time.monotonic(),
                              (scope["path"], scope.get("query_string", b"").decode(), msg["status"])))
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
        profile, messages = tmp_path / "profile", tmp_path / "browser.log"
        out, begun, facts = messages.open("wb"), time.monotonic(), {}
        since = lambda: f"after {time.monotonic() - begun:.1f} s"
        # Only what is answered before `end` decides. Later answers (in the last sleep, during the look, while the browser
        # and the gateway are stopped) are shown in the text of a failure and never count.
        in_time = lambda: [what for when, what in asked if when < end]
        too_late = lambda: [what for when, what in asked if when >= end]
        why = lambda: explained(in_time(), {**facts, "answered too late, the direct question included": too_late()},
                                BROWSER, messages)
        page = subprocess.Popen(
            [BROWSER, "--headless", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
             "--disable-background-networking", f"--user-data-dir={profile}", "--remote-debugging-port=0",
             f"--host-resolver-rules=MAP localhost:8080 127.0.0.1:{port}",
             PAGE.as_uri() + "?next=%2F%3Fkiosk%3D1"], stdout=out, stderr=out)
        try:
            health = lambda: sum(1 for path, _, status in in_time() if path == "/healthz" and status == 200)
            opened = lambda: ("/", "kiosk=1", 200) in in_time()
            end = time.monotonic() + 60
            while time.monotonic() < end and not opened() and health() < 4:
                if server.started:
                    facts.setdefault("the gateway had started", since())
                if page.poll() is not None:
                    facts.setdefault("the browser ended", f"{since()} with code {page.returncode}")
                time.sleep(0.1)
            if not opened() and health() < 4:
                # The time ran out: look before anything is stopped. Looking gives the page no second more.
                facts.setdefault("the gateway had started", "never")
                facts.setdefault("the browser ended", "never")
                facts["the gateway's thread runs"] = thread.is_alive()
                facts["asked directly, the gateway answers"] = answer(f"http://127.0.0.1:{port}/v1/instance/name")[0]
                facts["the browser has open"] = pages(profile)
        finally:
            page.terminate()
            page.wait(timeout=20)
            server.should_exit = True
            thread.join(timeout=20)
            out.close()
    assert health() >= 1, why()
    if as_before:
        assert not opened() and health() >= 4, why()      # it keeps asking and stays: the fault
    else:
        assert opened() and health() == 1, why()          # the first answer opens the dashboard


HEALTH, OPENED = ("/healthz", ""), ("/", "kiosk=1")


def played(monkeypatch, tmp_path, as_before, asks):
    """The test above with a clock of its own, and without a browser, a server or a wait.

    `asks` says what is asked for at which moment: a second of that clock, or a step of the ending ("look", "terminate",
    "wait", "shutdown"). One sleep takes 7 s, so the last one begins at 56 s and ends at 63 s, past the 60 s.
    """
    asks, now, app = dict(asks), [0.0], []

    async def gateway(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": [(CORP, b"cross-origin")]})

    async def nothing(*_):
        pass

    def ask(moment):
        for path, query in asks.pop(moment, ()):
            asyncio.run(app[0]({"type": "http", "path": path, "query_string": query.encode()}, nothing, nothing))

    def sleep(_):
        until = now[0] + 7
        for now[0] in sorted(m for m in asks if not isinstance(m, str) and m <= until):
            ask(now[0])
        now[0] = until

    class Page:
        returncode = None

        def __init__(self, *_, **__):
            pass

        def poll(self):
            return None

        def terminate(self):
            ask("terminate")

        def wait(self, timeout):
            ask("wait")

    class Server:
        started = True
        should_exit = property(None, lambda self, _: self.stop.set())

        def __init__(self, config):
            app.append(config)
            self.stop = threading.Event()

        def run(self, sockets):
            self.stop.wait(20)
            ask("shutdown")

    for name, value in {
            "time": SimpleNamespace(monotonic=lambda: now[0], sleep=sleep), "subprocess": SimpleNamespace(Popen=Page),
            "uvicorn": SimpleNamespace(Config=lambda app, **_: app, Server=Server), "BROWSER": "none",
            "create_app": lambda *_, **__: gateway, "machine": lambda _: {},
            "answer": lambda _: (ask("look"), "")}.items():
        monkeypatch.setattr(sys.modules[__name__], name, value)
    try:
        test_the_starting_page_opens_the_dashboard(None, None, tmp_path, as_before)
    finally:
        assert not asks, "every moment came"


@pytest.mark.parametrize("as_before", [False, True], ids=["the-gateway", "with-the-old-header"])
@pytest.mark.parametrize("moment", [60, 60.001, "look", "terminate", "wait", "shutdown"])
def test_an_answer_after_the_60_seconds_is_shown_and_never_counts(monkeypatch, tmp_path, as_before, moment):
    missing = [HEALTH] * 3 if as_before else [OPENED]
    with pytest.raises(AssertionError) as failed:
        played(monkeypatch, tmp_path, as_before, {7: [HEALTH], moment: missing})
    text = str(failed.value)
    assert "answered: [('/healthz', '', 200)]\n" in text
    assert f"answered too late, the direct question included: {[(*a, 200) for a in missing]}\n" in text


def test_what_is_answered_within_the_60_seconds_decides(monkeypatch, tmp_path):
    played(monkeypatch, tmp_path, False, {59.999: [HEALTH, OPENED]})
    played(monkeypatch, tmp_path, True, {7: [HEALTH], 59.999: [HEALTH] * 3})
    # A second question is a fault while the time runs, also when the ending has begun, and is none after it.
    with pytest.raises(AssertionError):
        played(monkeypatch, tmp_path, False, {7: [HEALTH, OPENED], "terminate": [HEALTH]})
    played(monkeypatch, tmp_path, False, {59.999: [HEALTH, OPENED], "shutdown": [HEALTH]})
