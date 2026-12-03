# SPDX-License-Identifier: Apache-2.0
"""The mesh in the gateway: the owner's mesh state and the coordinator client (Headscale's REST API).

Mounted by routers/net.py (CORE-NET-8, #876): GET /v1/mesh shows the mesh, PUT /v1/mesh/settings
(owner only, audited) changes the stored state below, and fabric joins hand the mesh block out.

Design: docs/architecture/NETWORKING.md §5 (enrollment), §6 (access rules), §13 (S3, S4, S7).

- The owner's mesh state (enabled, provider, control URL) is a row in the settings store (table
  mesh_state). With no row the install settings (netconf.MeshSettings) decide. With no provider
  every mesh answer says 'not set up' and names the next step (setup_view).

- HeadscaleClient speaks Headscale's REST API at a pinned version (HEADSCALE_VERSION, API prefix
  /api/v1). The endpoint and field names were read from the generated OpenAPI file at that tag
  (HEADSCALE_SWAGGER_SHA256). It talks to loopback only; Headscale is never reached over the LAN.
- MeshService mints a one-time pre-auth key only for an approved node.join (machines) or
  mesh.device.add (people's phones and laptops), expires keys, removes nodes and pushes the access
  policy rendered from OneMind roles. Every call that changes Headscale writes an audit line.
- Secrets: the API key and minted pre-auth keys are never logged, never written to the audit log
  and never shown in repr() or error messages. The caller hands a minted key to its holder once.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import logging
import os
import re
import ssl
import stat
import threading
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from ipaddress import ip_address
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit

from sqlalchemy import JSON, Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from .audit import AuditLog
from .ledger import Action, Base, iso, utc
from .store import FeatureSchema, SqlRepository

log = logging.getLogger("onemind.mesh")

# ---- pinned coordinator API ------------------------------------------------------------------
HEADSCALE_VERSION = "0.29.8"
HEADSCALE_API_PREFIX = "/api/v1"
# sha256 of gen/openapiv2/headscale/v1/headscale.swagger.json at tag v0.29.8 (read 2026-12-02): byte for byte
# the same file as at v0.29.7, so every endpoint and field name below is unchanged by the bump.
HEADSCALE_SWAGGER_SHA256 = "08f9b761ef4bf8ed763c13d7962a86025d43f53aecae164b1c35377f7bd630b7"

# ---- OneMind roles on the mesh (NETWORKING §6.1) ----------------------------------------------
TAG_HUB, TAG_WORKER, TAG_LEAF, TAG_K3S = "tag:onemind-hub", "tag:onemind-worker", "tag:onemind-leaf", "tag:onemind-k3s"
ROLE_TAGS: dict[str, tuple[str, ...]] = {
    "hub": (TAG_HUB, TAG_K3S),
    "worker": (TAG_WORKER, TAG_K3S),
    "leaf": (TAG_LEAF,),
}
# Roles the gateway may mint a join key for (§5.1). The hub enrolls itself at install over
# Headscale's local socket (§5.2); a joining machine never gets the hub's tags.
JOIN_ROLES = ("worker", "leaf")
ALL_TAGS = (TAG_HUB, TAG_WORKER, TAG_LEAF, TAG_K3S)
PERSON_GROUPS = {"owner": "group:owners", "adult": "group:adults", "guest": "group:guests"}
# Machine keys are minted under this Headscale user and carry the role tags; the tag, not the
# user, is the node's identity (the FB-3 lab enrolled the same way: --user + --tags).
MACHINES_USER = "onemind-machines"
JOIN_KEY_TTL = timedelta(minutes=15)  # §5.1
DEVICE_KEY_TTL = timedelta(minutes=10)  # §5.5
# G10: the route (and step-up operation) that gives the signed-in owner's own device its key.
OWNER_DEVICE_OP = "mesh.device_keys.create"
NODE_ID_RE = re.compile(r"^[a-z0-9]{1,32}$")
PERSON_ID_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,54}[a-z0-9])?$")
AUTH_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,128}$")
HS_ID_RE = re.compile(r"^[0-9]{1,20}$")
# States in which an action has been approved by an owner and is being carried out.
APPROVED_STATES = frozenset({"accepted", "dispatched"})
_MAX_ERROR = 300


# ---- the owner's mesh state (CORE-NET-8) ------------------------------------------------------------
SCHEMA = FeatureSchema("mesh")  # version 1 = the shape below
# Providers the gateway has a client for. Remote access is Headscale (founder decision); another
# product would be one more entry here and one more client behind the same MeshService calls.
MESH_PROVIDERS = ("headscale",)
STATE_FIELDS = ("enabled", "provider", "control_url")


class MeshStateRow(Base):
    """One row, id "box": the owner's mesh choice. No row: the install settings decide."""

    __tablename__ = "mesh_state"
    id: Mapped[str] = mapped_column(String(8), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean)
    provider: Mapped[str | None] = mapped_column(String(32), nullable=True)
    control_url: Mapped[str] = mapped_column(String(255))
    updated_by: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


