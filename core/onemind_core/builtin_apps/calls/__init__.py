# SPDX-License-Identifier: Apache-2.0
"""Private one-to-one signaling. Media travels through the box's own TURN relay (Debian's coturn, onemind-turn.service).

The relay and the gateway share one per-box secret (/data/onemind/etc/turn.secret, made by first boot). For each call
side the gateway signs a short-lived credential the coturn "TURN REST API" way: username "<expiry>:<call id>:<side>",
password base64(HMAC-SHA1(secret, username)). coturn recomputes it and refuses an expired one, so nothing is stored
and nothing outlives the call (expiry = the longest the call may last).
"""

import base64
import hashlib
import hmac
import ipaddress
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from threading import Lock
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select

from ...errors import ApiError
from ...identity import ctx_of
from ...identity.models import UserRow
from ...sections import config_section

ROLES = ("owner", "adult")
INVITATION_TTL = timedelta(minutes=2)
CALL_TTL = timedelta(minutes=30)
IDLE_TTL = timedelta(seconds=45)
MAX_LIVE_CALLS = 16
CallMode = Literal["voice", "video"]
SDP = Annotated[str, Field(min_length=1, max_length=32000, pattern=r"^v=0[\r\n]")]


@config_section("calls")
@dataclass(frozen=True)
class CallSettings:
    # Empty: the host name each person used to reach the gateway, so a phone on the mesh and a laptop on the LAN each
    # get an address they can reach. Set it only when the relay runs somewhere else.
    turn_host: str = ""
    turn_secret_file: Path | None = None
    # 3479, not 3478: 3478/udp is Headscale's embedded STUN on the hub (os/rootfs/.../onemind_turn.py).
    turn_port: int = 3479


HOST_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?")


def turn_credential(secret: str, username: str) -> str:
    """The TURN REST API password coturn's use-auth-secret checks: base64(HMAC-SHA1(secret, username))."""
    return base64.b64encode(hmac.digest(secret.encode(), username.encode(), hashlib.sha1)).decode()


def turn_username(expires: datetime, call_id: UUID, side: str) -> str:
    return f"{int(expires.timestamp())}:{call_id}:{side}"


def relay_host(configured: str, requested: str | None) -> str | None:
    """The host part of the turn: URLs, or None when neither the setting nor the request names a usable one."""
    host = (configured or requested or "").strip()
    try:
        ip = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return host if HOST_RE.fullmatch(host) else None
    return f"[{ip}]" if ip.version == 6 else str(ip)


class CallPerson(BaseModel):
    id: str
    name: str


class CallIce(BaseModel):
    urls: list[str]
    username: str
    credential: str


class CallView(BaseModel):
    id: UUID
    peer: CallPerson
    outgoing: bool
    mode: CallMode
    offer: str | None
    answer: str | None
    ice: CallIce


class CallsView(BaseModel):
    configured: bool
    people: list[CallPerson]
    call: CallView | None


