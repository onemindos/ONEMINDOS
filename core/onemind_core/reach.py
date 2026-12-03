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
FIREWALL_LAN_ONLY = ("The box's firewall lets only the home network reach the mesh port (TCP 8444) today "
                     "(os/rootfs/layers/onemind/usr/lib/onemind/host.nft). Opening exactly that port to the internet "
                     "while this switch is on is the next step on the host side; until it lands, devices away from home "
                     "cannot reach the mesh through a port forward.")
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

    @model_validator(mode="after")
    def _fits(self):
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

    def unmap(self) -> None:
        """Take the forwards away again; best effort (a router that never had them answers no)."""
        if self.exists(UPNPC):
            for proto, port in PORTS:
                self.run([UPNPC, "-d", str(port), proto])
        if self.exists(NATPMPC):
            for proto, port in PORTS:
                self.run([NATPMPC, "-a", str(port), str(port), proto.lower(), "0"])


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
              probe: Callable[[str, int, str, Path, str], bool] = tls_probe) -> dict:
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
        checks.append(check("firewall", "fail", FIREWALL_LAN_ONLY))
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
                 "Only the mesh coordinator answers on those ports; joining still needs an approved one-time key per device.",
                 FIREWALL_LAN_ONLY]
        summary = "Reach this box's mesh from anywhere through a port forward on your router."
    else:
        url = params["domain_url" if mode == "domain" else "relay_url"]
        what = "your domain" if mode == "domain" else "your relay"
        summary = f"Reach this box from anywhere through {what} ({url})."
        steps = [f"Your apps add {url} as a way in when away from home.",
                 "They still talk only to this box's own certificate there, so the address adds a way in, never trust."]
    return {"summary": summary, "steps": steps + ["Turn it off at any time; off applies at once."]}


class ReachService:
    """Registers mesh.reach.set and answers the reach routes (routers/net.py). The router tools and network probes are
    module functions read at call time, so tests swap them without touching a real router."""

    def __init__(self, gw, *, lan_ip: str | None, control_url: Callable[[], str], mesh_on: Callable[[], bool],
                 ca_file: Callable[[], Path]):
        self.gw, self.lan_ip, self.control_url, self.mesh_on, self.ca_file = gw, lan_ip, control_url, mesh_on, ca_file
        self.repo = ReachRepository(gw.db)
        gw.actions.register_type(ACTION, FeatureAction(
            "sensitive", self._run, frozenset({"person"}), check=self._recheck, params_model=ReachParams,
            check_request=self.check_request, plan_for=plan_for, background=True))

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

    def view(self, p: Principal) -> dict:
        st = self.repo.get()
        out = {"mode": st["mode"], "away": away_of(st), "control_url": self.control_url(), "updated_at": st["updated_at"],
               "proof": PROOF}
        if p.is_owner:
            ports = self.ports()
            out |= {"params": st["params"], "router": st["router"], "last_test": st["last_test"],
                    "tools": {"upnpc": ports.exists(UPNPC), "natpmpc": ports.exists(NATPMPC)}}
        return out

    def _run(self, a, finish: Callable[[ExecResult], None]) -> None:
        params = ReachParams.model_validate(a.params).model_dump(exclude_none=True)
        before = self.repo.get()
        ports = self.ports()
        if before["mode"] == "port_forward" and params["mode"] != "port_forward":
            ports.unmap()
        router = ports.map(self.lan_ip) if params["mode"] == "port_forward" else None
        self.repo.put(now=self.gw.clock(), mode=params["mode"], params=params, router=router, last_test=None,
                      updated_by=a.requested_by)
        self.gw.audit.append("mesh.reach.changed", a.requested_by, a.id, {
            "before": before["mode"], "after": params["mode"], "router": (router or {}).get("state")})
        message = plan_for(params)["summary"] + " Run the live test to see each piece of the way in."
        if router is not None:
            message += " " + router["detail"]
        finish(ExecResult("succeeded", message, steps=[{"step": "mesh.reach.saved", "mode": params["mode"],
                                                        "router": (router or {}).get("state")}]))

    def turn_off(self, p: Principal) -> dict:
        """Off reduces exposure: at once, owner only, audited; the router forwards are taken away."""
        if not p.is_owner:
            raise self._deny(p, "change how this box is reached from the internet")
        before = self.repo.get()
        if before["mode"] == "port_forward":
            self.ports().unmap()
        self.repo.put(now=self.gw.clock(), mode="off", params={}, router=None, last_test=None, updated_by=p.as_dict())
        self.gw.audit.append("mesh.reach.changed", p.as_dict(), None, {"before": before["mode"], "after": "off"})
        return self.view(p)

    def test(self, p: Principal) -> dict:
        if not p.is_owner:
            raise self._deny(p, "test how this box is reached from the internet")
        st = self.repo.get()
        result = live_test(st, control_url=self.control_url(), ca_file=self.ca_file(), router=self.ports(),
                           lookup=resolve, probe=tls_probe)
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
