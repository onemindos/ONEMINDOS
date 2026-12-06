# SPDX-License-Identifier: Apache-2.0
"""The dashboard Terminal (worklist #35): core/onemind_core/terminal.py and routers/terminal.py.

Who may get a ticket (owner, browser session, fresh step-up), the one-use ticket, the audit of start and end with no
content, the idle timeout, and the frames sent to the box's terminal socket. The shell itself is a scripted one here;
internal/boxterm has the pty and the framing tests on the box side.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import socket
import struct
import tempfile
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from conftest import ADULT, AGENT, OWNER
from onemind_core.app import create_app
from onemind_core.terminal import CLOSE_IDLE, MAX_FRAME, SocketConnector, TerminalSettings
from test_identity import LOCAL_PEER, SoftAuthenticator, csrf, id_settings, register_passkey, setup_owner, stepped

OWNER_WHO = {"id": "zeus", "kind": "person", "role": "owner"}


class Shell:
    """A scripted shell: what it should print, and what the browser sent it."""

    def __init__(self, says=(b"admin@box:~$ ",)):
        self.says, self.got, self.sizes, self.closed = list(says), [], [], False
        self.gate = asyncio.Event()

    async def recv(self):
        await asyncio.sleep(0)
        if self.says:
            return self.says.pop(0)
        await self.gate.wait()
        return None

    async def send(self, data):
        self.got.append(data)

    async def resize(self, cols, rows):
        self.sizes.append((cols, rows))

    async def close(self):
        self.closed = True
        self.gate.set()


class Scripted:
    def __init__(self):
        self.opened: list[tuple[Shell, int, int]] = []

    async def open(self, cols, rows):
        s = Shell()
        self.opened.append((s, cols, rows))
        return s


@pytest.fixture
def term(client):
    broker = client.app.state.terminal
    broker.connector = Scripted()
    broker.ready = lambda: True
    return client


def eventually(check, seconds=3.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.01)
    return check()


def lines(c, prefix="terminal."):
    path = c.app.state.settings.audit_path
    return [x for x in map(json.loads, path.read_text().splitlines()) if x["event"].startswith(prefix)]


def refused(c, url, **kw):
    with pytest.raises(WebSocketDisconnect) as e, c.websocket_connect(url, **kw):
        pass
    return e.value.code


# ---- who may ask ---------------------------------------------------------------------------------------------
def test_status_is_owner_only_and_says_why_not_without_the_box_service(client):
    r = client.get("/v1/terminal", headers=OWNER)
    assert r.status_code == 200
    body = r.json()
    assert body["available"] is False and body["reason"] == "terminal_unavailable"
    assert "onemind-terminal.socket" in body["message"] and body["user"] == "admin"
    assert body["idle_timeout_s"] == 900 and body["targets"] == [{"id": "box", "name": "This box", "available": False}]
    assert "onemind login" in body["cli_hint"]
    for who in (ADULT, AGENT):
        assert client.get("/v1/terminal", headers=who).status_code == 403
    assert client.get("/v1/terminal").status_code == 401


def test_a_ticket_is_refused_without_the_service_to_non_owners_and_to_api_tokens(term, client):
    term.app.state.terminal.ready = lambda: False
    r = client.post("/v1/terminal/sessions", headers=OWNER)
    assert (r.status_code, r.json()["reason"]) == (409, "terminal_unavailable")
    term.app.state.terminal.ready = lambda: True
    for who in (ADULT, AGENT):
        assert client.post("/v1/terminal/sessions", headers=who).status_code == 403
    # The owner's API token (the CLI, a script) never opens a shell: only a browser sign-in does.
    r = client.post("/v1/terminal/sessions", headers=OWNER)
    assert (r.status_code, r.json()["reason"]) == (403, "session_required")
    denied = [x for x in lines(client, "authz.denied") if x["data"]["attempted"] == "open a terminal"]
    assert {x["data"]["reason"] for x in denied} == {"permission_denied", "session_required"}
    assert term.app.state.terminal.connector.opened == []


def test_the_signed_in_owner_needs_a_fresh_step_up_each_time(settings, clock):
    with TestClient(create_app(id_settings(settings), clock=clock), client=LOCAL_PEER) as c:
        c.app.state.terminal.ready = lambda: True
        setup_owner(c)
        register_passkey(c, SoftAuthenticator())
        clock.advance(3600)  # long after the sign-in: the 5-minute window has passed
        r = c.post("/v1/terminal/sessions", headers=csrf(c))
        assert (r.status_code, r.json()["reason"]) == (401, "step_up_required")
        assert r.json()["details"][0]["step_up"]["op"] == "terminal.sessions.create"
        r = stepped(c, "POST", "/v1/terminal/sessions")
        assert r.status_code == 201, r.text
        assert r.json()["path"] == "/v1/terminal/ws" and r.headers["cache-control"] == "no-store"
        ticket = [x for x in lines(c) if x["event"] == "terminal.ticket"]
        assert len(ticket) == 1 and ticket[0]["principal"]["role"] == "owner" and ticket[0]["data"]["via"]
        assert r.json()["ticket"] not in json.dumps(lines(c))


# ---- the WebSocket ---------------------------------------------------------------------------------------------
def test_the_ticket_opens_one_shell_once_and_keystrokes_and_sizes_reach_it(term):
    broker = term.app.state.terminal
    t = broker.mint(OWNER_WHO)["ticket"]
    with term.websocket_connect(f"/v1/terminal/ws?ticket={t}&cols=132&rows=40") as ws:
        assert ws.receive_bytes() == b"admin@box:~$ "
        ws.send_bytes(b"ls -la\r")
        ws.send_text(json.dumps({"type": "resize", "cols": 0, "rows": 9999}))
        ws.send_bytes(b"exit\r")
        shell, cols, rows = broker.connector.opened[0]
        assert eventually(lambda: shell.got == [b"ls -la\r", b"exit\r"])
    assert (cols, rows) == (132, 40) and shell.sizes == [(20, 200)]
    assert eventually(lambda: shell.closed)
    assert refused(term, f"/v1/terminal/ws?ticket={t}") == 1008  # spent
    assert len(broker.connector.opened) == 1


def test_missing_expired_and_cross_site_tickets_are_refused(term):
    broker = term.app.state.terminal
    assert refused(term, "/v1/terminal/ws") == 1008
    assert refused(term, "/v1/terminal/ws?ticket=nope") == 1008
    t = broker.mint(OWNER_WHO)["ticket"]
    term.app.state.gateway.clock.advance(61)
    assert refused(term, f"/v1/terminal/ws?ticket={t}") == 1008
    t = broker.mint(OWNER_WHO)["ticket"]
    assert refused(term, f"/v1/terminal/ws?ticket={t}", headers={"origin": "https://evil.example"}) == 1008
    assert broker.connector.opened == []


def test_start_and_end_are_audited_without_what_was_typed_or_shown(term):
    broker = term.app.state.terminal
    with term.websocket_connect(f"/v1/terminal/ws?ticket={broker.mint(OWNER_WHO)['ticket']}") as ws:
        ws.receive_bytes()
        ws.send_bytes(b"echo hunter2\r")
        assert eventually(lambda: broker.connector.opened[0][0].got)
    assert eventually(lambda: len([x for x in lines(term) if x["event"] == "terminal.session.closed"]) == 1)
    opened, closed = [x for x in lines(term) if x["event"].startswith("terminal.session.")]
    assert opened["event"] == "terminal.session.opened" and opened["principal"] == OWNER_WHO
    assert opened["data"]["user"] == "admin" and opened["data"]["session"] == closed["data"]["session"]
    assert closed["data"]["reason"] == "closed" and closed["data"]["bytes_in"] == len(b"echo hunter2\r")
    assert closed["data"]["bytes_out"] == len(b"admin@box:~$ ")
    assert "hunter2" not in json.dumps(lines(term)) and "admin@box" not in json.dumps(lines(term))
    assert broker.open_sessions == 0


def test_an_idle_session_is_closed_and_says_why(term):
    broker = term.app.state.terminal
    broker.idle_timeout_s = 0.3
    with term.websocket_connect(f"/v1/terminal/ws?ticket={broker.mint(OWNER_WHO)['ticket']}") as ws:
        ws.receive_bytes()
        with pytest.raises(WebSocketDisconnect) as e:
            ws.receive_bytes()
        assert e.value.code == CLOSE_IDLE
    assert eventually(lambda: [x["data"]["reason"] for x in lines(term) if x["event"] == "terminal.session.closed"] == ["idle_timeout"])
    assert eventually(lambda: broker.connector.opened[0][0].closed)


def test_anything_but_keystrokes_and_resize_ends_the_session(term):
    broker = term.app.state.terminal
    with term.websocket_connect(f"/v1/terminal/ws?ticket={broker.mint(OWNER_WHO)['ticket']}") as ws:
        ws.receive_bytes()
        ws.send_text(json.dumps({"type": "run", "command": "reboot"}))
        with pytest.raises(WebSocketDisconnect) as e:
            ws.receive_bytes()
        assert e.value.code == 1008
    assert eventually(lambda: [x["data"]["reason"] for x in lines(term) if x["event"] == "terminal.session.closed"] == ["refused"])


def test_no_audit_line_means_no_shell_and_capacity_is_enforced(term):
    broker = term.app.state.terminal

    def broken(*_):
        raise OSError("disk full")
    broker.audit = broken
    assert refused(term, f"/v1/terminal/ws?ticket={broker.mint(OWNER_WHO)['ticket']}") == 1011
    assert eventually(lambda: broker.connector.opened[0][0].closed) and broker.open_sessions == 0
    broker.open_sessions = broker.settings.max_sessions
    assert refused(term, f"/v1/terminal/ws?ticket={broker.mint(OWNER_WHO)['ticket']}") == 1013
    r = term.post("/v1/terminal/sessions", headers=OWNER)
    assert (r.status_code, r.json()["reason"]) == (409, "too_many_sessions")


def test_a_box_service_that_fails_is_a_plain_close(term):
    class Broken:
        async def open(self, cols, rows):
            raise ConnectionRefusedError("no socket")
    term.app.state.terminal.connector = Broken()
    assert refused(term, f"/v1/terminal/ws?ticket={term.app.state.terminal.mint(OWNER_WHO)['ticket']}") == 1011
    assert lines(term) == []


# ---- the frames sent to the box ---------------------------------------------------------------------------------
def test_the_socket_connector_sends_the_size_first_then_input_in_bounded_frames():
    folder = tempfile.mkdtemp(prefix="om-term-", dir="/tmp")  # a unix socket path must stay short
    path = Path(folder) / "t.sock"
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(str(path))
    srv.listen(1)
    got = bytearray()

    def box():
        conn, _ = srv.accept()
        conn.sendall(b"welcome")
        while chunk := conn.recv(65536):
            got.extend(chunk)
        conn.close()
    t = threading.Thread(target=box, daemon=True)
    t.start()

    async def session():
        up = await SocketConnector(path).open(100, 30)
        assert await up.recv() == b"welcome"
        await up.send(b"x" * (MAX_FRAME + 10))
        await up.resize(90, 20)
        await up.close()
    asyncio.run(session())
    t.join(5)
    srv.close()
    shutil.rmtree(folder, ignore_errors=True)
    frames, buf = [], bytes(got)
    while buf:
        kind, n = struct.unpack(">BH", buf[:3])
        frames.append((kind, buf[3:3 + n]))
        buf = buf[3 + n:]
    assert frames[0] == (1, struct.pack(">HH", 100, 30))
    assert frames[1] == (0, b"x" * MAX_FRAME) and frames[2] == (0, b"x" * 10)
    assert frames[3] == (1, struct.pack(">HH", 90, 20)) and len(frames) == 4


def test_settings_refuse_unsafe_values():
    TerminalSettings().validate()
    for bad in ({"user": "root; rm"}, {"idle_timeout_s": 0}, {"max_sessions": 99}):
        with pytest.raises(ValueError):
            TerminalSettings(**bad).validate()
