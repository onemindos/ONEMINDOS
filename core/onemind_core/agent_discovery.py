# SPDX-License-Identifier: Apache-2.0
"""Bounded receipt times for registered AGENTS heartbeat and status subjects.

MH-3: a signal is attributed to the registered NATS key whose broker-pinned subjects it arrived on
(agents_nats.binding_of), and kept under that key's registration, never under a token the agent wrote.

MH-4 (Synadia Agent Protocol §13): a signal reads as `verified` only when its Agent-Sender header is
signed by that registered key (agent_identity.SenderVerifier); otherwise it is `claimed`. A signature
that fails, is replayed or is out of its time window is discarded, never downgraded to a claim
(§13.11). A `$SRV.INFO.agents` record counts only when its `id_sig` verifies against the registered
key whose subjects cover its prompt subject (§13.10); it then names the agent's prompt subject.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import JSON, String, and_, inspect, or_, select, text
from sqlalchemy.orm import Mapped, mapped_column

from .actions import FeatureAction
from .agent_identity import SENDER_HEADER, SenderRejected, SenderVerifier, Trust, verified_registration
from .agent_principals import SCHEMA
from .agents_nats import AgentNatsKeyRow, binding_of
from .errors import ApiError
from .executors import ExecResult
from .geo.sites import FrameId
from .identity.models import TokenRow, UserRow
from .identity.scopes import allowed_for_kind, expand, role_scopes, within
from .jsonbody import JsonBody
from .ledger import Base, iso, utc
from .natsconf import LOBBY_HARNESS
from .store import Database

Signal = Literal["heartbeat", "status"]
Connection = Literal["off", "disconnected", "live"]
MAX_OBSERVATIONS = 128
OBSERVATION_TTL = timedelta(minutes=10)
MAX_SIGNAL_BYTES = 64 * 1024
JOIN_ACTION = "agent.join"
AppId = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]{0,62}$")]
# The broker pins each registered key to its own subjects (natsconf.AgentUser, no two overlap). A key
# without a binding owns `agents.*.<token>.*.*`, where owner and session are publisher-controlled
# labels: validate their shape but never show or retain them. A bound key owns exactly
# `agents.*.<harness>.<owner>.<instance>`, so those three tokens identify it.
_SUBJECT = re.compile(r"agents\.(hb|status)\.([a-z0-9][a-z0-9_-]{0,62})\.[\w:@-]{1,128}\.[\w:@-]{1,128}", re.ASCII)
_PROMPT = re.compile(r"agents\.prompt\.([a-z0-9][a-z0-9_-]{0,62})\.([\w:@-]{1,128})\.([\w:@-]{1,128})", re.ASCII)


class AgentSubjectBinding(JsonBody):
    """MH-3: the Synadia Agent Protocol subjects `agents.<verb>.<harness>.<owner>.<instance>` a key is bound to."""
    model_config = ConfigDict(extra="forbid")
    harness: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,62}$", description="the harness token, for example cc, codex or hermes")
    owner: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$", description="the owner label in the agent's subjects")
    instance: str = Field(pattern=r"^(\*|[A-Za-z0-9_-]{1,64})$",
                          description="the instance name, or * for every session of a multi-session harness")


class AgentObservation(BaseModel):
    id: str
    first_seen: datetime
    last_seen: datetime
    signal: Signal
    state: Literal["asks_to_join", "joined"]
    scopes: list[str]
    registration: str
    credential_issued: bool
    apps: list[str] | None = None
    places: list[str] | None = None
    tools_ready: bool = False
    binding: AgentSubjectBinding | None = Field(
        default=None, description="the subjects the registered key is bound to; null: agents.*.<id>.*.* (before MH-3)")
    trust: Trust = Field(
        default="claimed", description="MH-4: verified when the latest signal was signed by the registered key "
        "(Synadia Agent Protocol §13.11); claimed otherwise, which is never proof and grants nothing")
    prompt_subject: str | None = Field(
        default=None, description="MH-4: the prompt subject of a recent $SRV.INFO.agents registration whose id_sig "
        "verified against the registered key (§13.10); null: none")


class AgentDiscoveryView(BaseModel):
    connection: Connection
    agents: list[AgentObservation]


class AgentJoinParams(JsonBody):
    model_config = ConfigDict(extra="forbid")
    agent_id: str = Field(pattern=r"^agent:[a-z0-9][a-z0-9_-]{0,62}$")
    registration: str = Field(pattern=r"^[0-9a-f]{64}$")
    scopes: list[str] = Field(min_length=1, max_length=64)
    apps: list[AppId] | None = Field(default=None, max_length=64)
    places: list[FrameId] | None = Field(default=None, max_length=64)

    @field_validator("apps", "places")
    @classmethod
    def canonical_resource_list(cls, values):
        return None if values is None else sorted(set(values))

    @field_validator("scopes")
    @classmethod
    def scopes_for_agent(cls, values: list[str]) -> list[str]:
        scopes = sorted(expand(values))
        if not scopes or len(scopes) > 64 or any(not allowed_for_kind(scope, "agent") for scope in scopes):
            raise ValueError("choose scopes that can be granted to an agent")
        return scopes


class AgentJoinRow(Base):
    __tablename__ = "agents_discovery_grants"
    principal_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    registration: Mapped[str] = mapped_column(String(64))
    scopes: Mapped[list[str]] = mapped_column(JSON)
    apps: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    places: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    owner_id: Mapped[str | None] = mapped_column(String(200), nullable=True)


@SCHEMA.step(2, "bind agent approvals to the owner's app and place scopes")
def _agent_scope_upgrade(conn):
    columns = {col["name"] for col in inspect(conn).get_columns(AgentJoinRow.__tablename__)}
    for name, kind in (("apps", "JSON"), ("places", "JSON"), ("owner_id", "VARCHAR(200)")):
        if name not in columns:
            conn.execute(text(f"ALTER TABLE agents_discovery_grants ADD COLUMN {name} {kind}"))


@SCHEMA.step(3, "bind agent NATS keys to approved harness, owner and instance subjects (MH-3)")
def _agent_subject_binding(conn):
    # New nullable columns: every existing key reads as unbound and keeps agents.*.<token>.*.*.
    columns = {col["name"] for col in inspect(conn).get_columns(AgentNatsKeyRow.__tablename__)}
    for name, kind in (("harness", "VARCHAR(63)"), ("owner_label", "VARCHAR(64)"), ("instance", "VARCHAR(64)")):
        if name not in columns:
            conn.execute(text(f"ALTER TABLE agents_nats_keys ADD COLUMN {name} {kind}"))


def active_join(db: Database, principal_id: str) -> AgentJoinRow | None:
    from .agents_nats import disconnect_pending

    if disconnect_pending(db, principal_id):
        return None
    with db.session() as session:
        grant = session.get(AgentJoinRow, principal_id)
        key = session.get(AgentNatsKeyRow, principal_id)
        if grant is None or key is None or grant.registration != registration(key):
            return None
        owner = session.get(UserRow, grant.owner_id) if grant.owner_id is not None else None
        if grant.owner_id and grant.owner_id.startswith("usr_") and owner is None:
            return None
        if owner is not None and (owner.disabled or owner.role != "owner"):
            return None
        return grant


def registration(key: AgentNatsKeyRow) -> str:
    """Bind a grant to the current broker public key, registration epoch and (MH-3) subject binding.
    An unbound key hashes exactly as before MH-3, so grants approved earlier stay valid."""
    base = f"{key.nkey}\n{iso(key.added_at)}"
    if (binding := binding_of(key)) is not None:
        base += f"\n{binding.harness}.{binding.owner}.{binding.instance}"
    return hashlib.sha256(base.encode()).hexdigest()


def _binding_view(key: AgentNatsKeyRow) -> AgentSubjectBinding | None:
    binding = binding_of(key)
    return None if binding is None else AgentSubjectBinding(
        harness=binding.harness, owner=binding.owner, instance=binding.instance)


def token_join_scopes(db: Database, principal_id: str, now: datetime) -> list[str] | None:
    """Return the approved ceiling, preserving manually enrolled agents' existing token flow."""
    grant = active_join(db, principal_id)
    if grant is not None:
        return grant.scopes
    with db.session() as session:
        row = session.get(AgentJoinRow, principal_id)
        key = session.get(AgentNatsKeyRow, principal_id)
        if row is None:
            if key is None or session.scalar(_live_tokens(now, (principal_id,)).limit(1)) is not None:
                return None
        raise ApiError(409, "conflict", "Approve this agent's join request before issuing its credential.",
                       reason="agent_join_required")


