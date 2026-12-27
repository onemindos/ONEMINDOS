# SPDX-License-Identifier: Apache-2.0
"""Which local account opened a loopback connection to the gateway (the box's own screen, kiosk).

The kiosk browser (onemind-kiosk.service) and the PC desktop session run as the account `onemind-kiosk`. When a
request reaches the gateway over loopback TCP, the kernel's socket table (/proc/net/tcp and tcp6, in the same
network namespace) lists the other end of that connection with the account that owns it. Looking it up tells the
gateway that the caller is a program of the person at the box's own screen, not just "something on loopback" (an
app's host-network pod, a script over SSH, a reverse proxy forwarding the LAN). Linux's own interface for this; the
alternative (a Unix socket with SO_PEERCRED) would need the browser to speak HTTP over a Unix socket, which
Chromium cannot.

The table rows are `sl local rem st ... uid ...`; addresses are hex of the raw 32-bit words in the machine's byte
order, the port is big-endian hex. The caller's own row is the one whose local end is the client address and whose
remote end is the gateway's address.
"""

from __future__ import annotations

import ipaddress
import os
import pwd
import sys
from pathlib import Path

PROC_NET = Path("/proc/net")
ESTABLISHED = "01"
# The account the box's own screen runs as (os/rootfs/layers/onemind/usr/lib/sysusers.d/onemind-kiosk.conf).
SCREEN_USER_ENV = "ONEMIND_KIOSK_SCREEN_USER"
DEFAULT_SCREEN_USER = "onemind-kiosk"
# A request that names another client was forwarded by something on the box: never the screen itself.
PROXY_HEADERS = ("forwarded", "x-forwarded-for", "x-forwarded-host", "x-real-ip", "x-onemind-path")
# A browser adds these to what a web page asks for (Fetch standard, Fetch Metadata); a plain program does not.
BROWSER_HEADERS = ("origin", "sec-fetch-site")
LOOPBACK_NAMES = ("127.0.0.1", "localhost", "::1")
_SCOPE_KEY = "onemind.box_screen"


def _decode(hexaddr: str) -> tuple[ipaddress.IPv4Address | ipaddress.IPv6Address, int] | None:
    try:
        host, port = hexaddr.split(":")
        raw = bytes.fromhex(host)
        if len(raw) not in (4, 16):
            return None
        # Each 32-bit word is stored in host byte order; turn every word around on a little-endian machine.
        if sys.byteorder == "little":
            raw = b"".join(raw[i:i + 4][::-1] for i in range(0, len(raw), 4))
        addr = ipaddress.ip_address(raw)
        return _plain(addr), int(port, 16)
    except ValueError:
        return None


def _plain(addr):
    """An IPv4-mapped IPv6 address (::ffff:127.0.0.1) as the IPv4 address it stands for."""
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        return addr.ipv4_mapped
    return addr


def peer_uid(client: tuple[str, int], server: tuple[str, int], proc_net: Path = PROC_NET) -> int | None:
    """The uid of the process side of `client` connected to `server`, or None when the table has no such row
    (not a loopback connection, already closed, or not in this network namespace)."""
    try:
        want_c = (_plain(ipaddress.ip_address(client[0])), int(client[1]))
        want_s = (_plain(ipaddress.ip_address(server[0])), int(server[1]))
    except (ValueError, TypeError):
        return None
    for name in ("tcp", "tcp6"):
        try:
            lines = (proc_net / name).read_text().splitlines()[1:]
        except OSError:
            continue
        for line in lines:
            f = line.split()
            if len(f) < 8 or f[3] != ESTABLISHED:
                continue
            if _decode(f[1]) == want_c and _decode(f[2]) == want_s:
                try:
                    return int(f[7])
                except ValueError:
                    return None
    return None


def screen_uid() -> int | None:
    """The uid of the box screen's account, or None on an install without one (compose, cloud)."""
    try:
        return pwd.getpwnam(os.environ.get(SCREEN_USER_ENV, DEFAULT_SCREEN_USER)).pw_uid
    except KeyError:
        return None


def _loopback(host: str | None) -> bool:
    try:
        return ipaddress.ip_address((host or "").split("%", 1)[0]).is_loopback
    except ValueError:
        return False


def from_box_screen(request) -> bool:
    """True only for a request straight over loopback (both ends, no forwarding headers) from a process of the
    box screen's account. Looked up once per request."""
    scope = request.scope
    if _SCOPE_KEY in scope:
        return scope[_SCOPE_KEY]
    client, server = scope.get("client"), scope.get("server")
    ok = False
    if (client and server and _loopback(client[0]) and _loopback(server[0])
            and not any(h in request.headers for h in PROXY_HEADERS)):
        uid = screen_uid()
        ok = uid is not None and peer_uid((client[0], client[1]), (server[0], server[1])) == uid
    scope[_SCOPE_KEY] = ok
    return ok


def from_box_screen_program(request) -> bool:
    """from_box_screen, and not a web page: only OneMind's own programs on the box's screen (the brightness keys, WO-71; the
    sign-in screen, WO-72). The browser on that screen runs as the same account, so the socket's owner alone does not
    tell the two apart. A browser marks what a page asks for with Origin or Sec-Fetch-Site, and OneMind's programs send
    neither. A page whose own name was pointed at 127.0.0.1 (DNS rebinding) sends neither as well, but its Host is that
    name. The limit of this check: any other program running as the screen's account can leave the headers out too. The
    account is the boundary, the headers only keep web pages out."""
    if any(h in request.headers for h in BROWSER_HEADERS) or request.url.hostname not in LOOPBACK_NAMES:
        return False
    return from_box_screen(request)


def encode(addr: str, port: int) -> str:
    """The table's spelling of addr:port (the tests write synthetic tables with it)."""
    ip = ipaddress.ip_address(addr)
    raw = ip.packed
    if sys.byteorder == "little":
        raw = b"".join(raw[i:i + 4][::-1] for i in range(0, len(raw), 4))
    return f"{raw.hex().upper()}:{port:04X}"


__all__ = ["from_box_screen", "from_box_screen_program", "peer_uid", "screen_uid", "encode", "PROC_NET"]
