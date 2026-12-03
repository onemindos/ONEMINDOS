# SPDX-License-Identifier: Apache-2.0
"""MH-6 (D-029): the lobby for unknown agent keys, part 2 of the AGENTS auth callout (agent_callout.py).

In plain words: with the callout on (ONEMIND_FABRIC_NATS_AUTH_CALLOUT=1), a NATS key the owner has not
registered is no longer only refused. Once it proves it holds the key (the nonce signature MH-5 checks), it
gets *candidate* rights for a limited time: it may publish its heartbeat on `agents.hb.lobby.<its key>.<any
instance>` and nothing else (no subscription, no reply, no request, small messages). The owner sees it on
GET /v1/agents/lobby with its pairing code, compares that code with the one the agent shows, and approves it
under a name (POST /v1/agents/lobby/approve, owner only). Approval registers the key exactly as
PUT /v1/agents/{name}/nats-key does, so the agent signs in again with a registered agent's rights; scopes
still need the agent.join approval (unchanged).

Limits: at most MAX_CANDIDATES keys wait at once (more are refused), each for LOBBY_TTL from its first
sign-in. The user JWT expires then too, so nats-server closes the connection itself, and the gateway drops
the entry. A key the owner registered or removed never enters the lobby, and the lobby is closed while the
agent kill switch or a Stop for every agent is on. The list lives in memory: a gateway restart empties it,
and candidates sign in again.

Pairing code: the first 40 bits of sha256("onemind-agent-lobby-v1\n" + public key), 8 Crockford base32
characters shown as XXXX-XXXX. An agent computes it from its own public key; nothing secret is in it.
"""

from __future__ import annotations

import hashlib
import logging
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from sqlalchemy import or_, select

from .agents_nats import AgentNatsKeyRow, AgentNatsRevocation
from .audit import AuditLog
from .auth import Principal
from .errors import ApiError
from .ledger import iso, utc
from .natsconf import AGENTS_ACCOUNT, LOBBY_HARNESS
from .store import Database

log = logging.getLogger("onemind.agent_lobby")

LOBBY_TTL = timedelta(minutes=15)
MAX_CANDIDATES = 16  # well under the AGENTS account's max_connections (natsconf.AGENTS_LIMITS)
MAX_PAYLOAD = 4096  # bytes per message: a heartbeat, not a channel
_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def pairing_code(nkey: str) -> str:
    n = int.from_bytes(hashlib.sha256(f"onemind-agent-lobby-v1\n{nkey}".encode()).digest()[:5], "big")
    c = "".join(_CROCKFORD[(n >> shift) & 31] for shift in range(35, -1, -5))
    return f"{c[:4]}-{c[4:]}"


def normalize_code(code: str) -> str:
    c = re.sub(r"[\s-]", "", code or "").upper().translate(str.maketrans("ILO", "110"))
    return f"{c[:4]}-{c[4:]}" if re.fullmatch(f"[{_CROCKFORD}]{{8}}", c) else ""


@dataclass(frozen=True)
class Candidate:
    nkey: str
    first_seen: datetime
    expires_at: datetime
    last_heartbeat: datetime | None = None

    @property
    def pairing_code(self) -> str:
        return pairing_code(self.nkey)

    @property
    def heartbeat_subject(self) -> str:
        return f"agents.hb.{LOBBY_HARNESS}.{self.nkey}.*"

    def claims(self, subject: str) -> dict:
        """The candidate's user JWT claims: publish its heartbeat only, subscribe to nothing, expire with the TTL.
        `sub: deny >` is what refuses subscriptions: nats-server v2.15.3 closes a client whose JWT says `subs: 0`
        with "maximum subscriptions exceeded" even before it subscribes (seen in the live test)."""
        nats = {"pub": {"allow": [self.heartbeat_subject]}, "sub": {"deny": [">"]}, "subs": -1, "data": -1,
                "payload": MAX_PAYLOAD, "allowed_connection_types": ["STANDARD"], "type": "user", "version": 2}
        return {"sub": subject, "aud": AGENTS_ACCOUNT, "exp": int(self.expires_at.timestamp()), "nats": nats}


