# SPDX-License-Identifier: Apache-2.0
"""The box's own programs, asked for from OneMind's page on the box's own screen (WO-75).

A PC box draws a desktop: OneMind's page in one window, and three programs of the box itself: the browser, the
terminal and the file manager. The gateway cannot start them and must not be able to: it has no access to the screen.
So it only leaves a note, and the desktop session, which runs as another account, decides:

    gateway                                     desktop session (os/.../usr/lib/onemind/onemind-desktop)
    display/program-request   ---------------->  `program-request`: checks owner, age, number, name; opens it
    session/program-answer    <----------------  "<number> opened|front|failed"
    session/programs          <----------------  `offer-programs`: the programs this screen can open now

The note is `<name> TAB <unix seconds> TAB <number used once>`. It is its own file: an app an owner approved
(`desktop.app.launch`) still opens only through the root-owned file it always used. The name is one of three fixed
words and is only ever compared, never put into a command, on either side.

Both files of the session are read as text from a stranger: a plain file of the screen's own account, small, and only
the exact words above count.
"""

from __future__ import annotations

import os
import secrets
import stat
import threading
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Literal, get_args
from urllib.parse import urlsplit

from . import screenpeer
from .hostnet import NetworkView

ProgramName = Literal["browser", "terminal", "files"]
PROGRAMS: tuple[str, ...] = get_args(ProgramName)
NetworkWord = Literal["wired", "wifi", "offline"]

REQUEST = "program-request"    # in the display folder: written here, read by the session
OFFERED = "programs"           # in the session's folder: written there, read here
ANSWER = "program-answer"
MAX_FILE = 256
WAIT_S = 4.5                   # the page tells the person within five seconds
TURN_S = 1.0                   # how long a second request waits for the first
AGAIN_S = 1.0                  # an unanswered note is written again: systemd misses a change while its service runs
POLL_S = 0.05
LOCAL_NAMES = ("localhost", "127.0.0.1", "::1")


def own_page(request) -> bool:
    """The box's own screen asks, and OneMind's own page there, not another web page.

    The box's everyday browser runs as the same account as OneMind's window, so a web page in it reaches the gateway
    from "the box's own screen" too. The browser itself tells them apart: Sec-Fetch-Site and Origin name the asking
    page, and a page cannot change them. The Host must be the box's own local name, so a web site whose name was
    pointed at 127.0.0.1 (DNS rebinding) is not taken for OneMind."""
    if not screenpeer.from_box_screen(request):
        return False
    headers = request.headers
    host = headers.get("host") or ""
    try:
        if (urlsplit(f"//{host}").hostname or "") not in LOCAL_NAMES:
            return False
    except ValueError:
        return False
    if headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
        return False
    origin = headers.get("origin")
    return origin is None or origin.lower() == f"{request.url.scheme}://{host}".lower()


def _session_text(path: Path) -> str:
    """A small plain file of the screen's own account, or "" for anything else (a link, a pipe, another owner)."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except OSError:
        return ""
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != screenpeer.screen_uid() or st.st_size > MAX_FILE:
            return ""
        return os.read(fd, MAX_FILE).decode("ascii")
    except (OSError, UnicodeDecodeError):
        return ""
    finally:
        os.close(fd)


class Programs:
    """The gateway's end: what the screen offers, and one request at a time."""

    def __init__(self, display_dir: Path, session_dir: Path, clock: Callable[[], datetime]):
        self.display_dir, self.session_dir, self.clock = Path(display_dir), Path(session_dir), clock
        self._turn = threading.Lock()

    def offered(self) -> list[str]:
        said = _session_text(self.session_dir / OFFERED).split()
        return [name for name in PROGRAMS if name in said]

    def _write(self, line: str) -> None:
        self.display_dir.mkdir(parents=True, exist_ok=True)
        tmp = self.display_dir / f".{REQUEST}.tmp"
        tmp.write_text(line, encoding="ascii")
        os.chmod(tmp, 0o644)  # the gateway's umask is 0027 and the session is another account (issue #2384)
        os.replace(tmp, self.display_dir / REQUEST)

    def _answer(self, number: str) -> str | None:
        said = _session_text(self.session_dir / ANSWER).split()
        return said[1] if len(said) == 2 and said[0] == number and said[1] in ("opened", "front", "failed") else None

    def open(self, name: str) -> str:
        """`opened`, `front` (it was open and came forward), `failed`, or `busy` (another one is being opened)."""
        if name not in PROGRAMS:
            raise ValueError("not one of the box's own programs")
        end = time.monotonic() + WAIT_S
        if not self._turn.acquire(timeout=TURN_S):
            return "busy"
        try:
            number = str(secrets.randbelow(10**18) + 10**18)
            line = f"{name}\t{int(self.clock().timestamp())}\t{number}\n"
            write_at = 0.0
            while (now := time.monotonic()) < end:
                if now >= write_at:
                    self._write(line)
                    write_at = now + AGAIN_S
                if (said := self._answer(number)) is not None:
                    return said
                time.sleep(POLL_S)
            (self.display_dir / REQUEST).unlink(missing_ok=True)  # the person is told it did not open: it must not open later
            return "failed"
        except OSError:
            return "failed"
        finally:
            self._turn.release()


def network_word(view: NetworkView) -> NetworkWord | None:
    """How this box is connected, in one word; None when the box could not say. A cable wins over Wi-Fi, as it does in
    NetworkManager's own order. A bridge that carries the default route stands for the cable in it."""
    if not view.available:
        return None
    routed = {g.interface for g in view.gateways}
    up = [i for i in view.interfaces if i.state == "up"]
    ports = [i for i in up if i.kind == "ethernet"]
    if (any(i.name in routed or _has_address(i.addresses) for i in ports)
            or (ports and any(i.kind == "bridge" and i.name in routed for i in up))):
        return "wired"
    return "wifi" if any(i.kind == "wifi" and (i.name in routed or _has_address(i.addresses)) for i in up) else "offline"


def _has_address(addresses: list[str]) -> bool:
    """An address of a network, not the one a cable without a network gives itself (link-local)."""
    return any(not a.lower().startswith(("169.254.", "fe80:")) for a in addresses)


def battery(node: dict | None) -> tuple[int, bool] | None:
    """(percent, charging) from this box's own report, or None: no battery, or no fresh report."""
    if not node or node.get("status") != "online":
        return None
    power = (node.get("capabilities") or {}).get("power") or {}
    percent, source = power.get("battery_pct"), power.get("source")
    if not isinstance(percent, int) or isinstance(percent, bool) or not 0 <= percent <= 100 or source is None:
        return None
    return percent, source in ("mains", "usb")
