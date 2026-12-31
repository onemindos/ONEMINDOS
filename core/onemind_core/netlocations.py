# SPDX-License-Identifier: Apache-2.0
"""Network locations: another NAS's share, mounted read-only on this box (#718, item 303).

Debian does the work: `mount.cifs` (cifs-utils) and `mount.nfs` (nfs-common), run by the NAS mount manager of
`onemindd storage serve` (internal/storage/netmount) behind the storage socket. The gateway decides, records and
shows. It never runs a program, never mounts anything itself and never looks for a NAS on the network.

How a connection happens:
1. An owner types a host, a share and a protocol (SMB3 or NFSv4). An SMB user name and password arrive sealed in the
   browser. All of it is held in this process's memory only (`Proposal`) and dropped when the request ends.
2. The request is a `storage.network.connect` action. Actions, their events and the audit log are read by guests, agents
   and other people of the box, so its only param is a keyed tag over the owner, a new single-use mount id, the
   protocol, host, share and access. Nobody can guess a name from the tag. It never covers the user name or password.
3. The owner who asked reads the exact target at GET .../requests/{action_id}, then approves with their passkey. The
   approval names the fingerprint of the tag, so of exactly that target. Without that read it is refused. Owner, tag
   and target are checked again at approval and again right before the one PUT to the manager.
4. What the page shows is read back from the manager each time. No answer is "unknown", never "connected".

Why a mount id is used once: the manager reports an id, a protocol and an access, but not which host or share an id
stands for. The gateway sends one approved target under one fresh id and never sends that id again, so the id is the
target's generation. After the storage service restarts it no longer knows what it mounted: such a mount is
"unproven" here and can only be disconnected.

What is withheld, and why (`LIMITS`): a password sent to a machine that cannot prove who it is can be attacked by that
machine. So nothing is asked, approved or sent unless the manager says that this protocol proves the server
(`smb_server_identity`, `nfs_server_identity`). The manager in this repo says it does not, so it connects nothing yet.
Writing and showing the files in Files are withheld too: nothing binds a Files root to one mount generation.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import logging
import re
import threading
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import DateTime, String, delete, select, update
from sqlalchemy.orm import Mapped, mapped_column

from .actions import FeatureAction, feature_plan
from .appsecrets.api import SealedInput
from .appsecrets.crypto import SealedInputError, StoreKey, sealed_context
from .auth import Principal
from .context import Gateway
from .errors import ApiError
from .executors import ExecResult
from .jsonbody import JsonBody
from .ledger import Action, Base, iso
from .storage import StorageClient, StorageSettings, StorageTimeout, StorageUnavailable
from .store import FeatureSchema, SqlRepository

log = logging.getLogger("onemind.netlocations")
SCHEMA = FeatureSchema("storage_network")

CONNECT = "storage.network.connect"
SEAL_CONTEXT = "storage:network"  # the colon keeps it outside every Market app id
ACCESS = "ro"
MAX_LOCATIONS = 8
# The manager may run two 60 s mounts and their clean-up for one call (internal/storage/netmount/host.go).
CHANGE_TIMEOUT_S = 150.0
ID_RE = r"^net-[0-9a-f]{32}$"

LIMITS = [
    "The box connects a NAS only when it can prove which machine answers. Neither SMB nor NFS gives that proof here yet, "
    "so another machine on the network could pose as the NAS.",
    "Read-only. Writing is not offered.",
    "Not shown in Files yet. Files has no check that ties a folder to one exact connection.",
    "An SMB password is not kept. After the box restarts, disconnect the location and connect it again.",
]
NO_IDENTITY = ("The box cannot prove which machine answers at a NAS's address yet, so it sends no password and connects "
               "nothing.")

# ---- what the owner typed ------------------------------------------------------------------------------------
# The same rules as netmount.Spec.Validate, and stricter where a name could mean something else to the resolver.
_LABEL = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?")
_SMB_PART = re.compile(r'[^\\/:*?"<>|,=\x00-\x1f\x7f]{1,80}')
_NFS_PART = re.compile(r"[A-Za-z0-9._@+ -]{1,255}")
_USER = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]{0,63}\\)?[A-Za-z0-9._@-]{1,64}")
_GUESTS = frozenset({"guest", "anonymous", "nobody"})
_SYSTEM_EXPORTS = ("/etc", "/proc", "/sys", "/dev", "/boot", "/root", "/run", "/usr", "/bin", "/sbin", "/lib",
                   "/lib64", "/var/lib", "/var/run")


def _bad(message: str, reason: str) -> ApiError:
    return ApiError(422, "conflict", message, reason=reason)  # never quotes what was typed


def normal_host(value: str) -> str:
    host = value.strip().lower().removesuffix(".")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None:
        if ip.version != 4:
            raise _bad("Use the NAS's name instead of an IPv6 address.", "ipv6_literal")
        if ip.is_unspecified or ip.is_multicast or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise _bad("That address cannot be a NAS.", "invalid_host")
        return str(ip)
    labels = host.split(".")
    if not host or len(host) > 253 or not all(_LABEL.fullmatch(x) for x in labels):
        raise _bad("Type only the NAS's name or IPv4 address, without smb://, slashes or a port.", "invalid_host")
    # "2130706433" and "0x7f.1" pass as names, but a resolver reads them as addresses (here: this box itself).
    if labels[-1] == "localhost" or re.fullmatch(r"[0-9]+|0x[0-9a-f]*", labels[-1]):
        raise _bad("That address cannot be a NAS.", "invalid_host")
    return host


def normal_share(protocol: str, value: str) -> str:
    if not value.isprintable():
        raise _bad("The share name is not valid.", "invalid_share")
    if protocol == "smb":
        parts = value.strip("/").split("/")
        if not all(_SMB_PART.fullmatch(p) and p == p.strip() and p not in (".", "..") for p in parts):
            raise _bad("Type only the share name, for example Photos or Photos/2026.", "invalid_share")
        if parts[0].endswith("$"):
            raise _bad("Admin and hidden shares (names ending in $) are never mounted.", "system_share")
        return "/".join(parts)
    if not value.startswith("/") or not value.strip("/"):
        raise _bad("Name an export folder that starts with /, not the root of the NAS.", "system_share")
    parts = value[1:].removesuffix("/").split("/")
    if not all(_NFS_PART.fullmatch(p) and p == p.strip() and p not in (".", "..") for p in parts):
        raise _bad("The export path is not valid.", "invalid_share")
    clean = "/" + "/".join(parts)
    if any(clean == s or clean.startswith(s + "/") for s in _SYSTEM_EXPORTS):
        raise _bad("System folders of the NAS are never mounted.", "system_share")
    return clean


@dataclass(frozen=True)
class Credential:
    """An SMB sign-in, in memory only. Its repr shows nothing."""

    user: str = field(repr=False)
    password: str = field(repr=False)

    def same(self, other: Credential | None) -> bool:
        def packed(c: Credential) -> bytes:
            return f"{c.user}\0{c.password}".encode("utf-8", "surrogatepass")

        return other is not None and hmac.compare_digest(packed(self), packed(other))


@dataclass(frozen=True)
class Proposal:
    """What one request would connect, in memory only until the request ends. Its repr shows nothing."""

    location_id: str = field(repr=False)  # the single-use mount id
    owner_id: str = field(repr=False)
    protocol: str = field(repr=False)
    host: str = field(repr=False)
    share: str = field(repr=False)
    credential: Credential | None = field(repr=False)
    shown: bool = field(default=False, repr=False)  # the owner read the exact target

    def target(self) -> dict[str, str]:
        return {"protocol": self.protocol, "host": self.host, "share": self.share, "access": ACCESS}

    def valid(self) -> bool:
        try:
            return normal_host(self.host) == self.host and normal_share(self.protocol, self.share) == self.share \
                and re.fullmatch(ID_RE, self.location_id) is not None
        except ApiError:
            return False


def same_share(protocol: str, one: str, other: str) -> bool:
    return one.casefold() == other.casefold() if protocol == "smb" else one == other


# ---- API models ----------------------------------------------------------------------------------------------
class NetworkLocationConnectRequest(JsonBody):
    model_config = ConfigDict(extra="forbid")
    protocol: Literal["smb", "nfs"]
    host: str = Field(min_length=1, max_length=254, description="The NAS's name or IPv4 address, typed by the owner")
    share: str = Field(min_length=1, max_length=1024, description="SMB: share or share/folder. NFS: /export/path")
    sealed: SealedInput | None = Field(default=None, description="SMB only: {values: {smb: {user, password}}} sealed "
                                       "to GET /v1/secrets/public-key for storage:network")


class NetworkLocationDisconnectRequest(JsonBody):
    model_config = ConfigDict(extra="forbid")
    generation: str = Field(pattern=r"^sha256:[0-9a-f]{64}$", description="The generation the owner is looking at")


class NetworkLocationRequest(BaseModel):
    """The exact target of one waiting request, for the owner who asked. Never a user name or a password."""

    action_id: str
    plan_sha256: str = Field(description="The fingerprint an approval of exactly this target names")
    protocol: Literal["smb", "nfs"]
    host: str
    share: str
    access: Literal["ro"]


class NetworkProtocol(BaseModel):
    protocol: Literal["smb", "nfs"]
    available: bool
    message: str | None = None


LocationState = Literal["connecting", "connected", "lost", "unproven", "unknown", "uncertain", "disconnecting",
                        "failed", "disconnected"]


class NetworkLocation(BaseModel):
    id: str
    generation: str = Field(description="Fingerprint of the approved plan, which stands for this protocol, host, share, access and id")
    protocol: Literal["smb", "nfs"]
    host: str
    share: str
    access: Literal["ro"]
    state: LocationState
    message: str
    reason: str | None = None
    can_disconnect: bool
    action_id: str
    checked_at: str | None = Field(description="When the box answered for this location; null when it did not")
    confirmed_at: str | None = Field(description="When the box last confirmed this exact connection")


class NetworkLocations(BaseModel):
    enabled: bool
    available: bool
    message: str | None = None
    protocols: list[NetworkProtocol]
    limits: list[str]
    locations: list[NetworkLocation]


# ---- the table: metadata only, never a user name or a password ------------------------------------------------
class NetworkLocationRow(Base):
    __tablename__ = "storage_network_locations"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # the single-use mount id
    generation: Mapped[str] = mapped_column(String(71))
    protocol: Mapped[str] = mapped_column(String(3))
    host: Mapped[str] = mapped_column(String(253))
    share: Mapped[str] = mapped_column(String(1024))
    action_id: Mapped[str] = mapped_column(String(36))
    # connecting | active | uncertain | disconnecting | failed | disconnected
    state: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


ENDED = ("failed", "disconnected")


class LocationRepository(SqlRepository):
    def all(self) -> list[NetworkLocationRow]:
        with self.db.session() as s:
            rows = list(s.scalars(select(NetworkLocationRow).order_by(NetworkLocationRow.created_at, NetworkLocationRow.id)))
            s.expunge_all()
            return rows

    def get(self, location_id: str) -> NetworkLocationRow | None:
        with self.db.session() as s:
            row = s.get(NetworkLocationRow, location_id)
            if row is not None:
                s.expunge(row)
            return row

    def add(self, row: NetworkLocationRow) -> None:
        """The new attempt replaces ended ones for the same target; a live one is never touched."""
        with self.db.session.begin() as s:
            s.execute(delete(NetworkLocationRow).where(
                NetworkLocationRow.protocol == row.protocol, NetworkLocationRow.host == row.host,
                NetworkLocationRow.share == row.share, NetworkLocationRow.state.in_(ENDED)))
            s.add(row)

    def move(self, location_id: str, frm: tuple[str, ...], state: str, **values: Any) -> bool:
        with self.db.session.begin() as s:
            done = s.execute(update(NetworkLocationRow).where(
                NetworkLocationRow.id == location_id, NetworkLocationRow.state.in_(frm)).values(state=state, **values))
            return done.rowcount == 1


# ---- what the manager's refusals mean --------------------------------------------------------------------------
# Only these say for certain that nothing is mounted. Any other answer to a PUT leaves the result uncertain. The
# gateway shows its own words, so no text from the box or the NAS reaches the page, the ledger or the audit log.
CLEAN = {
    "auth_failed": "The NAS refused the user name or password.",
    "share_not_found": "The NAS has no share or export by that name.",
    "protocol_refused": "The box and the NAS could not agree on SMB 3 or NFS 4. Older versions are refused.",
    "unreachable": "The box could not reach the NAS. The NAS, the network between them or the box may be the cause.",
    "name_not_found": "The box could not look up that name. Check the name, or use the NAS's IPv4 address.",
    "box_blocked": "The box's own settings stopped the connection. The NAS was not asked.",
    "client_missing": "This box has no client for that protocol.",
    "creds_not_tmpfs": "The box could not keep the password in memory only, so it did not connect.",
    "mountpoint_not_empty": "The folder for this location is not empty on the box, so it did not connect.",
    "invalid_host": "The box refused the host.",
    "ipv6_literal": "The box refused the host.",
    "invalid_share": "The box refused the share name.",
    "system_share": "The box refused a system share.",
    "guest_refused": "Guest access is refused.",
    "invalid_user": "The box refused the user name.",
    "invalid_password": "The box refused the password's format.",
}
WORDS = {
    "connecting": "Connecting now.",
    "connected": "Connected, read-only. The box could list the share when it was last checked.",
    "unproven": "Something is mounted here, but the box's storage service restarted and cannot say which share it is. "
                "Disconnect it, then connect again.",
    "unknown": "The box did not answer, so the state is not known.",
    "box_busy": "The box still waits for other shares and did not look at this one, so its state is not known.",
    "uncertain": "The box did not confirm the last change. Disconnect to be sure that nothing stays connected.",
    "disconnecting": "Disconnecting now.",
    "disconnected": "Disconnected. Programs on the box that already had a file open may keep it until they close it.",
}
LOST = {
    "unreachable": "The box gets no answer from the share. The NAS, the network or the box may be the cause. OneMind does not use a folder on the box in its place.",
    "read_refused": "The box may no longer read this share. OneMind does not use a folder on the box in its place.",
    "not_mounted": "The share is no longer connected, for example after a restart. OneMind does not use a folder on "
                   "the box in its place. Disconnect it, then connect again.",
}


class NetworkLocationService:
    """The gateway side: requests, the approved connect, live readback and disconnect."""

    def __init__(self, gw: Gateway, key: StoreKey,
                 client: StorageClient | None = None, changer: StorageClient | None = None):
        self.gw = gw
        self.cfg: StorageSettings = gw.settings.section(StorageSettings)
        self.key = key  # opens the sealed sign-in and makes the target's tag
        self.client = client or StorageClient(self.cfg.socket, self.cfg.timeout_s)
        self.changer = changer or StorageClient(self.cfg.socket, CHANGE_TIMEOUT_S)
        self.repo = LocationRepository(gw.db)
        self._held: dict[str, Proposal] = {}  # target tag -> what was asked, until its action ends
        self._busy: set[str] = set()  # ids this process is changing now
        self._lock = threading.Lock()  # guards _held and _busy
        # One pool for every reader, so many open pages never add threads. A dead NAS takes seconds to answer.
        self._pool = ThreadPoolExecutor(max_workers=MAX_LOCATIONS, thread_name_prefix="netlocations")
        self._claim = threading.Lock()  # one approved connect checks and reserves its target at a time

    def register(self) -> None:
        # owner_passkey: only the owner who asked approves, with a passkey; no agent, rule or automation can.
        self.gw.actions.register_type(CONNECT, FeatureAction(
            "sensitive", self._run, frozenset({"person"}), check=self._recheck, release=self._release,
            owner_passkey=True, bind_plan=True, background=True))
        self.gw.on_shutdown(lambda: self._pool.shutdown(wait=False, cancel_futures=True))

    def _tag(self, owner_id: str, location_id: str, target: dict[str, str]) -> str:
        """The keyed tag that stands for one exact target in everything others can read. The mount id is new for every
        request, so the same share never gives the same tag twice."""
        return self.key.fingerprint("network location v1", owner_id, location_id, target["protocol"], target["host"],
                                    target["share"], target["access"])

    def _proposal(self, tag: object) -> Proposal | None:
        """What the tag stands for, or None when it is gone. The tag is checked again by the caller."""
        with self._lock:
            return self._held.get(tag) if isinstance(tag, str) else None

    def _exact(self, tag: object, held: Proposal) -> bool:
        return isinstance(tag, str) and hmac.compare_digest(tag, self._tag(held.owner_id, held.location_id, held.target()))

    # ---- the manager ---------------------------------------------------------------------------------------
    def _manager(self) -> tuple[dict[str, str | None], str | None]:
        """({protocol: None when it can be used, else why not}, why the whole service cannot be used)."""
        if not self.cfg.enabled:
            why = "The storage service is off on this box."
        else:
            try:
                status, doc = self.client.call("GET", "/v1/netmounts")
            except (StorageUnavailable, StorageTimeout):
                why = "The storage service on this box does not answer."
            else:
                if status == 200 and isinstance(doc, dict) and isinstance(doc.get("available"), bool):
                    out: dict[str, str | None] = {}
                    for protocol, package in (("smb", "cifs-utils"), ("nfs", "nfs-common")):
                        key = f"{protocol}_unavailable"
                        usable = key in doc and doc[key] is None
                        if not usable:
                            out[protocol] = f"This box cannot use it now (Debian package {package})."
                        else:  # anything but a clear yes is a no
                            out[protocol] = None if doc.get(f"{protocol}_server_identity") is True else NO_IDENTITY
                    return out, None
                why = "The storage service on this box does not offer network locations."
        return {"smb": why, "nfs": why}, why

    def _probe(self, location_id: str) -> dict | None:
        """The manager's live answer about one id, or None when there is none that can be trusted."""
        try:
            status, doc = self.client.call("GET", f"/v1/netmounts/{location_id}")
        except (StorageUnavailable, StorageTimeout):
            return None
        if status != 200 or not isinstance(doc, dict) or doc.get("id") != location_id \
                or doc.get("state") not in ("mounted", "failing", "unmounted") \
                or doc.get("reason") == "mount_state_unknown":
            return None
        return doc

    # ---- reads ------------------------------------------------------------------------------------------------
    def view(self) -> dict:
        protocols, why = self._manager()
        rows = self.repo.all()
        live = [r for r in rows if r.state not in ENDED]
        read = dict(zip((r.id for r in live), self._pool.map(lambda r: self._reading(r, why is None), live), strict=True))
        shown = [read.get(r.id) or self._reading(r) for r in rows]  # an ended one asks the box nothing
        return {"enabled": self.cfg.enabled, "available": any(v is None for v in protocols.values()), "message": why,
                "protocols": [{"protocol": p, "available": v is None, "message": v} for p, v in protocols.items()],
                "limits": LIMITS, "locations": shown}

    def _reading(self, row: NetworkLocationRow, reachable: bool = True) -> dict:
        state, reason, checked, confirmed = row.state, row.reason, None, row.confirmed_at
        with self._lock:
            busy = row.id in self._busy
        if state == "failed":
            message = CLEAN.get(reason or "", "The request did not start. Nothing was connected.")
        elif state == "disconnected":
            message = WORDS["disconnected"]
        elif busy:
            state = "disconnecting" if state == "disconnecting" else "connecting"
            message = WORDS[state]
        else:
            settled = state == "active"
            got = self._probe(row.id) if reachable else None
            now = self.gw.clock()
            checked = now if got is not None else None
            if got is None:
                state = "unknown"
            elif got["state"] == "mounted":
                if got.get("protocol") == row.protocol and got.get("access") == ACCESS:
                    # Only this gateway's one approved PUT gives an id its protocol and access.
                    if self.repo.move(row.id, (row.state,), "active", confirmed_at=now, reason=None):
                        state, confirmed, reason = "connected", now, None
                    else:
                        state = "unknown"  # changed while it was read: the next read tells
                else:
                    state = "unproven"
            elif not settled:
                state = "uncertain"
            elif got["state"] == "unmounted" or got.get("reason") in LOST:
                state = "lost"
                reason = "not_mounted" if got["state"] == "unmounted" else got["reason"]
            else:  # the box did not look at the share, or gave a reason this gateway does not know
                state, checked = "unknown", None
                reason = "box_busy" if got.get("reason") == "box_busy" else None
            message = LOST[reason] if state == "lost" else WORDS["box_busy" if reason == "box_busy" else state]
        return {"id": row.id, "generation": row.generation, "protocol": row.protocol, "host": row.host,
                "share": row.share, "access": ACCESS, "state": state, "message": message, "reason": reason,
                "can_disconnect": row.state not in ENDED and not busy, "action_id": row.action_id,
                "checked_at": iso(checked) if checked else None, "confirmed_at": iso(confirmed) if confirmed else None}

    # ---- request ------------------------------------------------------------------------------------------------
    def _credential(self, req: NetworkLocationConnectRequest) -> Credential | None:
        if req.protocol == "nfs":
            if req.sealed is not None:
                raise _bad("NFS uses the box's address, not a user name and password.", "nfs_no_credentials")
            return None
        if req.sealed is None:
            raise _bad("An SMB share needs its own user name and password. Guest access is refused.", "guest_refused")
        try:
            doc = json.loads(self.key.open_sealed(req.sealed.model_dump(exclude_none=True), sealed_context(SEAL_CONTEXT)))
            user, password = doc["values"]["smb"]["user"], doc["values"]["smb"]["password"]
        except (SealedInputError, KeyError, TypeError, ValueError):
            raise _bad("The sealed sign-in could not be opened. Enter it again.", "sealed_invalid") from None
        if not isinstance(user, str) or not _USER.fullmatch(user):
            raise _bad("The user name is not valid.", "invalid_user")
        if user.rsplit("\\", 1)[-1].lower() in _GUESTS or not password:
            raise _bad("An SMB share needs its own user name and password. Guest access is refused.", "guest_refused")
        if not isinstance(password, str) or len(password.encode("utf-8", "surrogatepass")) > 256 \
                or any(c in password for c in "\0\r\n"):
            raise _bad("The password may not contain line breaks and is at most 256 bytes.", "invalid_password")
        return Credential(user, password)

    def request(self, p: Principal, req: NetworkLocationConnectRequest, idem: str) -> tuple[dict, bool]:
        host, share = normal_host(req.host), normal_share(req.protocol, req.share)
        if (why := self._capability_refusal(req.protocol)) is not None:
            raise ApiError(409, "policy_refused", why)
        cred = self._credential(req)
        key = "netlocation:" + hashlib.sha256(f"{p.id}\0{idem}".encode()).hexdigest()
        target = {"protocol": req.protocol, "host": host, "share": share, "access": ACCESS}
        old = self.gw.actions.repo.get_by_idempotency_key(key)
        if old is not None:
            return self._replay(p, self.gw.actions.expire_if_due(old), target, cred), False
        if (why := self._location_conflict(target)) is not None:
            raise ApiError(409, "policy_refused", why)
        location_id = "net-" + uuid.uuid4().hex
        tag = self._tag(p.id, location_id, target)
        self.gw.actions.sweep_expired()  # an expired request no longer waits; it takes _lock, so before it
        with self._lock:  # looked at and kept in one step, so two requests for one share never both wait
            if any(h.protocol == req.protocol and h.host == host and same_share(h.protocol, h.share, share)
                   for h in self._held.values()):
                raise ApiError(409, "conflict", "A request for this share is already waiting. Approve or deny it in "
                               "Approvals first.", reason="already_waiting")
            if len(self._held) >= MAX_LOCATIONS:
                raise ApiError(409, "conflict", "Too many requests are waiting. Approve or deny them in Approvals first.",
                               reason="too_many_waiting")
            self._held[tag] = Proposal(location_id, p.id, req.protocol, host, share, cred)
        try:
            action, created = self.gw.actions.request_feature(
                p, CONNECT, {"target": tag}, idempotency_key=key,
                expires_at=self.gw.clock() + timedelta(hours=1), pending_cap=True)
        except BaseException:
            self._drop(tag)
            raise
        if not created:  # the same key was filed by another call meanwhile; only that one counts
            self._drop(tag)
        return action, created

    def _replay(self, p: Principal, old: Action, target: dict[str, str], cred: Credential | None) -> dict:
        """A repeat files nothing and never swaps the sign-in."""
        other = ApiError(409, "conflict", "this request was already used for something else; start again")
        if old.type != CONNECT or not old.is_from(p):
            raise other
        tag = old.params.get("target")
        held = self._proposal(tag)
        if held is not None:
            if held.target() != target or not self._exact(tag, held) \
                    or (cred is not None and not cred.same(held.credential)):
                raise other
            return self.gw.actions.get(old.id)
        for row in self.repo.all():
            if row.action_id == old.id and tag == self._tag(p.id, row.id, target):
                return self.gw.actions.get(old.id)
        # Denied, expired, or lost with a restart: nothing left can say what it was for.
        raise ApiError(409, "conflict", "That request is over. Ask again to start a new one.", reason="request_over")

    def preview(self, p: Principal, action_id: str) -> dict:
        """The exact target of a waiting request, for the same owner only. Reading it is what lets it be approved."""
        a = self.gw.actions.repo.get(action_id)
        if a is not None and a.type == CONNECT and a.is_from(p):
            a = self.gw.actions.expire_if_due(a)
        if a is None or a.type != CONNECT or not a.is_from(p) or a.state != "awaiting_approval":
            raise ApiError(404, "not_found", "no such waiting request")
        tag = a.params.get("target")
        with self._lock:
            held = self._held.get(tag) if isinstance(tag, str) else None
            if held is None or held.owner_id != p.id or not held.valid() or not self._exact(tag, held):
                raise ApiError(409, "stale_precondition",
                               "The exact target is gone. Deny this request and connect again.", reason="request_over")
            self._held[tag] = replace(held, shown=True)
        return {"action_id": a.id, "plan_sha256": a.plan_sha256, **held.target()}

    def _capability_refusal(self, protocol: str) -> str | None:
        protocols, _ = self._manager()
        return protocols.get(protocol, "Unknown protocol.")

    def _location_conflict(self, target: dict) -> str | None:
        live = [r for r in self.repo.all() if r.state not in ENDED]
        for r in live:
            if r.protocol == target["protocol"] and r.host == target["host"] and same_share(r.protocol, r.share, target["share"]):
                return "This location is already in the list. Disconnect it first, then connect again."
        if len(live) >= MAX_LOCATIONS:
            return f"This box connects at most {MAX_LOCATIONS} network locations."
        return None

    # ---- approval and the one PUT ----------------------------------------------------------------------------
    def _drop(self, tag: object) -> None:
        with self._lock:
            if isinstance(tag, str):
                self._held.pop(tag, None)

    def _release(self, a: Action) -> None:
        self._drop(a.params.get("target"))

    def _is_owner_now(self, person_id: str | None) -> bool:
        """The live role: a removed or demoted owner's request does nothing."""
        return any(source().get(person_id) == "owner" for source in self.gw.people_sources)

    def _recheck(self, a: Action) -> str | None:
        if not self._is_owner_now(a.requested_by.get("id")):
            return "The person who asked is no longer an owner."
        tag = a.params.get("target")
        held = self._proposal(tag)
        if held is None:
            return "The target and the password were only in memory and are gone. Deny this request and connect again."
        if set(a.params) != {"target"} or held.owner_id != a.requested_by.get("id") or not held.valid() \
                or not self._exact(tag, held):
            return "The request does not match its target. Deny this request and connect again."
        if not held.shown:
            return "Open this request and read the exact NAS and share first."
        if self.repo.get(held.location_id) is not None:
            return "This request was already used."
        return self._capability_refusal(held.protocol) or self._location_conflict(held.target())

    def _dispatch_refusal(self, tag: str, held: Proposal) -> str | None:
        # The manager read can wait, so read the live owner and proposal after it returns.
        if (why := self._capability_refusal(held.protocol)) is not None:
            return why
        if not self._is_owner_now(held.owner_id):
            return "The person who asked is no longer an owner."
        if self._proposal(tag) is not held or not held.valid() or not self._exact(tag, held):
            return "The request is over."
        return None

    def _run(self, a: Action, finish: Callable[[ExecResult], None]) -> None:
        outcome, message = "outcome_unknown", WORDS["uncertain"]
        tag = a.params.get("target")
        held = self._proposal(tag)
        try:
            outcome, message = self._connect(a)
        except Exception as exc:  # never the exception's text: it could hold part of the request
            log.error("connecting a network location failed (action %s): %s", a.id, type(exc).__name__)
            if held is not None:
                self.repo.move(held.location_id, ("connecting",), "uncertain")
        finally:
            self._drop(tag)
            if held is not None:
                with self._lock:
                    self._busy.discard(held.location_id)
        finish(ExecResult(outcome, message))

    def _connect(self, a: Action) -> tuple[str, str]:
        saved, owner = self.gw.actions.repo.get(a.id), a.requested_by.get("id")
        if saved is None or saved.decided_by != {"id": owner, "role": "owner", "kind": "person"} \
                or saved.params != a.params or a.plan_sha256 is None or saved.plan_sha256 != a.plan_sha256 \
                or feature_plan(CONNECT, a.params)[1] != a.plan_sha256:
            return "failed", "The approval does not match this exact target. Nothing was connected."
        # Checked and reserved in one step, so two approvals for one share never both run.
        tag = a.params["target"]
        with self._claim:
            if (why := self._recheck(a)) is not None:
                return "failed", f"{why} Nothing was connected."
            held = self._proposal(tag)
            if held is None or not self._exact(tag, held):
                return "failed", "The request is over. Nothing was connected."
            location_id = held.location_id
            before = self._probe(location_id)
            if before is None or before["state"] != "unmounted":
                return "failed", "The box could not confirm that this location is free. Nothing was connected."
            if (why := self._dispatch_refusal(tag, held)) is not None:
                return "failed", f"{why} Nothing was connected."
            with self._lock:
                self._busy.add(location_id)
            self.repo.add(NetworkLocationRow(
                id=location_id, generation=a.plan_sha256, protocol=held.protocol, host=held.host, share=held.share,
                action_id=a.id, state="connecting", created_at=self.gw.clock()))
        if (why := self._dispatch_refusal(tag, held)) is not None:
            self.repo.move(location_id, ("connecting",), "failed", reason="not_sent")
            return "failed", f"{why} Nothing was connected."
        spec = held.target()
        if held.credential is not None:
            spec |= {"user": held.credential.user, "password": held.credential.password}
        try:
            status, doc = self.changer.call("PUT", f"/v1/netmounts/{location_id}", spec)
        except StorageUnavailable:
            self.repo.move(location_id, ("connecting",), "failed", reason="not_sent")
            return "failed", "The storage service does not answer. Nothing was sent."
        except StorageTimeout:
            self.repo.move(location_id, ("connecting",), "uncertain")
            return "outcome_unknown", WORDS["uncertain"]
        doc = doc if isinstance(doc, dict) else {}
        reason = doc.get("reason")
        if status == 409 and isinstance(reason, str) and reason in CLEAN:
            self.repo.move(location_id, ("connecting",), "failed", reason=reason)
            return "failed", CLEAN[reason]
        after = self._probe(location_id) if status == 200 else None  # the receipt alone is not the proof
        if after is not None and after["state"] == "mounted" and after.get("protocol") == held.protocol \
                and after.get("access") == ACCESS:
            self.repo.move(location_id, ("connecting",), "active", confirmed_at=self.gw.clock())
            return "succeeded", "Connected, read-only."
        self.repo.move(location_id, ("connecting",), "uncertain")
        return "outcome_unknown", WORDS["uncertain"]

    # ---- disconnect: taking access away, an owner's own act, audited, no approval ------------------------------
    def disconnect(self, p: Principal, location_id: str, generation: str) -> dict:
        row = self.repo.get(location_id)
        if row is None:
            raise ApiError(404, "not_found", "no such network location")
        if row.generation != generation:
            raise ApiError(409, "stale_precondition", "this location changed; look at it again before you disconnect it")
        if row.state in ENDED:
            return self._reading(row)
        if not self.cfg.enabled:
            raise ApiError(409, "stale_precondition", "The storage service is off on this box. Nothing was changed.")
        with self._lock:
            if location_id in self._busy:
                raise ApiError(409, "stale_precondition", "this location is changing now; try again in a moment")
            self._busy.add(location_id)
        result = "uncertain"
        try:
            if not self.repo.move(location_id, (row.state,), "disconnecting"):
                raise ApiError(409, "stale_precondition", "this location changed; look at it again")
            self.gw.audit.append("storage.network.disconnect_requested", p.as_dict(), row.action_id, {})
            try:
                status, _ = self.changer.call("DELETE", f"/v1/netmounts/{location_id}")
            except StorageUnavailable:
                result = row.state  # nothing was sent, so nothing changed
                raise ApiError(409, "stale_precondition",
                               "The storage service does not answer. Nothing was changed.") from None
            except StorageTimeout:
                status = 0
            after = self._probe(location_id) if status == 200 else None
            if after is not None and after["state"] == "unmounted":
                result = "disconnected"
        finally:
            self.repo.move(location_id, ("disconnecting",), result)
            with self._lock:
                self._busy.discard(location_id)
        self.gw.audit.append("storage.network.disconnected" if result == "disconnected" else
                             "storage.network.disconnect_uncertain", p.as_dict(), row.action_id, {})
        saved = self.repo.get(location_id)
        if saved is None:
            raise ApiError(404, "not_found", "no such network location")
        return self._reading(saved)
