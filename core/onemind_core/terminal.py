# SPDX-License-Identifier: Apache-2.0
"""The dashboard Terminal: a login shell on the box, in the owner's browser (worklist #35).

The browser (xterm.js) opens `GET /v1/terminal/ws?ticket=...&cols=..&rows=..` as a WebSocket. The ticket is the one
`POST /v1/terminal/sessions` gave an owner (routers/terminal.py): one minute, single use. To mint one the caller must
be an owner (never an agent, an app or the automation engine), signed in with a browser session (an API token never
opens a shell), and have passed a fresh step-up (L1: a password and authenticator code, or a passkey, D-028).

The broker then pumps bytes between the browser and the box's terminal socket (onemind-terminal.socket), where
`onemindd terminal` runs `/bin/login -f admin` on a fresh pty (internal/boxterm). The gateway never runs a shell
itself: it is unprivileged and sandboxed; the box's own login tooling makes the session.

Rules, each with a test (core/tests/test_terminal.py):
- a ticket works once, inside its minute; anything else closes with 1008, and a page of another site cannot use one;
- the start and the end of every session are in the audit log (who, how long, bytes each way, why it ended), never
  what was typed or shown: a password typed into the shell must not sit in an append-only log;
- no audit line, no shell (fail closed);
- a session nobody types into for `idle_timeout_s` closes with 4003, and every session closes after `max_session_s`
  (4004); at most `max_sessions` run at once.

Browser to gateway: binary frames are keystrokes; a text frame is JSON `{"type": "resize", "cols": n, "rows": n}`.
Gateway to browser: binary frames of terminal output.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import re
import secrets
import stat
import struct
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Protocol
from urllib.parse import parse_qs, urlsplit

from starlette.types import ASGIApp, Receive, Scope, Send
from starlette.websockets import WebSocket, WebSocketState

from .sections import config_section

WS_PATH = "/v1/terminal/ws"
TICKET_TTL_S = 60
CLOSE_IDLE = 4003
CLOSE_MAX = 4004
FRAME_INPUT, FRAME_SIZE = 0, 1
MAX_FRAME = 4096           # the box side refuses a bigger input frame (internal/boxterm)
MAX_CLIENT_MESSAGE = 65536  # one paste; split into frames on the way to the box
USER_RE = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
UNAVAILABLE = ("terminal_unavailable",
               "This gateway has no box terminal service (onemind-terminal.socket), so it cannot open a shell. It is "
               "part of the OneMind image; on a development gateway, use your own terminal or SSH.")
CLI_HINT = ("The onemind CLI is installed in this shell. Sign it in once with: "
            "onemind login --hub http://127.0.0.1:8080 --username <your user name>")
MACHINES_NOTE = ("Joined machines have their own way in: a VM's screen is under Machines (Open console), and a joined "
                 "Linux machine is reachable with ssh from this shell over the mesh.")


@config_section("terminal")
@dataclass(frozen=True)
class TerminalSettings:
    socket: Path = Path("/run/onemind/terminal.sock")   # ONEMIND_TERMINAL_SOCKET
    idle_timeout_s: float = 900.0                       # ONEMIND_TERMINAL_IDLE_TIMEOUT_S (15 minutes)
    max_session_s: float = 28800.0                      # ONEMIND_TERMINAL_MAX_SESSION_S (8 hours)
    max_sessions: int = 4                               # ONEMIND_TERMINAL_MAX_SESSIONS (the socket's MaxConnections)
    user: str = "admin"                                 # ONEMIND_TERMINAL_USER: shown only; the unit fixes the account

    def validate(self) -> None:
        if not self.socket.is_absolute():
            raise ValueError("ONEMIND_TERMINAL_SOCKET must be an absolute path")
        if not 0 < self.idle_timeout_s <= 86400 or not 0 < self.max_session_s <= 86400:
            raise ValueError("ONEMIND_TERMINAL_IDLE_TIMEOUT_S and _MAX_SESSION_S must be between 0 and 86400")
        if not 1 <= self.max_sessions <= 16:
            raise ValueError("ONEMIND_TERMINAL_MAX_SESSIONS must be between 1 and 16")
        if not USER_RE.match(self.user):
            raise ValueError("ONEMIND_TERMINAL_USER must be a plain login name")


class Upstream(Protocol):
    async def recv(self) -> bytes | None: ...  # None when the shell ended

    async def send(self, data: bytes) -> None: ...

    async def resize(self, cols: int, rows: int) -> None: ...

    async def close(self) -> None: ...


class Connector(Protocol):
    async def open(self, cols: int, rows: int) -> Upstream: ...


def clamp_size(cols: object, rows: object) -> tuple[int, int]:
    def num(v: object, lo: int, hi: int, default: int) -> int:
        try:
            n = int(str(v))
        except (TypeError, ValueError):
            return default
        return max(lo, min(n, hi))
    return num(cols, 20, 500, 80), num(rows, 5, 200, 24)


def frame(kind: int, payload: bytes) -> bytes:
    return struct.pack(">BH", kind, len(payload)) + payload


def size_frame(cols: int, rows: int) -> bytes:
    return frame(FRAME_SIZE, struct.pack(">HH", cols, rows))


class SocketUpstream:
    """The real shell: one connection to onemind-terminal.socket, speaking internal/boxterm's frames."""

    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        self.reader, self.writer = reader, writer

    async def recv(self) -> bytes | None:
        data = await self.reader.read(65536)
        return data or None

    async def send(self, data: bytes) -> None:
        for i in range(0, len(data), MAX_FRAME):
            self.writer.write(frame(FRAME_INPUT, data[i:i + MAX_FRAME]))
        await self.writer.drain()

    async def resize(self, cols: int, rows: int) -> None:
        self.writer.write(size_frame(cols, rows))
        await self.writer.drain()

    async def close(self) -> None:
        self.writer.close()
        with contextlib.suppress(Exception):
            await self.writer.wait_closed()


