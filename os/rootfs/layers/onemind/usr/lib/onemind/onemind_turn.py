# SPDX-License-Identifier: Apache-2.0
"""The Calls relay's coturn config (F4 Calls; docs/learning/lane-f-calls-relay.md; QEMU F72-F73).

Debian's coturn package gives /usr/bin/turnserver. Debian's own coturn.service is masked in the image: it reads
/etc/turnserver.conf, and /etc is read-only and the same on every box, so the per-box secret could only live there by
shipping it in the image. onemind-turn.service runs `onemind-turn-config render` as root before turnserver starts:
it reads the box's shared secret (made by first boot, /data/onemind/etc/turn.secret, 0600 onemind) and the box's LAN
address, and writes /run/onemind-turn/turnserver.conf (tmpfs, readable only by the relay's own user).

Why the peer rules are this narrow (no open relay): a OneMind call is relay-only on both ends (the gateway refuses
any SDP whose candidates are not `typ relay`), so the only peer a client ever needs is the other client's relayed
address, which is always this box's own relay address. Everything else is denied: the whole IPv4 and IPv6 space,
loopback (coturn's default) and multicast. A signed-in person therefore cannot use the relay to reach a LAN device,
the box's own loopback services or the internet. The founder's sovereignty rules would allow the box's LAN as a
peer range; Calls does not need it, so it is not allowed (founder decision taken as "safest", stated in the PR).

Port: 3479, UDP and TCP. 3478/udp is already Headscale's embedded STUN on the hub (and the router forward the mesh
asks for, reach.py), and coturn cannot share a port with it. The gateway hands out turn: URLs with this port.

  onemind-turn-config render     write the config (onemind-turn.service ExecStartPre)
  onemind-turn-config changed    exit 0 when the box's LAN address is no longer the rendered relay address
                                 (the NetworkManager dispatcher hook then restarts the relay)
"""
from __future__ import annotations

import ipaddress
import os
import re
import socket
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import onemind_firstboot as firstboot  # noqa: E402  (lan_addr: the box's LAN IPv4, the same rule first boot uses)

SECRET_FILE = "/data/onemind/etc/turn.secret"
CONF_FILE = "/run/onemind-turn/turnserver.conf"
PORT = 3479
MIN_PORT, MAX_PORT = 49160, 49259     # 100 relay ports: 16 calls x 2 people x (UDP + TCP URL) = 64, with room to spare
TOTAL_QUOTA = 64                      # all allocations on the box at once
USER_QUOTA = 4                        # per username: one call side's UDP and TCP allocation, plus a retry
SECRET_RE = re.compile(r"[0-9a-f]{64}")
REALM_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?")


class RelayError(RuntimeError):
    pass


def read_secret(path: str = SECRET_FILE) -> str:
    try:
        with open(path, encoding="ascii") as f:
            secret = f.read(256).strip()
    except (OSError, UnicodeError) as exc:
        raise RelayError(f"no Calls relay secret at {path} ({exc.__class__.__name__}); first boot makes it") from None
    if not SECRET_RE.fullmatch(secret):
        raise RelayError(f"the Calls relay secret at {path} is not 64 lowercase hex characters")
    return secret


def realm_for(hostname: str) -> str:
    """The TURN realm is the box's name (its host name's first label). Clients learn it from the 401 answer; the
    gateway's credentials do not depend on it, so a rename only changes what the next start writes."""
    label = (hostname or "").split(".")[0]
    return label if REALM_RE.fullmatch(label) else "onemind"


def relay_addr(found: str | None) -> str:
    try:
        addr = ipaddress.IPv4Address(found or "")
    except ValueError:
        raise RelayError("the box has no LAN IPv4 address yet; the relay starts again when it has one") from None
    if addr.is_loopback or addr.is_unspecified or addr.is_multicast or addr.is_link_local or addr in firstboot.MESH_V4:
        raise RelayError(f"{addr} is not a LAN address the relay can use")
    return str(addr)


def render(secret: str, realm: str, relay: str) -> str:
    if not SECRET_RE.fullmatch(secret):
        raise RelayError("bad secret")
    if not REALM_RE.fullmatch(realm):
        raise RelayError("bad realm")
    relay = relay_addr(relay)
    return f"""# Written by onemind-turn-config at each start of onemind-turn.service (onemind_turn.py). Do not edit.
# Listening: every IPv4 address of the box; the host firewall's "turn" chain admits LAN and mesh sources only.
listening-ip=0.0.0.0
listening-port={PORT}
relay-ip={relay}
min-port={MIN_PORT}
max-port={MAX_PORT}
realm={realm}
server-name={realm}
# Time-limited credentials (the "TURN REST API"): username "<expiry>:<call>:<side>", password
# base64(HMAC-SHA1(secret, username)). The gateway makes them for signed-in people in a call (/v1/calls).
use-auth-secret
static-auth-secret={secret}
fingerprint
stale-nonce=600
user-quota={USER_QUOTA}
total-quota={TOTAL_QUOTA}
# No open relay: a peer may only be this box's own relay address (both call ends are relay-only).
no-multicast-peers
denied-peer-ip=0.0.0.0-255.255.255.255
denied-peer-ip=::-ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff
allowed-peer-ip={relay}
# Only what Calls uses: UDP relays over plain UDP/TCP (media is DTLS-SRTP end to end). No TLS/DTLS listener,
# no TCP relays, no STUN-only answers, no telnet CLI, no RFC 5780 second port, no software name in answers.
no-tls
no-dtls
no-tcp-relay
no-stun
no-cli
no-rfc5780
no-software-attribute
# Files: only the unit's runtime directory; logs go to the journal.
pidfile=/run/onemind-turn/turnserver.pid
userdb=/run/onemind-turn/turndb
log-file=stdout
simple-log
"""


def rendered_relay(path: str | None = None) -> str | None:
    try:
        with open(path or CONF_FILE, encoding="ascii") as f:
            for line in f:
                if line.startswith("relay-ip="):
                    return line.partition("=")[2].strip()
    except OSError:
        return None
    return None


def write_conf(text: str, path: str = CONF_FILE) -> None:
    """Into the unit's RuntimeDirectory (tmpfs), owned like the directory (the relay's DynamicUser), mode 0600."""
    d = os.path.dirname(path)
    st = os.stat(d)
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    try:
        os.write(fd, text.encode("ascii"))
        os.fchown(fd, st.st_uid, st.st_gid)
    finally:
        os.close(fd)
    os.replace(tmp, path)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    cmd = args[0] if args else ""
    if cmd == "render":
        try:
            text = render(read_secret(), realm_for(socket.gethostname()), relay_addr(firstboot.lan_addr()))
        except RelayError as exc:
            print(f"onemind-turn-config: {exc}", file=sys.stderr)
            return 1
        write_conf(text)
        return 0
    if cmd == "changed":
        now, was = firstboot.lan_addr(), rendered_relay()
        return 0 if was and now and now != was else 1
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
