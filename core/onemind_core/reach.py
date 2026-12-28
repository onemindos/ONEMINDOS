# SPDX-License-Identifier: Apache-2.0
"""Reach from anywhere: the one switch that makes the box's mesh reachable away from home (TASKS-I I23 follow-up;
founder decision 2026-12-02 11:30 AM ET: Headscale only, no third-party account).

The box's own mesh (Headscale) answers on the home network. Phones and laptops away from home need it reachable from the
internet, in one of three ways the owner picks, each the owner's own:

- port_forward: the home router forwards TCP 8444 (Headscale and its relay) and UDP 3478 (STUN) to this box. The box asks
  the router itself (UPnP with miniupnpc's `upnpc`, else NAT-PMP with `natpmpc`, both Debian 13 packages, BSD licence)
  and says plainly when the router will not.
- domain: the owner's own domain forwards to this box (E6.4); apps reach the gateway through it.
- relay: the owner's own small relay machine forwards to this box.

Turning reach on adds exposure, so it is the action `mesh.reach.set`: owner only, risk `sensitive` (no standing approval
covers it; the owner's step-up applies), with a plan that names the ports and addresses. Turning it off only reduces
exposure, so it applies at once and is audited (like removing a mesh device, NETWORKING §5.5).

The live test never claims more than it saw. A box cannot see itself from the internet: a router may loop a connection
back from inside even when the outside cannot reach it. So the test reports each piece (router mapping, public address
or carrier-grade NAT, the name devices use, the loop-back answer, the box firewall) and says that the final proof is a
phone or laptop on mobile data, whose path badge then reads Mesh, Your domain or Relay.

Remote access (founder, 2026-12-13): this is the owner's one setting, Settings > Remote access, off or on with a plain
choice of how. Both methods are the box's own Headscale only, and neither is the default:
- port_forward ("your home router's port"): besides the router mapping, the box firewall opens exactly TCP 8444 and
  UDP 3478 to the internet while it is on (the host service's remote_port chain). Your home address can change.
- relay ("your own relay"): the owner pastes the relay's pairing text (`onemindd relay pair` prints it); the box dials
  the relay over WireGuard and keeps the link up (internal/relay). The relay passes TLS on unopened.
Turning it on, or changing the method, needs the owner's passkey every time once passkeys are active (the approval
guard below); no standing approval covers it. Off closes everything it opened: the router mapping (and checks it is
gone), the firewall opening and the relay link, each reported. The view says off, connecting or on, with the last
handshake (relay) or the last check that passed.

`away` in the view is what the desktop and phone apps dial on their domain and relay paths. They still speak TLS to the
box's own name there (`hub.onemind.internal`), so these addresses are only a way in and never a new trust.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import ssl
import subprocess
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import JSON, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from .actions import FeatureAction
from .auth import Principal
from .errors import ApiError
from .executors import ExecResult
from .jsonbody import JsonBody
from .ledger import Base, utc
from .storage import StorageClient, StorageTimeout, StorageUnavailable
from .store import FeatureSchema, SqlRepository

SCHEMA = FeatureSchema("mesh_reach")
ACTION = "mesh.reach.set"
MODES = ("off", "port_forward", "domain", "relay")
HS_PORT = 8444     # Headscale's own TLS listener and its embedded relay (DERP)
STUN_PORT = 3478   # STUN, so two devices can find a direct path
PORTS = (("TCP", HS_PORT), ("UDP", STUN_PORT))
UPNPC = "/usr/bin/upnpc"      # Debian 13 package miniupnpc
NATPMPC = "/usr/bin/natpmpc"  # Debian 13 package natpmpc (libnatpmp)
MAP_LABEL = "OneMind mesh"
NATPMP_LIFETIME = 7200        # seconds; renewed by renew() while the mode is on
AWAY_TLS_NAME = "hub.onemind.internal"  # the gateway certificate always names it (ca.py gateway_names)
HOST_RE = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
PRIVATE_SUFFIXES = (".local", ".internal", ".localhost", ".lan", ".home", ".arpa", ".test", ".invalid", ".onion")
CGNAT = ipaddress.IPv4Network((0x64400000, 10))  # 100.64/10, shared by carrier-grade NAT (RFC 6598)
FIREWALL_LAN_ONLY = ("The box's firewall does not let the internet reach the mesh port (TCP 8444) right now "
                     "(os/rootfs/layers/onemind/usr/lib/onemind/host.nft, chain remote_port is empty), so devices away from "
                     "home cannot reach the mesh through the port forward. Turn Remote access off and on again, or look at "
                     "the Remote access firewall opening service.")
FIREWALL_OPEN = ("The box's firewall lets the internet reach exactly TCP 8444 (the mesh coordinator; joining needs a "
                 "one-time key you approved) and UDP 3478 (STUN) while this is on. Nothing else is open.")
ADDRESS_CHANGES = ("Your home's internet address can change (most home connections do, now and then). Devices away "
                   "from home find the box by the public name you set, so that name must follow the address.")
RELAY_LINK_NET = ("198.18.255.254/30", "198.18.255.253/30")  # hub, relay (internal/relay HubLinkAddr, RelaySideAddr)
PAIRING_RE = re.compile(r"^onemind-relay:v2\?[A-Za-z0-9%._~&=+-]{1,600}$")
PROOF = ("The final proof is a phone or laptop on mobile data (Wi-Fi off): its path badge reads Mesh, Your domain or "
         "Relay. A box cannot see itself from the internet.")


def public_host(host: str) -> bool:
    """A DNS name that can resolve on the internet: no private suffix, not an IP address."""
    h = host.lower().rstrip(".")
    return bool(HOST_RE.match(h)) and not h.endswith(PRIVATE_SUFFIXES)


def away_url(v: str) -> str:
    """`https://host[:port]` on a public name or a public IP address, nothing else."""
    u = urlsplit(v.strip())
    if u.scheme != "https" or not u.hostname or u.username or u.password or u.path not in ("", "/") or u.query or u.fragment:
        raise ValueError("must be https://host or https://host:port, with no path, user or query")
    try:
        port = u.port
    except ValueError:
        raise ValueError("the port is not a number from 1 to 65535") from None
    host = u.hostname.lower()
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None and not ip.is_global:
        raise ValueError("must be a public address, not a home, mesh or loopback one")
    if ip is None and not public_host(host):
        raise ValueError("must be a public DNS name (not .local, .internal or a home name)")
    return f"https://{host}" + (f":{port}" if port and port != 443 else "")


def parse_pairing(text: str) -> dict:
    """A relay's pairing text (onemind-relay:v2, `onemindd relay pair`): host, port, WireGuard public key, app address.
    Nothing in it is secret. The host service parses it again (internal/relay ParsePairingV2) before using it."""
    from urllib.parse import parse_qs
    t = text.strip()
    if not PAIRING_RE.match(t):
        raise ValueError("relay_pairing must be the text `onemindd relay pair` prints (onemind-relay:v2?...)")
    q = parse_qs(t.split("?", 1)[1], keep_blank_values=True, strict_parsing=True)
    if set(q) != {"host", "port", "key", "url"} or any(len(v) != 1 for v in q.values()):
        raise ValueError("relay_pairing must have exactly host, port, key and url, once each")
    host, port, key, url = (q[k][0] for k in ("host", "port", "key", "url"))
    if not re.fullmatch(r"[0-9]{1,5}", port) or not 1 <= int(port) <= 65535:
        raise ValueError("relay_pairing port must be a number from 1 to 65535")
    if not re.fullmatch(r"[A-Za-z0-9+/]{43}=", key):
        raise ValueError("relay_pairing key must be a WireGuard public key")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if (ip is not None and not ip.is_global) or (ip is None and not public_host(host)):
        raise ValueError("relay_pairing host must be a public address or a public DNS name")
    return {"host": host.lower(), "port": int(port), "key": key, "url": away_url(url)}


class ReachParams(BaseModel):
    """What the owner approves (contract §12.22). Public addresses only; never a secret."""

    model_config = ConfigDict(extra="forbid")
    mode: Literal["port_forward", "domain", "relay"]
    public_name: str | None = Field(default=None, max_length=253,
                                    description="port_forward: a public DNS name for your home address (optional)")
    domain_url: str | None = Field(default=None, max_length=300,
                                   description="domain: https://name[:port] on your own domain that forwards to this box")
    relay_url: str | None = Field(default=None, max_length=300,
                                  description="relay: https://name[:port] of your own relay that forwards to this box")
    relay_pairing: str | None = Field(default=None, max_length=700,
                                      description="relay: the text `onemindd relay pair` printed on your relay; the box "
                                                  "then dials the relay itself (WireGuard). Public values only.")

    @model_validator(mode="after")
    def _fits(self):
        if self.relay_pairing is not None:
            if self.mode != "relay":
                raise ValueError("relay_pairing is only for mode relay")
            pair = parse_pairing(self.relay_pairing)
            if self.relay_url is not None and away_url(self.relay_url) != pair["url"]:
                raise ValueError("relay_url and the pairing text name different addresses; leave relay_url out")
            self.relay_pairing, self.relay_url = self.relay_pairing.strip(), pair["url"]
        need = {"port_forward": None, "domain": "domain_url", "relay": "relay_url"}[self.mode]
        for f in ("domain_url", "relay_url"):
            v = getattr(self, f)
            if v is not None and f != need:
                raise ValueError(f"{f} is only for mode {f.split('_')[0]}")
            if v is not None:
                setattr(self, f, away_url(v))
        if need and getattr(self, need) is None:
            raise ValueError(f"mode {self.mode} needs {need}")
        if self.public_name is not None:
            if self.mode != "port_forward":
                raise ValueError("public_name is only for mode port_forward")
            if not public_host(self.public_name):
                raise ValueError("public_name must be a public DNS name")
            self.public_name = self.public_name.lower().rstrip(".")
        return self


class ReachBody(JsonBody):
    """POST /v1/mesh/reach. Mode off applies at once; any other mode files mesh.reach.set."""

    model_config = ConfigDict(extra="forbid")
    mode: Literal["off", "port_forward", "domain", "relay"]
    public_name: str | None = Field(default=None, max_length=253)
    domain_url: str | None = Field(default=None, max_length=300)
    relay_url: str | None = Field(default=None, max_length=300)
    relay_pairing: str | None = Field(default=None, max_length=700)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=200)


class ReachRow(Base):
    """One row, id "box": the switch as last approved, the router's answer and the last live test."""

    __tablename__ = "mesh_reach_state"
    id: Mapped[str] = mapped_column(String(8), primary_key=True)
    mode: Mapped[str] = mapped_column(String(16))
    params: Mapped[dict] = mapped_column(JSON)
    router: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    last_test: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    updated_by: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ReachRepository(SqlRepository):
    def get(self) -> dict:
        with self.db.session() as s:
            r = s.get(ReachRow, "box")
            if r is None:
                return {"mode": "off", "params": {}, "router": None, "last_test": None, "updated_by": None, "updated_at": None}
            return {"mode": r.mode, "params": dict(r.params or {}), "router": r.router, "last_test": r.last_test,
                    "updated_by": r.updated_by, "updated_at": utc(r.updated_at).isoformat().replace("+00:00", "Z")}

    def put(self, *, now: datetime, **fields) -> None:
        cur = self.get()
        row = {k: fields.get(k, cur[k]) for k in ("mode", "params", "router", "last_test", "updated_by")}
        row["updated_at"] = now
        with self.db.session.begin() as s:
            s.execute(self.db.insert()(ReachRow).values(id="box", **row)
                      .on_conflict_do_update(index_elements=[ReachRow.id], set_=row))