def _live_tokens(now: datetime, principal_ids):
    return select(TokenRow.principal_id, TokenRow.scopes, UserRow.role).outerjoin(
        UserRow, TokenRow.owner_user_id == UserRow.id).where(
        TokenRow.principal_id.in_(principal_ids), TokenRow.kind == "agent", TokenRow.revoked_at.is_(None),
        or_(TokenRow.expires_at.is_(None), TokenRow.expires_at > now),
        or_(TokenRow.owner_user_id.is_(None), UserRow.disabled.is_(False)),
    )


@dataclass(frozen=True)
class _Observation:
    principal_id: str
    first_seen: datetime
    last_seen: datetime
    signal: Signal
    trust: Trust


class AgentDiscovery:
    def __init__(self, db: Database, clock, *, enforce_role_scopes: bool = True, rewrite=None,
                 disconnect_confirmed=None):
        self.db = db
        self.clock = clock
        self.enforce_role_scopes = enforce_role_scopes
        self.rewrite = rewrite
        self.disconnect_confirmed = disconnect_confirmed
        self.lobby_heard = None  # MH-6: AgentLobby.heard, for agents.hb.lobby.<key>.<instance>
        self._observed: OrderedDict[str, _Observation] = OrderedDict()  # by key registration
        self._services: OrderedDict[str, tuple[str, datetime]] = OrderedDict()  # registration -> verified prompt subject
        self._senders = SenderVerifier(lambda: utc(self.clock()))
        self._lock = threading.Lock()

    def ingest(self, subject: str, data: bytes, reply: str = "", headers: dict[str, str] | None = None) -> None:
        # SAP status uses request/reply. A query to an offline agent is not a signal from it.
        if reply or len(data) > MAX_SIGNAL_BYTES or (matched := _SUBJECT.fullmatch(subject)) is None:
            return
        signal: Signal = "heartbeat" if matched[1] == "hb" else "status"
        owner, instance = subject.split(".")[3:5]
        if matched[2] == LOBBY_HARNESS:  # a candidate's heartbeat: only its own key may publish here
            if signal == "heartbeat" and self.lobby_heard is not None:
                self.lobby_heard(owner)
            return
        if (found := self._registered(matched[2], owner, instance)) is None:
            return  # no registered key can publish here; keep the bounded registry for real agents
        pid, reg, nkey = found
        try:
            sender = self._senders.classify((headers or {}).get(SENDER_HEADER), subject, data, user=nkey)
        except SenderRejected:
            return  # §13.11: a heartbeat that fails verification is discarded, never downgraded to a claim
        trust: Trust = "verified" if sender is not None and sender.trust == "verified" else "claimed"
        now = utc(self.clock())
        with self._lock:
            prior = self._observed.pop(reg, None)
            first = prior.first_seen if prior and now - prior.last_seen <= OBSERVATION_TTL else now
            self._observed[reg] = _Observation(pid, first, now, signal, trust)
            if len(self._observed) > MAX_OBSERVATIONS:
                self._observed.popitem(last=False)

    def ingest_registration(self, data: bytes) -> None:
        """One reply to `$SRV.INFO.agents`. Kept only when its id_sig verifies (§13.10) against the registered
        key whose broker subjects cover its prompt subject; a claimed registration is dropped."""
        try:
            record = verified_registration(json.loads(data)) if len(data) <= MAX_SIGNAL_BYTES else None
        except (ValueError, RecursionError):
            return
        if record is None or (matched := _PROMPT.fullmatch(record[1])) is None:
            return
        found = self._registered(*matched.groups())
        if found is None or found[2] != record[0]:
            return  # signed by a key that does not own this prompt subject
        with self._lock:
            self._services.pop(found[1], None)
            self._services[found[1]] = (record[1], utc(self.clock()))
            if len(self._services) > MAX_OBSERVATIONS:
                self._services.popitem(last=False)

    def _registered(self, third: str, owner: str, instance: str) -> tuple[str, str, str] | None:
        """The one registered key whose broker subjects cover agents.<verb>.<third>.<owner>.<instance>:
        a bound key by its three tokens, or the unbound key of principal agent:<third>."""
        with self.db.session() as session:
            rows = list(session.scalars(select(AgentNatsKeyRow).where(or_(
                AgentNatsKeyRow.harness == third,
                and_(AgentNatsKeyRow.harness.is_(None), AgentNatsKeyRow.principal_id == f"agent:{third}")))))
        for row in rows:
            try:
                binding = binding_of(row)
            except ValueError:
                continue
            if binding is None or (binding.owner == owner and binding.instance in ("*", instance)):
                return row.principal_id, registration(row), row.nkey
        return None

    def view(self, connection: Connection) -> AgentDiscoveryView:
        now = utc(self.clock())
        with self._lock:
            recent = [(reg, row) for reg, row in self._observed.items() if now - row.last_seen <= OBSERVATION_TTL]
            services = {reg: subject for reg, (subject, seen) in self._services.items() if now - seen <= OBSERVATION_TTL}
        if not recent:
            return AgentDiscoveryView(connection=connection, agents=[])
        with self.db.session() as session:
            rows = {row.principal_id: row for row in session.scalars(
                select(AgentNatsKeyRow).where(AgentNatsKeyRow.principal_id.in_(sorted({o.principal_id for _, o in recent}))))}
            keys = {pid: (utc(row.added_at), registration(row), _binding_view(row)) for pid, row in rows.items()}
            # Only signals heard under the key's current registration count (MH-3: indexed by registration).
            observed = {o.principal_id: o for reg, o in recent if o.principal_id in keys and keys[o.principal_id][1] == reg}
            approvals = {r.principal_id: r for r in session.scalars(select(AgentJoinRow).where(AgentJoinRow.principal_id.in_(keys)))}
            grants: dict[str, set[str]] = {}
            for pid, scopes, role in session.execute(_live_tokens(now, keys)):
                cap = role_scopes(role) if role is not None and self.enforce_role_scopes else frozenset({"*"})
                grants.setdefault(pid, set()).update(
                    s for s in scopes if isinstance(s, str) and allowed_for_kind(s, "agent") and within(s, cap))
        approved = {pid: grant for pid in approvals if (grant := active_join(self.db, pid)) is not None}
        legacy = {pid: scopes for pid, scopes in grants.items() if pid not in approvals}
        joins = {**legacy, **{pid: grant.scopes for pid, grant in approved.items()}}
        agents = [AgentObservation(id=pid, first_seen=max(row.first_seen, keys[pid][0]), last_seen=row.last_seen, signal=row.signal,
                                   state="joined" if pid in joins else "asks_to_join",
                                   scopes=sorted(joins.get(pid, ())), registration=keys[pid][1],
                                   credential_issued=pid in grants, tools_ready=pid in approved,
                                   apps=approved[pid].apps if pid in approved else None,
                                   places=approved[pid].places if pid in approved else None, binding=keys[pid][2],
                                   trust=row.trust, prompt_subject=services.get(keys[pid][1]))
                  for pid, row in sorted(observed.items()) if pid in keys and keys[pid][0] <= row.last_seen]
        return AgentDiscoveryView(connection=connection, agents=agents)

    def action(self) -> FeatureAction:
        def problem(params: dict) -> str | None:
            candidate = next((a for a in self.view("disconnected").agents if a.id == params["agent_id"]), None)
            if candidate is None or candidate.registration != params["registration"]:
                return "Wait for a recent signal from this agent's registered key."
            if self.disconnect_confirmed is not None and self.disconnect_confirmed(params["agent_id"]) is False:
                return "The broker has not confirmed that the old key was disconnected."
            if candidate.state != "asks_to_join":
                return "This agent has already joined."
            return None

        def request(params, _principal):
            if message := problem(params):
                raise ApiError(409, "conflict", message, reason="agent_join_unavailable")

        def run(action, finish):
            params = action.params
            with self.db.session.begin() as session:
                key = session.get(AgentNatsKeyRow, params["agent_id"], with_for_update=True)
                if key is None or registration(key) != params["registration"]:
                    added = False
                else:
                    stmt = self.db.insert()(AgentJoinRow).values(
                        principal_id=params["agent_id"], registration=params["registration"], scopes=params["scopes"],
                        apps=params.get("apps"), places=params.get("places"), owner_id=action.requested_by.get("id"),
                    )
                    accepted = stmt.on_conflict_do_update(index_elements=[AgentJoinRow.principal_id],
                        set_={name: getattr(stmt.excluded, name)
                              for name in ("registration", "scopes", "apps", "places", "owner_id")},
                        where=AgentJoinRow.registration != stmt.excluded.registration).returning(AgentJoinRow.principal_id)
                    added = session.scalar(accepted) is not None
            if not added:
                finish(ExecResult("failed", "The agent already joined or its registered key changed."))
                return
            try:
                if self.rewrite is not None:
                    self.rewrite()
            except (ApiError, OSError):
                # Keep the approval out of use until the account file can be applied.
                with self.db.session.begin() as session:
                    row = session.get(AgentJoinRow, params["agent_id"])
                    if row is not None and row.registration == params["registration"]:
                        session.delete(row)
                finish(ExecResult("failed", "Could not update the broker permissions. Retry approval."))
                return
            finish(ExecResult("succeeded", "Agent scopes approved and broker permissions written."))

        return FeatureAction("sensitive", run, frozenset(), check=lambda action: problem(action.params),
                             params_model=AgentJoinParams, check_request=request, owner_passkey=True)