class SocketConnector:
    def __init__(self, path: Path, timeout_s: float = 10.0):
        self.path, self.timeout_s = path, timeout_s

    async def open(self, cols: int, rows: int) -> Upstream:
        reader, writer = await asyncio.wait_for(asyncio.open_unix_connection(str(self.path)), self.timeout_s)
        up = SocketUpstream(reader, writer)
        try:
            await up.resize(cols, rows)  # the first frame starts the shell at the browser's size
        except BaseException:
            await up.close()
            raise
        return up


def socket_ready(path: Path) -> bool:
    try:
        return stat.S_ISSOCK(path.stat().st_mode)
    except OSError:
        return False


class TerminalBroker:
    def __init__(self, settings: TerminalSettings, audit: Callable[[str, dict | None, dict], None],
                 clock: Callable[[], datetime], connector: Connector | None = None,
                 ready: Callable[[], bool] | None = None):
        self.settings, self.audit, self.clock = settings, audit, clock
        self.connector: Connector = connector or SocketConnector(settings.socket)
        self.ready = ready or (lambda: socket_ready(settings.socket))
        self.idle_timeout_s, self.max_session_s = settings.idle_timeout_s, settings.max_session_s
        self._tickets: dict[str, tuple[datetime, dict]] = {}  # sha256(ticket) -> (expires_at, who minted it)
        self._lock = threading.Lock()
        self.open_sessions = 0

    # ---- status and tickets ----------------------------------------------------------------------
    def status(self) -> dict:
        ok = self.ready()
        reason, message = (None, None) if ok else UNAVAILABLE
        return {"available": ok, "reason": reason, "message": message, "user": self.settings.user,
                "idle_timeout_s": int(self.idle_timeout_s), "max_session_s": int(self.max_session_s),
                "open_sessions": self.open_sessions, "max_sessions": self.settings.max_sessions,
                "targets": [{"id": "box", "name": "This box", "available": ok}],
                "machines_note": MACHINES_NOTE, "cli_hint": CLI_HINT}

    def at_capacity(self) -> bool:
        return self.open_sessions >= self.settings.max_sessions

    def mint(self, who: dict) -> dict:
        ticket = secrets.token_urlsafe(32)
        expires = self.clock() + timedelta(seconds=TICKET_TTL_S)
        with self._lock:
            now = self.clock()
            self._tickets = {h: v for h, v in self._tickets.items() if v[0] > now}
            self._tickets[hashlib.sha256(ticket.encode()).hexdigest()] = (expires, who)
        return {"ticket": ticket, "expires_at": expires.isoformat().replace("+00:00", "Z"), "path": WS_PATH,
                "idle_timeout_s": int(self.idle_timeout_s)}

    def redeem(self, ticket: str) -> dict | None:
        with self._lock:
            entry = self._tickets.pop(hashlib.sha256(ticket.encode()).hexdigest(), None)
        if entry is None or entry[0] <= self.clock():
            return None
        return entry[1]

    # ---- the WebSocket ---------------------------------------------------------------------------
    async def handle(self, scope: Scope, receive: Receive, send: Send) -> None:
        ws = WebSocket(scope, receive, send)
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        query = parse_qs(scope.get("query_string", b"").decode("latin-1"))
        origin = headers.get("origin")
        if origin is not None and urlsplit(origin).netloc.lower() != headers.get("host", "").lower():
            return await ws.close(1008)  # a page of another site cannot borrow the owner's ticket
        who = self.redeem((query.get("ticket") or [""])[0])
        if who is None:
            return await ws.close(1008)
        if self.at_capacity():
            return await ws.close(1013, "Too many terminal sessions are open.")
        cols, rows = clamp_size((query.get("cols") or ["80"])[0], (query.get("rows") or ["24"])[0])
        try:
            shell = await self.connector.open(cols, rows)
        except Exception:
            return await ws.close(1011, "The box terminal service is not available right now.")
        sid = "term_" + uuid.uuid4().hex[:16]
        client = scope.get("client") or ("", 0)
        try:
            self.audit("terminal.session.opened", who, {"session": sid, "user": self.settings.user,
                                                        "client": client[0], "cols": cols, "rows": rows})
        except Exception:
            await shell.close()  # fail closed: no record, no shell
            return await ws.close(1011, "The audit log cannot be written, so no shell is opened.")
        self.open_sessions += 1
        started = time.monotonic()
        counts = {"in": 0, "out": 0}
        try:
            await ws.accept()
            await self._pump(ws, shell, counts)
        finally:
            # No await before the audit line that a cancelled handler could skip.
            self.open_sessions -= 1
            with contextlib.suppress(Exception):
                self.audit("terminal.session.closed", who, {
                    "session": sid, "reason": counts.get("reason", "closed"), "seconds": int(time.monotonic() - started),
                    "bytes_in": counts["in"], "bytes_out": counts["out"]})
            await shell.close()

    async def _pump(self, ws: WebSocket, shell: Upstream, counts: dict) -> None:
        last_input = [time.monotonic()]
        ended: asyncio.Future[str] = asyncio.get_running_loop().create_future()

        def end(why: str) -> None:
            if not ended.done():
                counts.setdefault("reason", why)  # read by handle() even when the server cancels it after this
                ended.set_result(why)

        async def to_client() -> None:
            while (chunk := await shell.recv()) is not None:
                counts["out"] += len(chunk)
                await ws.send_bytes(chunk)
            end("shell_exited")

        async def from_client() -> None:
            while True:
                msg = await ws.receive()
                if msg["type"] == "websocket.disconnect":
                    return end("closed")
                data, text = msg.get("bytes"), msg.get("text")
                if data is not None:
                    if len(data) > MAX_CLIENT_MESSAGE:
                        return end("refused")
                    last_input[0] = time.monotonic()
                    counts["in"] += len(data)
                    await shell.send(data)
                elif text is not None:
                    try:
                        doc = json.loads(text)
                    except ValueError:
                        return end("refused")
                    if not isinstance(doc, dict) or doc.get("type") != "resize":
                        return end("refused")  # nothing else is understood: fail closed
                    await shell.resize(*clamp_size(doc.get("cols"), doc.get("rows")))

        async def watchdog() -> None:
            started = time.monotonic()
            while True:
                now = time.monotonic()
                idle_left = last_input[0] + self.idle_timeout_s - now
                max_left = started + self.max_session_s - now
                if max_left <= 0:
                    return end("max_duration")
                if idle_left <= 0:
                    return end("idle_timeout")
                await asyncio.sleep(min(idle_left, max_left, 30.0))

        tasks = [asyncio.create_task(c) for c in (to_client(), from_client(), watchdog())]
        for t in tasks:
            t.add_done_callback(lambda t: t.cancelled() or t.exception() is None or end("error"))
        try:
            why = await ended
        finally:
            for t in tasks:
                t.cancel()
        if ws.application_state == WebSocketState.CONNECTED:
            code = {"idle_timeout": CLOSE_IDLE, "max_duration": CLOSE_MAX, "refused": 1008}.get(why, 1000)
            text = {"idle_timeout": "Closed after a quiet spell. Open a new session to carry on.",
                    "max_duration": "Sessions end after a few hours. Open a new one to carry on.",
                    "shell_exited": "The shell ended."}.get(why, "")
            with contextlib.suppress(Exception):
                await ws.close(code, text)


class TerminalMiddleware:
    """ASGI middleware: the terminal WebSocket goes to the broker, everything else to the gateway app.

    A middleware, not a route, like the machine console (machines/console.py): the ticket is the credential (a browser
    cannot set headers on a WebSocket), and only an owner with a fresh step-up can mint one (routers/terminal.py)."""

    def __init__(self, app: ASGIApp, broker: TerminalBroker):
        self.app, self.broker = app, broker

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "websocket" and scope.get("path") == WS_PATH:
            return await self.broker.handle(scope, receive, send)
        await self.app(scope, receive, send)