class CallSignal(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CallDial(CallSignal):
    action: Literal["dial"]
    to: str = Field(min_length=1, max_length=40)
    mode: CallMode


class CallDescription(CallSignal):
    action: Literal["offer", "answer"]
    id: UUID
    sdp: SDP

    @field_validator("sdp")
    @classmethod
    def relay_candidates(cls, sdp: str) -> str:
        candidates = [line for line in sdp.splitlines() if line.startswith("a=candidate:")]
        if not candidates or any(not re.match(r"^a=candidate:\S+\s+(?:\S+\s+){5}typ relay(?:\s|$)", line)
                                 for line in candidates):
            raise ValueError("Calls uses relay-only ICE candidates")
        return sdp


class CallEnd(CallSignal):
    action: Literal["end"]
    id: UUID


Signal = Annotated[CallDial | CallDescription | CallEnd, Field(discriminator="action")]


@dataclass
class LiveCall:
    id: UUID
    sender: str
    sender_session: str
    recipient: str
    mode: CallMode
    expires: datetime
    turn_expires: datetime
    offer: str | None = None
    answer: str | None = None
    recipient_session: str | None = None
    seen: dict[str, datetime] = field(default_factory=dict)

    def can_view(self, session) -> bool:
        if session.user_id == self.sender:
            return session.id == self.sender_session
        return (session.user_id == self.recipient and self.offer is not None
                and self.recipient_session in (None, session.id))


def conflict(message: str):
    return ApiError(409, "conflict", message)


class Calls:
    def __init__(self, app, gw):
        self.gw = gw
        self.app = app
        self.settings = gw.settings.section(CallSettings)
        self.registry = app.state.builtin_apps
        self.entry = self.registry.registry.get("calls")
        self.current: dict[UUID, LiveCall] = {}
        self.lock = Lock()

    def session(self, request, p):
        ctx = ctx_of(request)
        if not (ctx and ctx.user and ctx.session and self.entry and self.registry.allows(self.entry, request, p)):
            raise self.app.state.identity.deny(p, "open Calls", reason="session_required", tell=True)
        return ctx.session

    def people(self) -> dict[str, CallPerson]:
        identity = self.app.state.identity
        people = identity.repo.all(select(UserRow).where(
            UserRow.role.in_(ROLES), UserRow.disabled.is_(False), UserRow.enrol_hash.is_(None),
        ).order_by(UserRow.display_name))
        return {u.id: CallPerson(id=u.id, name=u.profile_name or u.display_name) for u in people}

    def secret(self) -> str | None:
        source = self.settings.turn_secret_file
        if not source or (self.settings.turn_host and relay_host(self.settings.turn_host, None) is None):
            return None
        try:
            with source.open("r", encoding="ascii") as f:
                secret = f.read(128).strip()
        except (OSError, UnicodeError):
            return None
        return secret if re.fullmatch(r"[0-9a-fA-F]{64}", secret) else None

    def configured(self) -> bool:
        return self.entry is not None and "calls" not in self.gw.disabled_apps() and self.secret() is not None

    def prune(self, people, now):
        for id, call in list(self.current.items()):
            if (call.expires <= now or call.sender not in people or call.recipient not in people
                    or any(seen + IDLE_TTL <= now for seen in call.seen.values())):
                del self.current[id]

    def view(self, session, summary=False, host: str | None = None):
        secret = self.secret()
        if not secret or summary:
            return CallsView(configured=bool(secret), people=[], call=None)
        relay = relay_host(self.settings.turn_host, host)
        if relay is None:
            raise ApiError(503, "unavailable", "The box's relay address is unknown for this connection")
        now = self.gw.clock()
        people = self.people()
        with self.lock:
            self.prune(people, now)
            for call in self.current.values():
                if call.can_view(session):
                    if call.answer is not None:
                        call.seen[session.user_id] = now
                    outgoing = call.sender == session.user_id
                    peer = people[call.recipient if outgoing else call.sender]
                    username = turn_username(call.turn_expires, call.id, "dialer" if outgoing else "answerer")
                    credential = turn_credential(secret, username)
                    urls = [f"turn:{relay}:{self.settings.turn_port}?transport={kind}" for kind in ("udp", "tcp")]
                    ice = CallIce(urls=urls, username=username, credential=credential)
                    selected = CallView(id=call.id, peer=peer, outgoing=outgoing, mode=call.mode,
                                        offer=call.offer, answer=call.answer, ice=ice)
                    return CallsView(configured=True, people=[], call=selected)
        return CallsView(configured=True, people=[p for p in people.values() if p.id != session.user_id], call=None)

    def signal(self, session, signal, key: UUID, host: str | None = None):
        if not self.secret():
            raise ApiError(503, "unavailable", "The box's local TURN relay is not set up")
        if relay_host(self.settings.turn_host, host) is None:
            raise ApiError(503, "unavailable", "The box's relay address is unknown for this connection")
        now = self.gw.clock()
        people = self.people()
        with self.lock:
            self.prune(people, now)
            changed = (self.dial(session, signal, key, people, now) if isinstance(signal, CallDial)
                       else self.update(session, signal, now))
        if changed:
            # The bus only invalidates Calls consumers. User identities, SDP and TURN credentials stay private.
            self.gw.events.publish_event("calls", "changed", {}, principal={"id": "gateway", "kind": "system"})
        return self.view(session, host=host)

    def dial(self, session, signal, key, people, now):
        user = session.user_id
        if user == signal.to or signal.to not in people:
            raise ApiError(404, "not_found", "This person cannot receive calls")
        existing = self.current.get(key)
        if existing and (existing.sender_session, existing.recipient, existing.mode) == (session.id, signal.to, signal.mode):
            return False
        if existing or any({user, signal.to} & {c.sender, c.recipient} for c in self.current.values()):
            raise conflict("One of the participants is busy")
        if len(self.current) >= MAX_LIVE_CALLS:
            raise conflict("The box has reached its active call limit")
        self.current[key] = LiveCall(key, user, session.id, signal.to, signal.mode, now + INVITATION_TTL,
                                     now + INVITATION_TTL + CALL_TTL)
        return True

    def update(self, session, signal, now):
        call = self.current.get(signal.id)
        if call is None or not call.can_view(session):
            raise ApiError(404, "not_found", "This call is no longer available")
        if isinstance(signal, CallEnd):
            del self.current[signal.id]
            return True

        outgoing = call.sender == session.user_id
        if (signal.action == "offer") != outgoing:
            raise ApiError(403, "permission_denied", "This participant cannot send that description")
        previous = getattr(call, signal.action)
        if previous == signal.sdp:
            return False
        if previous is not None:
            raise conflict("The call already has that description")
        setattr(call, signal.action, signal.sdp)
        if signal.action == "answer":
            call.recipient_session = session.id
            call.expires = now + CALL_TTL
            call.seen = {call.sender: now, call.recipient: now}
        return True