Runner = Callable[[list[str]], tuple[int, str]]


def tool_exists(path: str) -> bool:
    return Path(path).is_file()


def run_cmd(argv: list[str]) -> tuple[int, str]:
    """Fixed arguments, no shell, 20 s at most. Output is parsed, never shown raw."""
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=20, check=False)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except (OSError, subprocess.TimeoutExpired):
        return 127, ""


class HostRemote:
    """The host service's Remote access calls (internal/host/remoteaccess.go): the relay link and the router-port
    firewall opening. A host that cannot be reached is said plainly, never hidden."""

    def __init__(self, path: Path, timeout_s: float):
        self.api = StorageClient(path, timeout_s)

    def call(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        try:
            status, doc = self.api.call(method, path, body)
        except (StorageUnavailable, StorageTimeout, OSError):
            return 0, {"message": "The box's host service did not answer (onemind-host.socket)."}
        return status, doc if isinstance(doc, dict) else {}


def host_step(status: int, doc: dict, ok_detail: str) -> dict:
    if 200 <= status < 300:
        return {"state": "ok", "detail": ok_detail}
    msg = doc.get("message") if isinstance(doc.get("message"), str) else ""
    return {"state": "failed", "detail": (msg or f"The host service answered {status}.")[:300]}


_EXT_IP = re.compile(r"(?:ExternalIPAddress\s*=|Public IP address\s*:)\s*([0-9.]+)")


class RouterPorts:
    """Ask the home router to forward the mesh ports to this box: UPnP first, NAT-PMP second."""

    def __init__(self, run: Runner, exists: Callable[[str], bool]):
        self.run, self.exists = run, exists

    @staticmethod
    def _ip(out: str) -> str | None:
        m = _EXT_IP.search(out)
        if not m:
            return None
        try:
            return str(ipaddress.IPv4Address(m.group(1)))
        except ValueError:
            return None

    def map(self, lan_ip: str | None) -> dict:
        if not lan_ip:
            return {"state": "failed", "method": None, "reason": "no_lan_address",
                    "detail": "The box does not know its home network address, so it cannot ask the router."}
        if self.exists(UPNPC):
            ok = all("is redirected to" in self.run([UPNPC, "-e", MAP_LABEL, "-a", lan_ip, str(port), str(port), proto, "0"])[1]
                     for proto, port in PORTS)
            ip = self._ip(self.run([UPNPC, "-s"])[1])
            if ok:
                return {"state": "mapped", "method": "upnp", "external_ip": ip,
                        "detail": "Your router forwards TCP 8444 and UDP 3478 to this box (UPnP)."}
        if self.exists(NATPMPC):
            ok = all(self.run([NATPMPC, "-a", str(port), str(port), proto.lower(), str(NATPMP_LIFETIME)])[0] == 0
                     for proto, port in PORTS)
            ip = self._ip(self.run([NATPMPC])[1])
            if ok:
                return {"state": "mapped", "method": "natpmp", "external_ip": ip,
                        "detail": "Your router forwards TCP 8444 and UDP 3478 to this box (NAT-PMP, renewed while on)."}
        if not self.exists(UPNPC) and not self.exists(NATPMPC):
            return {"state": "failed", "method": None, "reason": "no_router_tools",
                    "detail": "This box has neither upnpc nor natpmpc, so it cannot ask the router. Forward TCP 8444 and "
                              "UDP 3478 to this box by hand in your router's settings."}
        return {"state": "failed", "method": None, "reason": "router_refused",
                "detail": "Your router did not accept the forward (UPnP and NAT-PMP are off or missing on it). Turn one "
                          "on in the router, or forward TCP 8444 and UDP 3478 to this box by hand."}

    def unmap(self) -> dict:
        """Take the forwards away again, then check they are gone. UPnP can list the router's mappings (`upnpc -l`);
        NAT-PMP cannot, so there the router's yes to a zero lifetime is the best a box can know."""
        if not self.exists(UPNPC) and not self.exists(NATPMPC):
            return {"state": "unknown", "detail": "This box has neither upnpc nor natpmpc, so it cannot ask the router. "
                                                  "If you forwarded TCP 8444 and UDP 3478 by hand, remove them in your router."}
        if self.exists(UPNPC):
            for proto, port in PORTS:
                self.run([UPNPC, "-d", str(port), proto])
            code, listing = self.run([UPNPC, "-l"])
            if code == 0:
                left = [f"{proto} {port}" for proto, port in PORTS
                        if re.search(rf"\b{proto}\s+{port}->", listing, re.I)]
                if left:
                    return {"state": "still_there", "method": "upnp",
                            "detail": f"Your router still lists {', '.join(left)}. Remove it in your router's settings."}
                return {"state": "removed", "method": "upnp",
                        "detail": "Your router no longer forwards TCP 8444 or UDP 3478 to this box (checked with UPnP)."}
        if self.exists(NATPMPC):
            ok = all(self.run([NATPMPC, "-a", str(port), str(port), proto.lower(), "0"])[0] == 0 for proto, port in PORTS)
            if ok:
                return {"state": "removed", "method": "natpmp",
                        "detail": "Your router accepted removing both forwards (NAT-PMP cannot list them to check)."}
        return {"state": "unknown", "detail": "The router did not confirm the forwards are gone. Check TCP 8444 and "
                                              "UDP 3478 in your router's settings."}


def address_kind(ip: str | None) -> str:
    if not ip:
        return "unknown"
    a = ipaddress.ip_address(ip)
    if a in CGNAT:
        return "cgnat"
    return "public" if a.is_global else "private"


def tls_probe(addr: str, port: int, sni: str, ca_file: Path, path: str) -> bool:
    """TCP + TLS to addr:port, trusting only the box CA, the name checked against `sni`; True on an HTTP 2xx."""
    ctx = ssl.create_default_context(cafile=str(ca_file))
    try:
        with socket.create_connection((addr, port), timeout=4) as raw, ctx.wrap_socket(raw, server_hostname=sni) as s:
            s.sendall(f"GET {path} HTTP/1.1\r\nHost: {sni}\r\nConnection: close\r\n\r\n".encode())
            return re.match(rb"HTTP/1\.[01] 2\d\d", s.recv(64)) is not None
    except (OSError, ssl.SSLError, ValueError):
        return False


def resolve(host: str) -> list[str]:
    try:
        return sorted({i[4][0] for i in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)})
    except (OSError, UnicodeError):
        return []


