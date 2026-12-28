# SPDX-License-Identifier: Apache-2.0
"""Which network path a request really came from, and which exposure tiers let it in (#285, UMB-P02b).

The app proxy already honours the exposure tier by host name (a private app is 404 on its mesh
name). A Host header is only what the client says, so on its own it cannot keep a LAN-only app off
the internet: anyone who can reach the port can send `Host: <app>.onemind.local`. This module
judges the connection instead.

Paths, from the peer address the socket reports (never from a header the client controls):

- pod: the peer is in the k3s pod or service network (10.42.0.0/16, 10.43.0.0/16): an app on this box.
  Checked first because both ranges sit inside 10.0.0.0/8. A pod is never home and no tier admits it,
  so a Market app cannot sign in with a password alone or open a private app as if it were on the LAN.
  The host firewall treats it the same way (host.nft, chain pods).
- mesh: the peer is inside the mesh ranges (100.64.0.0/10, fd7a:115c:a1e0::/48), the address the
  box CA also pins. Checked before LAN because 100.64.0.0/10 is not RFC 1918 but is "private" to
  Python's ipaddress module.
- relay link: the owner's relay passes internet connections on over its WireGuard link (om-relay, NETWORKING.md §4.4)
  from its link address in RELAY_LINK_NETS. That peer is the internet, so it reads as public, never home. Checked
  first, before any other range.
- lan: an address in an explicit LAN list that is not mesh (RFC 1918, fc00::/7, fe80::/10, 169.254/16).
  Python's "private" is deliberately not used: it admits Teredo, 6to4 and reserved ranges.
- public: any other global address.
- tor: only ever asserted by a trusted edge (the onion service daemon connects from loopback, so
  the socket cannot tell Tor from the LAN).
- unknown: everything else (non-global addresses outside the LAN list, such as 2001:db8::/32 or
  240/4, included), loopback with no trusted edge, an unparsable or missing peer,
  and a trusted edge that said nothing or something unrecognised. Unknown fails closed: no tier
  admits it, not even private.

A trusted edge (a reverse proxy, a tunnel or Tor on this box, CORE-NET-5) hides the real peer, so
it states the path in `X-OneMind-Path: lan|mesh|tor|public`. That header is believed only when the
socket peer is inside the configured trusted proxy networks (ONEMIND_NET_TRUSTED_PROXIES, default
none); from anyone else it is ignored, so a client cannot upgrade itself by sending it. The edge
must set the header on every request, replacing any value the client sent.

A listener can also fix the path itself: the gateway's Tor listener (ONEMIND_NET_TOR_PORT, serve.py)
sets `scope["onemind.path"] = "tor"` on every connection it accepts. That scope key is set by the
server, never read from a client, and it wins over the peer address and over the header: the onion
forward is raw TCP from a pod or masqueraded address that would otherwise read as lan or mesh.

Tiers (contract §12.22): private -> lan; mesh -> lan, mesh; public -> lan, mesh, tor, public.
"""

from __future__ import annotations

import ipaddress
from collections.abc import Mapping
from typing import Literal

from .ca import MESH_NETS

NetPath = Literal["lan", "mesh", "tor", "public", "pod", "unknown"]
PATH_HEADER = "x-onemind-path"
SCOPE_PATH_KEY = "onemind.path"  # ASGI scope key a listener sets to pin the path of its connections
# ASGI scope key only the hub's own reads carry (legacy/context.py): whether the request they are made for is at home.
SCOPE_INNER_HOME_KEY = "onemind.inner_home"
EDGE_PATHS: frozenset[str] = frozenset({"lan", "mesh", "tor", "public"})

TIER_PATHS: dict[str, frozenset[str]] = {
    "private": frozenset({"lan"}),
    "mesh": frozenset({"lan", "mesh"}),
    "public": frozenset({"lan", "mesh", "tor", "public"}),
}

_IP = ipaddress.IPv4Address | ipaddress.IPv6Address

# The home LAN, spelled out. Python's `is_private` is not this: it also covers ranges the internet can
# reach (Teredo 2001::/32, 6to4 2002::/16) and reserved ones (documentation, 198.18/15, 240/4).
LAN_NETS = tuple(ipaddress.ip_network(n) for n in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "fc00::/7", "fe80::/10"))
# k3s's default pod and service networks (the image and deploy/install.sh keep the defaults). Same ranges as
# set pod4 in host.nft and podNets in internal/rescue/auth.go.
POD_NETS = tuple(ipaddress.ip_network(n) for n in ("10.42.0.0/16", "10.43.0.0/16"))


# The relay link (internal/relay RelayLinkNet; the hub is .254, the relay .253). A range from RFC 2544 (198.18.0.0/15):
# never routed on the internet, not a home range, not the mesh. A gateway that did not know it would read it as
# "unknown" and fail closed; this one reads it as public. The Go side refuses a link address in a home or mesh range.
RELAY_LINK_NETS = (ipaddress.ip_network("198.18.255.252/30"),)


def parse_networks(spec: str | tuple[str, ...] | list[str]) -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
    """Comma-separated CIDRs or addresses; raises ValueError on anything else."""
    items = spec.split(",") if isinstance(spec, str) else spec
    return tuple(ipaddress.ip_network(i.strip(), strict=False) for i in items if i.strip())


def _peer_ip(peer: str | None) -> _IP | None:
    if not peer:
        return None
    try:
        ip = ipaddress.ip_address(peer.split("%", 1)[0])  # drop an IPv6 zone id
    except ValueError:
        return None
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    return ip


def path_of_peer(peer: str | None) -> NetPath:
    """The path an address on the socket implies; unknown when it implies nothing safe."""
    ip = _peer_ip(peer)
    if ip is None or ip.is_loopback or ip.is_unspecified or ip.is_multicast:
        return "unknown"
    if any(ip in n for n in RELAY_LINK_NETS if n.version == ip.version):
        return "public"
    if any(ip in n for n in POD_NETS if n.version == ip.version):
        return "pod"
    if any(ip in n for n in MESH_NETS if n.version == ip.version):
        return "mesh"
    if any(ip in n for n in LAN_NETS if n.version == ip.version):
        return "lan"
    return "public" if ip.is_global else "unknown"


class PathClassifier:
    """Classifies a request by its socket peer, believing a trusted edge's X-OneMind-Path."""

    def __init__(self, trusted_proxies: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...] = ()):
        self.trusted_proxies = trusted_proxies

    def trusts(self, peer: str | None) -> bool:
        ip = _peer_ip(peer)
        return ip is not None and any(ip in n for n in self.trusted_proxies if n.version == ip.version)

    def __call__(self, peer: str | None, headers: Mapping[str, str]) -> NetPath:
        if self.trusts(peer):
            claimed = headers.get(PATH_HEADER, "").strip().lower()
            return claimed if claimed in EDGE_PATHS else "unknown"  # type: ignore[return-value]
        return path_of_peer(peer)

    def from_edge(self, headers: Mapping[str, str]) -> NetPath:
        """For an endpoint only the edge can call (forward-auth is loopback only): the edge's word."""
        claimed = headers.get(PATH_HEADER, "").strip().lower()
        return claimed if claimed in EDGE_PATHS else "unknown"  # type: ignore[return-value]


def tier_admits(tier: str, path: str) -> bool:
    """True when an app with this exposure tier may answer a request that came by this path."""
    return path in TIER_PATHS.get(tier, TIER_PATHS["private"])  # an unknown tier is the strictest
