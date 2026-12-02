# SPDX-License-Identifier: Apache-2.0
"""Bounded receipt times for registered AGENTS heartbeat and status subjects."""

from __future__ import annotations

import hashlib
import re
import threading
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import JSON, String, inspect, or_, select, text
from sqlalchemy.orm import Mapped, mapped_column

from .actions import FeatureAction
from .agent_principals import SCHEMA
from .agents_nats import AgentNatsKeyRow
from .errors import ApiError
from .executors import ExecResult
from .geo.sites import FrameId
from .identity.models import TokenRow, UserRow
from .identity.scopes import allowed_for_kind, expand, role_scopes, within
from .jsonbody import JsonBody
from .ledger import Base, iso, utc
from .store import Database

Signal = Literal["heartbeat", "status"]
Connection = Literal["off", "disconnected", "live"]
MAX_OBSERVATIONS = 128
OBSERVATION_TTL = timedelta(minutes=10)
MAX_SIGNAL_BYTES = 64 * 1024
JOIN_ACTION = "agent.join"
AppId = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]{0,62}$")]
# The first subject token is pinned to the publisher at the broker. Owner and session are
# publisher-controlled routing labels; validate their shape but never use or retain them.
_SUBJECT = re.compile(r"agents\.(hb|status)\.([a-z0-9][a-z0-9_-]{0,62})\.[\w:@-]{1,128}\.[\w:@-]{1,128}", re.ASCII)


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
    """Bind a grant to the current broker public key and registration epoch."""
    return hashlib.sha256(f"{key.nkey}\n{iso(key.added_at)}".encode()).hexdigest()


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
    first_seen: datetime
    last_seen: datetime
    signal: Signal


class AgentDiscovery:
    def __init__(self, db: Database, clock, *, enforce_role_scopes: bool = True, rewrite=None,
                 disconnect_confirmed=None):
        self.db = db
        self.clock = clock
        self.enforce_role_scopes = enforce_role_scopes
        self.rewrite = rewrite
        self.disconnect_confirmed = disconnect_confirmed
        self._observed: OrderedDict[str, _Observation] = OrderedDict()
        self._lock = threading.Lock()

    def ingest(self, subject: str, data: bytes, reply: str = "") -> None:
        # SAP status uses request/reply. A query to an offline agent is not a signal from it.
        if reply or len(data) > MAX_SIGNAL_BYTES or (matched := _SUBJECT.fullmatch(subject)) is None:
            return
        signal: Signal = "heartbeat" if matched[1] == "hb" else "status"
        pid = f"agent:{matched[2]}"
        now = utc(self.clock())
        with self._lock:
            prior = self._observed.pop(pid, None)
            first = prior.first_seen if prior and now - prior.last_seen <= OBSERVATION_TTL else now
            self._observed[pid] = _Observation(first, now, signal)
            if len(self._observed) > MAX_OBSERVATIONS:
                self._observed.popitem(last=False)

    def view(self, connection: Connection) -> AgentDiscoveryView:
        now = utc(self.clock())
        with self._lock:
            observed = {pid: row for pid, row in self._observed.items() if now - row.last_seen <= OBSERVATION_TTL}
        if not observed:
            return AgentDiscoveryView(connection=connection, agents=[])
        with self.db.session() as session:
            keys = {row.principal_id: (utc(row.added_at), registration(row)) for row in session.scalars(
                select(AgentNatsKeyRow).where(AgentNatsKeyRow.principal_id.in_(observed)))}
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
                                   places=approved[pid].places if pid in approved else None)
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