def check(cid: str, state: str, text: str) -> dict:
    return {"id": cid, "state": state, "text": text}


def live_test(st: dict, *, control_url: str, ca_file: Path, router: RouterPorts,
              lookup: Callable[[str], list[str]] = resolve,
              probe: Callable[[str, int, str, Path, str], bool] = tls_probe, firewall_open: bool = False) -> dict:
    """Each piece of the way in, as seen from this box. `ready` only when every piece passed."""
    mode, params = st["mode"], st["params"]
    checks: list[dict] = []
    if mode == "off":
        return {"mode": mode, "result": "off", "checks": [], "proof": PROOF,
                "detail": "Reach from anywhere is off: the mesh works on your home network only."}
    if mode == "port_forward":
        mapped = (st.get("router") or {}).get("state") == "mapped"
        checks.append(check("router", "ok" if mapped else "fail",
                            (st.get("router") or {}).get("detail") or "The router was not asked yet."))
        ext = RouterPorts._ip(router.run([UPNPC, "-s"])[1]) if router.exists(UPNPC) else None
        ext = ext or (st.get("router") or {}).get("external_ip")
        kind = address_kind(ext)
        checks.append(check("public_address", {"public": "ok", "unknown": "unknown"}.get(kind, "fail"), {
            "public": f"Your home has a public internet address ({ext}).",
            "cgnat": "Your internet provider shares one address among many homes (carrier-grade NAT), so a port "
                     "forward cannot work. Use your own relay instead.",
            "private": "Your router sits behind another router (double NAT), so a forward on this router does not "
                       "reach the internet. Forward on the outer router too, or use your own relay.",
            "unknown": "The router did not say its internet address.",
        }[kind]))
        name = params.get("public_name") or (urlsplit(control_url).hostname or "")
        found = lookup(name) if public_host(name) else []
        checks.append(check("name", "ok" if ext and ext in found else "fail",
                            f"Devices away from home find {name} at {', '.join(found) or 'nothing'}." if public_host(name)
                            else f"{name} is a name only your home network knows, so devices away from home cannot find "
                                 "the mesh. Set a public name for your home address (founder call 2, dive-mesh R1)."))
        looped = bool(ext) and probe(ext, HS_PORT, urlsplit(control_url).hostname or "", ca_file, "/health")
        checks.append(check("loop_back", "ok" if looped else "fail",
                            "The mesh answers at your public address from inside your network. This suggests, but does "
                            "not prove, that it works from outside." if looped else
                            "The mesh did not answer at your public address from inside your network."))
        checks.append(check("firewall", "ok", FIREWALL_OPEN) if firewall_open else check("firewall", "fail", FIREWALL_LAN_ONLY))
    else:
        url = params.get("domain_url" if mode == "domain" else "relay_url") or ""
        host, port = urlsplit(url).hostname or "", urlsplit(url).port or 443
        found = lookup(host)
        public = [a for a in found if ipaddress.ip_address(a).is_global]
        checks.append(check("name", "ok" if public else "fail",
                            f"{host} points to {', '.join(found)}." if found else f"{host} does not resolve."))
        answered = any(probe(a, port, AWAY_TLS_NAME, ca_file, "/healthz") for a in public[:2])
        checks.append(check("box_answers", "ok" if answered else "fail",
                            f"This box answers through {host} with its own certificate." if answered else
                            f"Nothing answered through {host} with this box's own certificate. The {mode} must forward "
                            "TCP to this box without opening the connection itself."))
    ok = all(c["state"] == "ok" for c in checks)
    return {"mode": mode, "result": "works_from_inside" if ok else "blocked", "checks": checks, "proof": PROOF,
            "detail": "Every piece answered from this box." if ok else "At least one piece is missing; see each check."}