class AgentLobby:
    def __init__(self, db: Database, audit: AuditLog, clock, closed: Callable[[], bool] = lambda: False, *,
                 ttl: timedelta = LOBBY_TTL, limit: int = MAX_CANDIDATES):
        self.db, self.audit, self.clock, self.closed, self.ttl, self.limit = db, audit, clock, closed, ttl, limit
        self.enabled = False  # set when the auth callout runs (routers/net.py); off, unknown keys are refused
        self._waiting: dict[str, Candidate] = {}
        self._lock = threading.Lock()

    def is_open(self) -> bool:
        return self.enabled and not self.closed()

    def _refused(self, nkey: str) -> bool:
        """A registered or removed key, or a registration that holds the lobby subjects (from before MH-6)."""
        with self.db.session() as s:
            return s.scalar(select(AgentNatsKeyRow.principal_id).where(or_(
                AgentNatsKeyRow.nkey == nkey, AgentNatsKeyRow.harness == LOBBY_HARNESS,
                AgentNatsKeyRow.principal_id == f"agent:{LOBBY_HARNESS}")).limit(1)) is not None or s.scalar(
                select(AgentNatsRevocation.nkey).where(AgentNatsRevocation.nkey == nkey).limit(1)) is not None

    def _live(self, now: datetime) -> dict[str, Candidate]:
        """The waiting list without expired entries. The caller holds the lock."""
        for nkey in [k for k, c in self._waiting.items() if c.expires_at <= now]:
            del self._waiting[nkey]
            log.info("agent lobby: dropped %s, its time ran out", pairing_code(nkey))
        return self._waiting

    def admit(self, nkey: str) -> Candidate | None:
        """The candidate entry for a key that proved itself, or None: refused (closed, known, or full)."""
        if not self.is_open() or self._refused(nkey):
            return None
        now = utc(self.clock())
        with self._lock:
            waiting = self._live(now)
            if nkey not in waiting:
                if len(waiting) >= self.limit:
                    return None
                # whole seconds, as in the JWT: the broker closes the connection exactly when the entry ends
                waiting[nkey] = Candidate(nkey, now, (now + self.ttl).replace(microsecond=0))
            return waiting[nkey]

    def heard(self, nkey: str) -> None:
        """A heartbeat on a candidate's lobby subject (agent_discovery). It never extends the TTL."""
        now = utc(self.clock())
        with self._lock:
            if (c := self._live(now).get(nkey)) is not None:
                self._waiting[nkey] = replace(c, last_heartbeat=now)

    def view(self) -> dict:
        with self._lock:
            rows = sorted(self._live(utc(self.clock())).values(), key=lambda c: (c.first_seen, c.nkey))
        return {"enabled": self.enabled, "open": self.is_open(), "ttl_seconds": int(self.ttl.total_seconds()),
                "limit": self.limit, "candidates": [
                    {"nkey": c.nkey, "pairing_code": c.pairing_code, "first_seen": iso(c.first_seen),
                     "expires_at": iso(c.expires_at), "last_heartbeat": iso(c.last_heartbeat),
                     "heartbeat_subject": c.heartbeat_subject} for c in rows]}

    def _deny(self, p: Principal, what: str) -> ApiError:
        self.audit.append("authz.denied", p.as_dict(), None, {"attempted": what, "reason": "permission_denied"})
        return ApiError(403, "permission_denied", f"{p.kind}/{p.role} may not {what}; only the owner can")

    def get(self, p: Principal) -> dict:
        if not p.is_owner:
            raise self._deny(p, "read the agent lobby")
        return self.view()

    def approve(self, p: Principal, code: str, register: Callable[[str], dict]) -> dict:
        """Owner only: register the one waiting key that shows `code`. `register(nkey)` is AgentNatsKeys.set
        for the chosen name, which checks the name, the subjects and rewrites the accounts file."""
        if not p.is_owner:
            raise self._deny(p, "approve an agent in the lobby")
        wanted = normalize_code(code)
        with self._lock:
            matches = [c.nkey for c in self._live(utc(self.clock())).values() if wanted and c.pairing_code == wanted]
        if not matches:
            raise ApiError(404, "not_found", "No agent in the lobby shows this pairing code; it may have expired.",
                           reason="lobby_code_unknown")
        if len(matches) > 1:
            raise ApiError(409, "conflict", "Two waiting keys show this pairing code; wait until one expires.",
                           reason="lobby_code_ambiguous")
        view = register(matches[0])
        with self._lock:
            self._waiting.pop(matches[0], None)
        self.audit.append("agent.lobby_approved", p.as_dict(), None,
                          {"agent": view["id"], "nkey": matches[0], "pairing_code": wanted})
        return view