@dataclass(frozen=True)
class MeshState:
    enabled: bool
    provider: str | None
    control_url: str
    saved: bool = False  # False: nobody changed it yet, these are the install settings
    updated_by: dict | None = None
    updated_at: datetime | None = None

    def values(self) -> dict:
        """The three fields an owner changes (what the audit entry records before and after)."""
        return {k: getattr(self, k) for k in STATE_FIELDS}

    def to_json(self) -> dict:
        return {**self.values(), "saved": self.saved, "updated_by": self.updated_by,
                "updated_at": iso(self.updated_at) if self.updated_at else None}


class MeshStateRepository(SqlRepository):
    def get(self) -> MeshState | None:
        with self.db.session() as s:
            r = s.get(MeshStateRow, "box")
            if r is None:
                return None
            return MeshState(enabled=r.enabled, provider=r.provider, control_url=r.control_url, saved=True,
                             updated_by=r.updated_by, updated_at=utc(r.updated_at))

    def put(self, values: dict, *, by: dict, now: datetime) -> None:
        row = {**{k: values[k] for k in STATE_FIELDS}, "updated_by": by, "updated_at": now}
        with self.db.session.begin() as s:
            s.execute(self.db.insert()(MeshStateRow).values(id="box", **row)
                      .on_conflict_do_update(index_elements=[MeshStateRow.id], set_=row))


NEXT_PICK = "Choose the mesh provider: onemind mesh settings --provider headscale --enable (owner only)."
NEXT_INSTALL = ("Install Headscale on this box: run the box installer (deploy/install.sh), which installs it and "
                "writes its key file, then restart the gateway.")
NEXT_ENABLE = "Turn the mesh on: onemind mesh settings --enable (owner only)."
# Off stops this box minting mesh keys and managing the coordinator; it does not stop the coordinator
# or disconnect anyone. Say so, so nobody turns it off believing a lost phone is cut off.
MESH_OFF_DETAIL = ("The mesh is off: this box mints no new mesh keys and no longer manages {provider}, and joins "
                   "still waiting for their mesh check were stopped. {provider} keeps running, and machines and "
                   "phones that already joined stay connected over the mesh: off does not remove them. {home}")


def setup_view(state: MeshState, installed: bool) -> dict:
    """Where the mesh stands, in plain words, with the one next step (NETWORKING §4.3: never an error).

    `installed`: the provider's pieces are on this box (Headscale's key file and the hub mesh IP)."""
    home = "This box works on your home network as before."
    if state.provider is None:
        return {"state": "not_set_up", "reason": "no_provider", "next_step": NEXT_PICK,
                "detail": f"No mesh provider is chosen, so machines and phones cannot reach this box over the mesh. {home}"}
    if not installed:
        return {"state": "not_set_up", "reason": "provider_not_installed", "next_step": NEXT_INSTALL,
                "detail": f"{state.provider.capitalize()} is chosen but not installed on this box. {home}"}
    if not state.enabled:
        return {"state": "off", "reason": "disabled", "next_step": NEXT_ENABLE, "detail": MESH_OFF_DETAIL.format(
                provider=state.provider.capitalize(), home=home)}
    return {"state": "ready", "reason": None, "next_step": None,
            "detail": f"The mesh is on ({state.provider}). Machines and phones you approve join it."}