def away_of(st: dict) -> dict:
    """What the apps dial on their domain and relay paths (none for port_forward: they use the mesh there)."""
    p = st["params"]
    return {"domain": p.get("domain_url") if st["mode"] == "domain" else None,
            "relay": p.get("relay_url") if st["mode"] == "relay" else None}


def plan_for(params: dict) -> dict:
    mode = params["mode"]
    if mode == "port_forward":
        steps = ["Ask your router (UPnP, else NAT-PMP) to forward TCP 8444 (the mesh coordinator and its relay) and UDP "
                 "3478 (STUN) to this box. Nothing else is forwarded.",
                 "Open exactly those two ports to the internet in the box's firewall while this is on (host.nft, chain "
                 "remote_port). The gateway, the rescue console and SSH stay closed to the internet.",
                 "Only the mesh coordinator answers on those ports; joining still needs an approved one-time key per device.",
                 ADDRESS_CHANGES]
        summary = "Reach this box's mesh from anywhere through a port forward on your router."
    else:
        url = params["domain_url" if mode == "domain" else "relay_url"]
        what = "your domain" if mode == "domain" else "your relay"
        summary = f"Reach this box from anywhere through {what} ({url})."
        steps = [f"Your apps add {url} as a way in when away from home.",
                 "They still talk only to this box's own certificate there, so the address adds a way in, never trust."]
        if mode == "relay" and params.get("relay_pairing"):
            pair = parse_pairing(params["relay_pairing"])
            steps.insert(0, f"This box dials your relay at {pair['host']} (UDP {pair['port']}, WireGuard, relay key "
                            f"{pair['key'][:8]}…) and keeps the link up. No port opens on your home router.")
            steps.insert(1, "Through the relay the internet reaches only this box's sign-in page (443, a passkey or "
                            "authenticator needed away from home) and the mesh coordinator (8444, a one-time key you "
                            "approved needed to join). The box reads everything that comes through the relay as the internet.")
            steps.insert(2, "While the relay is on, the mesh tells devices away from home to reach this box through the "
                            "relay, never at your home address, so a phone on another network that also "
                            "uses 192.168.1.x still finds this box. Open TCP 443 and 8444 on the relay machine.")
    return {"summary": summary, "steps": steps + ["Turn it off at any time; off applies at once."]}


class ReachService:
    """Registers mesh.reach.set and answers the reach routes (routers/net.py). The router tools and network probes are
    module functions read at call time, so tests swap them without touching a real router."""

    def __init__(self, gw, *, lan_ip: str | None, control_url: Callable[[], str], mesh_on: Callable[[], bool],
                 ca_file: Callable[[], Path], host: Callable[[], HostRemote | None] = lambda: None):
        self.gw, self.lan_ip, self.control_url, self.mesh_on, self.ca_file = gw, lan_ip, control_url, mesh_on, ca_file
        self.host = host
        self.repo = ReachRepository(gw.db)
        gw.actions.register_type(ACTION, FeatureAction(
            "sensitive", self._run, frozenset({"person"}), check=self._recheck, params_model=ReachParams,
            check_request=self.check_request, plan_for=plan_for, background=True))
        gw.approval_guards.insert(0, self._passkey_step_up)

    def _passkey_step_up(self, p: Principal, action_id: str, body: dict, request) -> None:
        """Approval guard: turning Remote access on, or changing its method, needs the owner's passkey (or a phone
        approver key's signature) every time once passkeys are active. The identity guard verifies what is sent."""
        if not p.is_owner:
            return  # actions.approve refuses and audits non-owners itself
        try:
            action = self.gw.actions.get(action_id)
        except ApiError:
            return
        if action.get("type") != ACTION:
            return
        identity = getattr(request.app.state, "identity", None)
        if identity is None or not identity.passkeys_active():
            return
        if body.get("webauthn") is None and body.get("device_signature") is None:
            self.gw.events.publish_event(
                "auth", "step_up.required", {"attempted": "approve", "action_id": action_id, "type": ACTION},
                principal=p.as_dict(), severity="warning", action_id=action_id)
            raise ApiError(401, "unauthenticated", "turning Remote access on, or changing how, needs your passkey",
                           reason="step_up_required")

    def _host_call(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        h = self.host()
        if h is None:
            return 0, {"message": "The box's host service is not set up on this box (onemind-host.socket)."}
        return h.call(method, path, body)

    def _firewall(self, open_: bool) -> dict:
        status, doc = self._host_call("PUT", "/v1/remote-port", {"open": open_})
        if 200 <= status < 300 and doc.get("open") is not open_:
            return {"state": "failed", "detail": "The host service did not change the firewall opening."}
        return host_step(status, doc, FIREWALL_OPEN if open_ else
                         "The box's firewall no longer lets the internet reach TCP 8444 or UDP 3478.")

    def _firewall_open(self) -> bool:
        status, doc = self._host_call("GET", "/v1/remote-port")
        return 200 <= status < 300 and doc.get("open") is True

    def _link(self) -> dict | None:
        status, doc = self._host_call("GET", "/v1/relay-link")
        return doc if 200 <= status < 300 else None

    def _link_remove(self) -> dict:
        status, doc = self._host_call("DELETE", "/v1/relay-link")
        if 200 <= status < 300 and doc.get("state") not in (None, "none"):
            return {"state": "failed", "detail": "The relay link is still there after removal."}
        return host_step(status, doc, "The link to your relay is down and forgotten, its key deleted.")

    def _close(self, before: dict, keep: dict | None) -> dict:
        """Close what the old setting opened and the new one does not use. Off (keep None) closes everything: the
        firewall and the relay link are closed even when the saved mode says they were never opened."""
        closed: dict = {}
        new_mode = (keep or {}).get("mode")
        if before["mode"] == "port_forward" and new_mode != "port_forward":
            closed["router"] = self.ports().unmap()
        if new_mode != "port_forward":
            closed["firewall"] = self._firewall(False)
        old_pairing = before["params"].get("relay_pairing")
        if keep is None or (old_pairing and keep.get("relay_pairing") != old_pairing):
            closed["relay_link"] = self._link_remove()  # a new pairing starts a new link with a new key
        return closed

    def ports(self) -> RouterPorts:
        return RouterPorts(run=run_cmd, exists=tool_exists)  # module globals, read at call time

    def _deny(self, p: Principal, what: str) -> ApiError:
        return self.gw.actions._deny(p, what)

    def check_request(self, params: dict, p: Principal) -> None:
        if not p.is_owner:
            raise self._deny(p, "change how this box is reached from the internet")
        if params.get("mode") == "port_forward" and not self.mesh_on():
            raise ApiError(409, "conflict", "The mesh is off, so there is nothing to reach from outside yet. Turn it "
                           "on first: onemind mesh settings --provider headscale --enable (owner only).", reason="mesh_off")

    def _recheck(self, a) -> str | None:
        if a.params.get("mode") == "port_forward" and not self.mesh_on():
            return "The mesh was turned off after this was asked; turn it on again first."
        return None

    def state(self, st: dict) -> dict:
        """off, connecting or on, in plain words, with the last handshake (relay) or the last check that passed."""
        test = st.get("last_test") or {}
        passed = test.get("checked_at") if test.get("result") == "works_from_inside" else None
        out = {"state": "off", "detail": "Remote access is off: the box is reached on your home network only.",
               "last_handshake": None, "last_check_passed": passed}
        if st["mode"] == "off":
            return out
        if st["mode"] == "relay" and st["params"].get("relay_pairing"):
            link = self._link()
            if link is None:
                return out | {"state": "connecting", "detail": "The box's host service did not say how the relay link is."}
            on = link.get("state") == "on"
            return out | {"state": "on" if on else "connecting", "last_handshake": link.get("last_handshake"),
                          "detail": link.get("detail") or ""}
        if st["mode"] == "port_forward":
            mapped = (st.get("router") or {}).get("state") == "mapped"
            if mapped and self._firewall_open():
                return out | {"state": "on", "detail": "Your router forwards the mesh ports and the box's firewall lets "
                                                       "them in. " + ADDRESS_CHANGES}
            return out | {"state": "connecting", "detail": "Not every piece is in place yet; run the live test to see which."}
        ok = passed is not None
        return out | {"state": "on" if ok else "connecting",
                      "detail": "The last live test passed." if ok else "Run the live test to check the way in."}

    def relay_status(self) -> dict | None:
        """The relay link as GET /v1/mesh shows it (net.py relay_view), or None while the relay method is not on."""
        st = self.repo.get()
        if st["mode"] != "relay" or not st["params"].get("relay_pairing"):
            return None
        return self.state(st)

    def view(self, p: Principal) -> dict:
        st = self.repo.get()
        out = {"mode": st["mode"], "away": away_of(st), "control_url": self.control_url(), "updated_at": st["updated_at"],
               "proof": PROOF}
        if p.is_owner:
            ports = self.ports()
            out |= {"params": st["params"], "router": st["router"], "last_test": st["last_test"],
                    "tools": {"upnpc": ports.exists(UPNPC), "natpmpc": ports.exists(NATPMPC)},
                    "status": self.state(st)}
        return out

    def _run(self, a, finish: Callable[[ExecResult], None]) -> None:
        params = ReachParams.model_validate(a.params).model_dump(exclude_none=True)
        before = self.repo.get()
        closed = self._close(before, params)
        router = self.ports().map(self.lan_ip) if params["mode"] == "port_forward" else None
        if router is not None:
            router["firewall"] = self._firewall(True)
        link = None
        if params["mode"] == "relay" and params.get("relay_pairing"):
            status, doc = self._host_call("PUT", "/v1/relay-link", {"pairing": params["relay_pairing"]})
            link = host_step(status, doc, "The box saved the link to your relay and is dialing it.")
            if link["state"] == "ok":
                link["hub_key"] = doc.get("hub_key")
            router = {"relay_link": link}
        self.repo.put(now=self.gw.clock(), mode=params["mode"], params=params, router=router, last_test=None,
                      updated_by=a.requested_by)
        self.gw.audit.append("mesh.reach.changed", a.requested_by, a.id, {
            "before": before["mode"], "after": params["mode"], "router": (router or {}).get("state"),
            "firewall": ((router or {}).get("firewall") or {}).get("state"), "relay_link": (link or {}).get("state"),
            "closed": {k: v.get("state") for k, v in closed.items()}})
        message = plan_for(params)["summary"] + " Run the live test to see each piece of the way in."
        if router is not None and "detail" in router:
            message += " " + router["detail"] + " " + router["firewall"]["detail"]
        if link is not None:
            message += " " + link["detail"]
            if link.get("hub_key"):
                pair = parse_pairing(params["relay_pairing"])
                message += (" On your relay, run: onemindd relay link set --address " + RELAY_LINK_NET[1] + " --listen-port "
                            f"{pair['port']} --peer-key {link['hub_key']} --allowed {RELAY_LINK_NET[0].split('/')[0]}/32 ; "
                            "and give it its two names: onemindd relay init --addr <its public IP> --route "
                            f"hub.onemind.internal={RELAY_LINK_NET[0].split('/')[0]}:443 --route "
                            f"control.onemind.internal={RELAY_LINK_NET[0].split('/')[0]}:8444 , then onemindd relay serve (it listens on "
                            "TCP 443 and 8444).")
        finish(ExecResult("succeeded", message, steps=[{"step": "mesh.reach.saved", "mode": params["mode"],
                                                        "router": (router or {}).get("state"),
                                                        "relay_link": (link or {}).get("state")}]))

    def turn_off(self, p: Principal) -> dict:
        """Off reduces exposure: at once, owner only, audited; the router forwards are taken away."""
        if not p.is_owner:
            raise self._deny(p, "change how this box is reached from the internet")
        before = self.repo.get()
        closed = self._close(before, None)
        self.repo.put(now=self.gw.clock(), mode="off", params={}, router=None, last_test=None, updated_by=p.as_dict())
        self.gw.audit.append("mesh.reach.changed", p.as_dict(), None, {
            "before": before["mode"], "after": "off", "closed": {k: v.get("state") for k, v in closed.items()}})
        return self.view(p) | {"closed": closed}

    def test(self, p: Principal) -> dict:
        if not p.is_owner:
            raise self._deny(p, "test how this box is reached from the internet")
        st = self.repo.get()
        result = live_test(st, control_url=self.control_url(), ca_file=self.ca_file(), router=self.ports(),
                           lookup=resolve, probe=tls_probe,
                           firewall_open=st["mode"] == "port_forward" and self._firewall_open())
        result["checked_at"] = utc(self.gw.clock()).isoformat().replace("+00:00", "Z")
        if st["mode"] != "off":
            self.repo.put(now=self.gw.clock(), last_test=result)
        self.gw.audit.append("mesh.reach.tested", p.as_dict(), None, {"mode": st["mode"], "result": result["result"]})
        return result

    def renew(self) -> None:
        """NAT-PMP forwards expire: renew them while the switch is on (UPnP ones were asked for with no end)."""
        st = self.repo.get()
        if st["mode"] == "port_forward" and (st["router"] or {}).get("method") == "natpmp":
            self.repo.put(now=self.gw.clock(), router=self.ports().map(self.lan_ip))