class HeadscaleError(Exception):
    """A Headscale call failed. The message never contains the API key or a pre-auth key."""

    def __init__(self, status: int | None, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


class MeshRefused(Exception):
    """MeshService refused a request (not approved, wrong type, bad parameters)."""


@dataclass(frozen=True)
class PreAuthKey:
    id: str
    expiration: str | None
    tags: tuple[str, ...]
    used: bool
    reusable: bool
    ephemeral: bool
    key: str = field(default="", repr=False)  # the secret; empty in listings we do not need it in

    def public(self) -> dict:
        """Everything except the key, for audit lines and API responses."""
        return {"id": self.id, "expiration": self.expiration, "tags": list(self.tags), "used": self.used,
                "reusable": self.reusable, "ephemeral": self.ephemeral}


@dataclass(frozen=True)
class MeshNode:
    id: str
    name: str
    user: str | None
    tags: tuple[str, ...]
    ip_addresses: tuple[str, ...]
    online: bool
    pre_auth_key_id: str | None


# A transport sends one request and returns (status, body bytes). Tests inject a fake Headscale.
Transport = Callable[[str, str, Mapping[str, str], bytes | None, float], tuple[int, bytes]]


def urllib_transport(method: str, url: str, headers: Mapping[str, str], body: bytes | None, timeout: float):
    req = urllib.request.Request(url, data=body, method=method, headers=dict(headers))
    # No proxy handler: the coordinator is on loopback and must never be reached through a proxy.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


class _NamedHTTPS(http.client.HTTPSConnection):
    """HTTPS to a loopback address, verifying the certificate for another name (SNI + hostname)."""

    def __init__(self, host: str, port: int, *, context: ssl.SSLContext, server_name: str, timeout: float):
        super().__init__(host, port, context=context, timeout=timeout)
        self._server_name = server_name

    def connect(self) -> None:
        http.client.HTTPConnection.connect(self)
        self.sock = self._context.wrap_socket(self.sock, server_hostname=self._server_name)


def tls_transport(ca_file: Path, server_name: str) -> Transport:
    """Headscale's own TLS listener on loopback, verified against the box CA as `server_name`.

    Until onemind-edge (CORE-NET-5) terminates TLS in front of it, Headscale serves TLS itself on
    the control port (deploy/install.sh); the gateway still talks to it on 127.0.0.1 only.
    """
    ctx = ssl.create_default_context(cafile=str(ca_file))

    def transport(method: str, url: str, headers: Mapping[str, str], body: bytes | None, timeout: float):
        parts = urlsplit(url)
        conn = _NamedHTTPS(parts.hostname or "", parts.port or 443, context=ctx, server_name=server_name,
                           timeout=timeout)
        try:
            target = parts.path + (f"?{parts.query}" if parts.query else "")
            conn.request(method, target, body=body, headers=dict(headers))
            resp = conn.getresponse()
            return resp.status, resp.read()
        finally:
            conn.close()

    return transport


def _is_loopback(host: str | None) -> bool:
    if not host:
        return False
    if host == "localhost":
        return True
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return False


def read_api_key_file(path: Path) -> str:
    """The API key, from a file only its owner can read (0600 or stricter)."""
    st = path.stat()
    if stat.S_IMODE(st.st_mode) & 0o077:
        raise PermissionError(f"{path.name}: Headscale API key file must not be readable by group or others")
    key = path.read_text().strip()
    if not key:
        raise ValueError(f"{path.name}: empty Headscale API key file")
    return key


class HeadscaleClient:
    """Headscale REST client, API v1 as served by Headscale v0.29.8. Loopback only."""

    def __init__(self, base_url: str, api_key: str, *, transport: Transport = urllib_transport, timeout: float = 10.0):
        parts = urlsplit(base_url)
        if parts.scheme not in ("http", "https") or not _is_loopback(parts.hostname):
            raise ValueError("Headscale base URL must be http(s) on a loopback address")
        if not api_key:
            raise ValueError("Headscale API key is empty")
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._transport = transport
        self.timeout = timeout

    @classmethod
    def from_key_file(cls, base_url: str, key_file: Path, **kw) -> "HeadscaleClient":
        return cls(base_url, read_api_key_file(key_file), **kw)

    def __repr__(self) -> str:
        return f"HeadscaleClient({self.base_url!r}, api=v1, headscale={HEADSCALE_VERSION})"

    def _scrub(self, text: str, extra: Iterable[str] = ()) -> str:
        for secret in (self._api_key, *extra):
            if secret:
                text = text.replace(secret, "[redacted]")
        return text[:_MAX_ERROR]

    def _call(self, method: str, path: str, body: dict | None = None, query: dict | None = None,
              secrets: Iterable[str] = ()) -> dict:
        url = f"{self.base_url}{HEADSCALE_API_PREFIX}{path}"
        if query:
            url += "?" + urlencode({k: v for k, v in query.items() if v is not None})
        headers = {"Authorization": f"Bearer {self._api_key}", "Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        try:
            status, raw = self._transport(method, url, headers, data, self.timeout)
        except OSError as exc:  # connection refused, timeout: Headscale down
            raise HeadscaleError(None, f"{method} {path}: Headscale unreachable ({exc.__class__.__name__})") from None
        text = raw.decode("utf-8", "replace") if raw else ""
        if not 200 <= status < 300:
            try:
                detail = json.loads(text).get("message") or text
            except (ValueError, AttributeError):
                detail = text
            raise HeadscaleError(status, f"{method} {path}: HTTP {status}: {self._scrub(str(detail), secrets)}")
        if not text.strip():
            return {}
        try:
            out = json.loads(text)
        except ValueError:
            raise HeadscaleError(status, f"{method} {path}: response is not JSON") from None
        if not isinstance(out, dict):
            raise HeadscaleError(status, f"{method} {path}: response is not a JSON object")
        return out

    # ---- health ------------------------------------------------------------------------------
    def health(self) -> bool:
        return bool(self._call("GET", "/health").get("databaseConnectivity"))

    # ---- users -------------------------------------------------------------------------------
    def find_user(self, name: str) -> dict | None:
        users = self._call("GET", "/user", query={"name": name}).get("users") or []
        return next((u for u in users if u.get("name") == name), None)

    def create_user(self, name: str) -> dict:
        return self._call("POST", "/user", {"name": name}).get("user") or {}

    def ensure_user(self, name: str) -> tuple[str, bool]:
        """(user id, created?)."""
        user = self.find_user(name)
        if user is not None:
            return str(user["id"]), False
        return str(self.create_user(name)["id"]), True

    def list_users(self) -> list[dict]:
        return list(self._call("GET", "/user").get("users") or [])

    # ---- pre-auth keys -------------------------------------------------------------------------
    def create_preauth_key(self, user_id: str, *, tags: Iterable[str], expiration: datetime,
                           reusable: bool = False, ephemeral: bool = False) -> PreAuthKey:
        body = {"user": user_id, "reusable": reusable, "ephemeral": ephemeral,
                "expiration": iso(expiration), "aclTags": list(tags)}
        return _preauth_key(self._call("POST", "/preauthkey", body).get("preAuthKey") or {}, with_key=True)

    def expire_preauth_key(self, key_id: str) -> None:
        self._call("POST", "/preauthkey/expire", {"id": key_id})

    def list_preauth_keys(self) -> list[PreAuthKey]:
        return [_preauth_key(k, with_key=False) for k in self._call("GET", "/preauthkey").get("preAuthKeys") or []]

    # ---- nodes ---------------------------------------------------------------------------------
    def list_nodes(self) -> list[MeshNode]:
        return [_node(n) for n in self._call("GET", "/node").get("nodes") or []]

    def delete_node(self, node_id: str) -> None:
        self._call("DELETE", f"/node/{quote(node_id, safe='')}")

    def set_tags(self, node_id: str, tags: Iterable[str]) -> MeshNode:
        return _node(self._call("POST", f"/node/{quote(node_id, safe='')}/tags", {"tags": list(tags)}).get("node") or {})

    def register_pending(self, user: str, auth_id: str) -> MeshNode:
        """Approve a device waiting on Headscale's web registration page (§5.5, iOS flow)."""
        return _node(self._call("POST", "/auth/register", {"user": user, "authId": auth_id}).get("node") or {})

    # ---- policy --------------------------------------------------------------------------------
    def check_policy(self, policy: str) -> None:
        self._call("POST", "/policy/check", {"policy": policy})

    def set_policy(self, policy: str) -> None:
        self._call("PUT", "/policy", {"policy": policy})

    def get_policy(self) -> str:
        return str(self._call("GET", "/policy").get("policy") or "")


def _preauth_key(raw: dict, *, with_key: bool) -> PreAuthKey:
    return PreAuthKey(
        id=str(raw.get("id", "")),
        expiration=raw.get("expiration"),
        tags=tuple(raw.get("aclTags") or ()),
        used=bool(raw.get("used")),
        reusable=bool(raw.get("reusable")),
        ephemeral=bool(raw.get("ephemeral")),
        key=str(raw.get("key") or "") if with_key else "",
    )


def _node(raw: dict) -> MeshNode:
    pak = raw.get("preAuthKey") or {}
    user = raw.get("user") or {}
    return MeshNode(
        id=str(raw.get("id", "")),
        name=str(raw.get("givenName") or raw.get("name") or ""),
        user=user.get("name"),
        tags=tuple(raw.get("tags") or ()),
        ip_addresses=tuple(raw.get("ipAddresses") or ()),
        online=bool(raw.get("online")),
        pre_auth_key_id=str(pak["id"]) if pak.get("id") is not None else None,
    )


# ---- access policy from OneMind roles (§6) ----------------------------------------------------
@dataclass(frozen=True)
class MeshPerson:
    """A OneMind person who may own mesh devices. Agents are never mesh identities."""

    id: str
    role: str  # owner | adult | guest


def person_user(person_id: str) -> str:
    """The Headscale user of a OneMind person. Identity ids are upper-case ULIDs (usr01J...), and Headscale
    user names are kept lowercase, so the id is lowercased; ULIDs never differ by case alone."""
    pid = person_id.lower()
    if not PERSON_ID_RE.match(pid):
        raise MeshRefused("person id must be a DNS label")
    return f"person-{pid}"


def mesh_person_id(user_id: str) -> str:
    """A OneMind user id as the label of its Headscale user. User ids are usr_ plus Crockford base32 in
    upper case, so swapping "_" for "-" and lower-casing is one to one (an id that already holds a "-" is
    refused) and gives a DNS label: usr_01M8W3 -> usr-01m8w3."""
    pid = user_id.replace("_", "-").lower()
    if "-" in user_id or not PERSON_ID_RE.match(pid):
        raise MeshRefused("this account id cannot name a mesh user")
    return pid


def render_policy(people: Iterable[MeshPerson], *, owner_ssh: bool = False) -> str:
    """Headscale policy (grants) for §6.2. Deterministic: same input, same bytes.

    Machines get their identity from tags, people from their Headscale user (person-<id>) placed
    in a group by OneMind role. Apps are not mesh identities: they are reached through the hub's
    port 443 and the gateway decides per person and app (proxy.py). Anything not granted is denied.
    """
    groups: dict[str, list[str]] = {g: [] for g in PERSON_GROUPS.values()}
    for p in people:
        group = PERSON_GROUPS.get(p.role)
        if group is None:
            raise MeshRefused(f"role {p.role!r} has no mesh group")
        groups[group].append(f"{person_user(p.id)}@")
    grants = [
        {"src": ["group:owners", "group:adults"], "dst": [TAG_HUB], "ip": ["tcp:443"]},
        {"src": [TAG_WORKER, TAG_LEAF], "dst": [TAG_HUB], "ip": ["tcp:443", "tcp:7422"]},
        # 8443: app pods on a worker reach the gateway at hub.onemind.internal (the hub mesh IP) over
        # HTTPS with the box CA (H-05, ONEMIND_AGENT_URL); the pod network masquerades to the worker.
        {"src": [TAG_WORKER], "dst": [TAG_HUB], "ip": ["tcp:6443", "tcp:8443"]},
        {"src": [TAG_K3S], "dst": [TAG_K3S], "ip": ["tcp:10250", "udp:51820"]},
    ]
    if owner_ssh:  # §6.3, the approved mesh.ssh.set setting
        grants.append({"src": ["group:owners"], "dst": [TAG_K3S, TAG_LEAF], "ip": ["tcp:22"]})
    policy = {
        "groups": {g: sorted(set(m)) for g, m in sorted(groups.items())},
        # No person may claim a machine tag: only pre-auth keys set tags (§5.1, S4).
        "tagOwners": {t: [] for t in ALL_TAGS},
        "grants": grants,
        # S12, no Tailscale Inc: a client whose connectivity looks broken for 2 s probes captive portals at
        # controlplane.tailscale.com and login.tailscale.com (tailscale net/captivedetection). Headscale
        # 0.29 hands this attribute to every node, which switches the probe off (mesh-vm M-5).
        "nodeAttrs": [{"target": ["*"], "attr": ["disable-captive-portal-detection"]}],
    }
    return json.dumps(policy, indent=2, sort_keys=False) + "\n"


# ---- the service the gateway calls --------------------------------------------------------------
@dataclass(frozen=True)
class MintedKey:
    """A one-time key for its holder. `key` is shown once and never stored by the gateway."""

    key_id: str
    expiration: str | None
    tags: tuple[str, ...]
    user: str
    key: str = field(repr=False)


class MeshService:
    provider = "headscale"  # the coordinator this service drives; named in the join bundle's mesh block

    def __init__(self, client: HeadscaleClient, audit: AuditLog, clock: Callable[[], datetime]):
        self.client = client
        self.audit = audit
        self.clock = clock
        self._lock = threading.Lock()
        # Action ids a key was minted for in this process. The FABRIC join record (fabric_nodes,
        # Part 2) is the durable copy; this stops a double call within one process.
        self._minted: set[str] = set()

    # -- guards
    def _require_approved(self, action: Action, action_type: str) -> dict:
        if action.type != action_type:
            raise MeshRefused(f"action {action.id} is {action.type}, not {action_type}")
        if action.state not in APPROVED_STATES:
            raise MeshRefused(f"action {action.id} is {action.state}; only an approved action mints a key")
        d = action.decided_by or {}
        if d.get("kind") != "person" or d.get("role") != "owner":
            raise MeshRefused(f"action {action.id} was not approved by an owner")
        return d

    def _claim(self, action_id: str) -> None:
        with self._lock:
            if action_id in self._minted:
                raise MeshRefused(f"a key was already minted for action {action_id}")
            self._minted.add(action_id)

    def _release(self, action_id: str) -> None:
        with self._lock:
            self._minted.discard(action_id)

    # -- machines (§5.1)
    def mint_join_key(self, action: Action) -> MintedKey:
        """One single-use, 15-minute, role-tagged key for an approved node.join.

        Params read from the action: node_id (fabric node id) and role (worker | leaf).
        """
        decided = self._require_approved(action, "node.join")
        node_id, role = action.params.get("node_id"), action.params.get("role")
        if not isinstance(node_id, str) or not NODE_ID_RE.match(node_id):
            raise MeshRefused("node.join params.node_id must be lowercase hex/alphanumerics (max 32)")
        tags = ROLE_TAGS.get(role) if isinstance(role, str) and role in JOIN_ROLES else None
        if tags is None:
            raise MeshRefused(f"node.join params.role must be one of {list(JOIN_ROLES)}")
        self._claim(action.id)
        try:
            user_id, created = self.client.ensure_user(MACHINES_USER)
            if created:
                self.audit.append("mesh.user.created", None, action.id, {"user": MACHINES_USER})
            expires = utc(self.clock()) + JOIN_KEY_TTL
            pak = self.client.create_preauth_key(user_id, tags=tags, expiration=expires)
        except Exception as exc:
            self._release(action.id)
            self.audit.append("mesh.key.mint_failed", None, action.id,
                              {"node_id": node_id, "role": role, "reason": _reason(exc)})
            raise
        self.audit.append("mesh.key.minted", None, action.id, {
            "for": "node.join", "node_id": node_id, "role": role, "approved_by": decided.get("id"),
            "user": MACHINES_USER, **pak.public(),
        })
        return MintedKey(key_id=pak.id, expiration=pak.expiration, tags=pak.tags, user=MACHINES_USER, key=pak.key)

    # -- people's devices (§5.5)
    def mint_device_key(self, action: Action) -> MintedKey:
        """A single-use, 10-minute, untagged key in the person's own Headscale user."""
        decided = self._require_approved(action, "mesh.device.add")
        user = person_user(str(action.params.get("person_id", "")))
        self._claim(action.id)
        try:
            user_id, created = self.client.ensure_user(user)
            if created:
                self.audit.append("mesh.user.created", None, action.id, {"user": user})
            pak = self.client.create_preauth_key(user_id, tags=(), expiration=utc(self.clock()) + DEVICE_KEY_TTL)
        except Exception as exc:
            self._release(action.id)
            self.audit.append("mesh.key.mint_failed", None, action.id, {"user": user, "reason": _reason(exc)})
            raise
        self.audit.append("mesh.key.minted", None, action.id,
                          {"for": "mesh.device.add", "approved_by": decided.get("id"), "user": user, **pak.public()})
        return MintedKey(key_id=pak.id, expiration=pak.expiration, tags=(), user=user, key=pak.key)

    def issue_owner_device_key(self, owner: dict, *, label: str, platform: str, via: str) -> MintedKey:
        """G10: a key for the signed-in owner's own phone or laptop, the app being the mesh client.

        Single-use (reusable=False), 10 minutes (DEVICE_KEY_TTL), untagged, in the owner's own Headscale
        user (person-<id>, group:owners in the policy). The route has already checked the owner's session
        and the body-bound step-up (`via`), whose grant is single-use: each key costs one confirmation.
        A key Headscale hands back reusable or tagged is expired at once and nothing is returned."""
        if owner.get("kind") != "person" or owner.get("role") != "owner":
            raise MeshRefused("only an owner gets a mesh key for their own device")
        user = person_user(mesh_person_id(str(owner.get("id", ""))))
        ref = {"for": OWNER_DEVICE_OP, "approved_by": owner.get("id"), "step_up": via, "label": label,
               "platform": platform, "user": user}
        try:
            user_id, created = self.client.ensure_user(user)
            if created:
                self.audit.append("mesh.user.created", owner, None, {"user": user})
            pak = self.client.create_preauth_key(user_id, tags=(), expiration=utc(self.clock()) + DEVICE_KEY_TTL)
            if pak.reusable or pak.tags or not pak.key:
                self.client.expire_preauth_key(pak.id)
                raise HeadscaleError(None, "Headscale returned a reusable, tagged or empty key; it was expired")
        except Exception as exc:
            self.audit.append("mesh.key.mint_failed", owner, None, {**ref, "reason": _reason(exc)})
            raise
        self.audit.append("mesh.key.minted", owner, None, {**ref, **pak.public()})
        return MintedKey(key_id=pak.id, expiration=pak.expiration, tags=(), user=user, key=pak.key)

    def register_device(self, action: Action) -> MeshNode:
        """Approve a pending web registration (iOS) for the person named in an approved mesh.device.add."""
        decided = self._require_approved(action, "mesh.device.add")
        user = person_user(str(action.params.get("person_id", "")))
        auth_id = action.params.get("auth_id")
        if not isinstance(auth_id, str) or not AUTH_ID_RE.match(auth_id):
            raise MeshRefused("mesh.device.add params.auth_id is missing or malformed")
        self._claim(action.id)
        try:
            _, created = self.client.ensure_user(user)
            if created:
                self.audit.append("mesh.user.created", None, action.id, {"user": user})
            node = self.client.register_pending(user, auth_id)
        except Exception as exc:
            self._release(action.id)
            self.audit.append("mesh.device.register_failed", None, action.id, {"user": user, "reason": _reason(exc)})
            raise
        self.audit.append("mesh.device.registered", None, action.id,
                          {"approved_by": decided.get("id"), "user": user, "mesh_node_id": node.id, "name": node.name})
        return node

    def expire_key(self, key_id: str, *, reason: str, action_id: str | None = None,
                   principal: dict | None = None) -> None:
        """Expire a key that was not used in time, or whose join was cancelled."""
        if not HS_ID_RE.match(key_id):
            raise MeshRefused("pre-auth key id must be numeric")
        self.client.expire_preauth_key(key_id)
        self.audit.append("mesh.key.expired", principal, action_id, {"key_id": key_id, "reason": reason})

    def abandon_join(self, key_id: str, *, reason: str, action_id: str | None = None) -> list[str]:
        """A join that can no longer be bind-checked (the owner turned the mesh off while it ran):
        expire its key and take any machine that already used it off the mesh, unchecked as it is.
        Removal only reduces reach (§5.3). Returns the removed mesh node ids."""
        self.expire_key(key_id, reason=reason, action_id=action_id)
        removed = []
        for node in self.client.list_nodes():
            if node.pre_auth_key_id == key_id:
                self.remove_node(node.id, reason=reason, action_id=action_id)
                removed.append(node.id)
        return removed

    def check_join(self, key_id: str, node_id: str, role: str) -> MeshNode | None:
        """§5.1 bind check: the node that used our key has the expected name and exactly the role tags.

        Returns the node when it matches, None when no node used the key yet. A node that used the
        key but does not match is deleted, audited, and MeshRefused is raised.
        """
        node = next((n for n in self.client.list_nodes() if n.pre_auth_key_id == key_id), None)
        if node is None:
            return None
        want_tags, want_name = set(ROLE_TAGS.get(role, ())), f"node-{node_id}"
        if set(node.tags) != want_tags or node.name != want_name:
            self.client.delete_node(node.id)
            self.audit.append("mesh.node.rejected", None, None, {
                "mesh_node_id": node.id, "key_id": key_id, "expected_name": want_name, "name": node.name,
                "expected_tags": sorted(want_tags), "tags": sorted(node.tags),
            })
            raise MeshRefused(f"mesh node {node.id} does not match join of {node_id}; deleted")
        self.audit.append("mesh.node.bound", None, None,
                          {"mesh_node_id": node.id, "node_id": node_id, "role": role, "ips": list(node.ip_addresses)})
        return node

    def remove_node(self, mesh_node_id: str, *, reason: str, principal: dict | None = None,
                    action_id: str | None = None) -> None:
        """Removal only reduces reach, so it is audited but needs no approval (§5.3, §5.5)."""
        if not HS_ID_RE.match(mesh_node_id):
            raise MeshRefused("mesh node id must be numeric")
        self.client.delete_node(mesh_node_id)
        self.audit.append("mesh.node.removed", principal, action_id, {"mesh_node_id": mesh_node_id, "reason": reason})

    def set_role(self, mesh_node_id: str, role: str, *, action_id: str | None = None) -> MeshNode:
        if not HS_ID_RE.match(mesh_node_id) or role not in JOIN_ROLES:  # worker <-> leaf (§5.2)
            raise MeshRefused("bad mesh node id or role")
        node = self.client.set_tags(mesh_node_id, ROLE_TAGS[role])
        self.audit.append("mesh.node.retagged", None, action_id,
                          {"mesh_node_id": mesh_node_id, "role": role, "tags": list(ROLE_TAGS[role])})
        return node

    def push_policy(self, people: Iterable[MeshPerson], *, owner_ssh: bool = False,
                    action_id: str | None = None) -> str:
        """Render, check, then apply. A policy Headscale rejects is not applied (alert mesh.policy_rejected).

        Returns the sha256 of the applied policy.
        """
        policy = render_policy(people, owner_ssh=owner_ssh)
        digest = hashlib.sha256(policy.encode()).hexdigest()
        try:
            self.client.check_policy(policy)
        except HeadscaleError as exc:
            self.audit.append("mesh.policy_rejected", None, action_id, {"sha256": digest, "reason": _reason(exc)})
            raise
        self.client.set_policy(policy)
        self.audit.append("mesh.policy.applied", None, action_id, {"sha256": digest, "owner_ssh": owner_ssh})
        return digest


def _reason(exc: Exception) -> str:
    # HeadscaleError messages are already scrubbed; other exceptions are named, not printed.
    return exc.message if isinstance(exc, HeadscaleError) else exc.__class__.__name__


def write_secret_file(path: Path, value: str) -> None:
    """Write a 0600 file atomically (for handing a key file to a local process)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, value.encode())
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(tmp, path)
