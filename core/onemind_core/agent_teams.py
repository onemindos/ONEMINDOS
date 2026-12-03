# SPDX-License-Identifier: Apache-2.0
"""MH-17: agent teams. A controller agent leads a team of member agents, and the owner sets the limits.

In plain words:

- a team has one controller (an agent principal) and a *ceiling*: the most scopes any member may hold.
  Each member holds a subset of the ceiling and has its own daily budget for requests;
- members are grouped by session (the harness session each runs in, optional) under their controller,
  which is what the dashboard's org chart draws;
- a new hire is never automatic: adding a member, or changing a member's scopes or session, is the
  action `agent.team.hire`. The controller (or the owner) files it, only the owner approves it, and
  until then the member is not on the team. Raising the ceiling needs the owner's PUT, and lowering it
  cuts every member's scopes down to what still fits. A member's scopes are checked again at approval;
- the member budget only refuses: past it the member's requests answer 429 (reason team_member_budget).

Nothing here lets an agent do more than before: the ceiling and member scopes are records the owner
approved, every limit refuses, and an agent still never approves anything (actions.py).
"""

from __future__ import annotations

import re
from datetime import timedelta

from pydantic import ConfigDict, Field, field_validator
from sqlalchemy import JSON, DateTime, Integer, String, delete, select
from sqlalchemy.orm import Mapped, mapped_column

from .actions import ActionService, FeatureAction
from .agent_principals import MAX_BUDGET_PER_DAY, NAME_RE, AgentPrincipals
from .audit import AuditLog
from .auth import Principal
from .errors import ApiError
from .executors import ExecResult
from .identity.scopes import allowed_for_kind, expand, within
from .jsonbody import JsonBody
from .ledger import Base, iso, utc
from .store import Database

HIRE_ACTION = "agent.team.hire"
MAX_MEMBERS = 32
MAX_TEAMS = 32
TEAM_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
SESSION_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
WINDOW = timedelta(hours=24)


def agent_scopes(values: list[str]) -> list[str]:
    scopes = sorted(expand(values))
    if not scopes or len(scopes) > 64 or any(not allowed_for_kind(s, "agent") for s in scopes):
        raise ValueError("choose scopes that can be granted to an agent")
    return scopes


class TeamRow(Base):
    __tablename__ = "agents_teams"
    name: Mapped[str] = mapped_column(String(40), primary_key=True)
    controller: Mapped[str] = mapped_column(String(80))
    scopes: Mapped[list[str]] = mapped_column(JSON)
    updated_at: Mapped[object] = mapped_column(DateTime(timezone=True))


class MemberRow(Base):
    __tablename__ = "agents_team_members"
    member: Mapped[str] = mapped_column(String(80), primary_key=True)  # one team per agent
    team: Mapped[str] = mapped_column(String(40), index=True)
    scopes: Mapped[list[str]] = mapped_column(JSON)
    budget_per_day: Mapped[int] = mapped_column(Integer)
    session: Mapped[str | None] = mapped_column(String(64), nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    updated_at: Mapped[object] = mapped_column(DateTime(timezone=True))


class TeamBody(JsonBody):
    model_config = ConfigDict(extra="forbid")
    controller: str = Field(pattern=NAME_RE.pattern, description="the agent that leads the team, as listed by GET /v1/agents")
    scopes: list[str] = Field(min_length=1, max_length=64, description="the team ceiling: no member holds more")

    @field_validator("scopes")
    @classmethod
    def _scopes(cls, v: list[str]) -> list[str]:
        return agent_scopes(v)


class HireParams(JsonBody):
    """The `agent.team.hire` action: put a member on a team, or change its scopes, budget or session."""

    model_config = ConfigDict(extra="forbid")
    team: str = Field(pattern=TEAM_RE.pattern)
    member: str = Field(pattern=NAME_RE.pattern)
    scopes: list[str] = Field(min_length=1, max_length=64, description="a subset of the team ceiling")
    budget_per_day: int = Field(ge=0, le=MAX_BUDGET_PER_DAY)
    session: str | None = Field(default=None, pattern=SESSION_RE.pattern, description="the harness session it runs in")

    @field_validator("scopes")
    @classmethod
    def _scopes(cls, v: list[str]) -> list[str]:
        return agent_scopes(v)


class MemberBudgetBody(JsonBody):
    model_config = ConfigDict(extra="forbid")
    budget_per_day: int = Field(ge=0, le=MAX_BUDGET_PER_DAY)


class AgentTeams:
    def __init__(self, db: Database, actions: ActionService, audit: AuditLog, clock, agents: AgentPrincipals):
        self.db, self.actions, self.audit, self.clock, self.agents = db, actions, audit, clock, agents
        actions.requester_checks.append(self.check_member)
        actions.register_type(HIRE_ACTION, FeatureAction(
            "sensitive", self._run, requesters=frozenset({"person", "agent"}), params_model=HireParams,
            check=lambda a: self._problem(a.params), check_request=self._check_request))

    # ---- the hire action ---------------------------------------------------------------------
    def _problem(self, params: dict) -> str | None:
        with self.db.session() as s:
            team = s.get(TeamRow, params["team"])
            if team is None:
                return "This team no longer exists."
            if params["member"] == team.controller:
                return "A controller cannot be its own member."
            other = s.get(MemberRow, params["member"])
            if other is not None and other.team != team.name:
                return f"This agent already belongs to team {other.team}."
            if sum(1 for _ in s.scalars(select(MemberRow.member).where(MemberRow.team == team.name))) >= MAX_MEMBERS \
                    and other is None:
                return "The team is full."
            ceiling = team.scopes
        if not all(within(sc, ceiling) for sc in params["scopes"]):
            return "The member's scopes are not all inside the team ceiling."
        return None

    def _check_request(self, params: dict, p: Principal) -> None:
        if p.kind == "agent":
            with self.db.session() as s:
                team = s.get(TeamRow, params["team"])
            if team is None or team.controller != p.id:
                raise ApiError(403, "permission_denied", "only the team's controller may propose a hire",
                               reason="not_team_controller")
        if message := self._problem(params):
            if "ceiling" in message:
                raise ApiError(403, "permission_denied", message, reason="exceeds_team_ceiling")
            raise ApiError(409, "conflict", message, reason="team_hire_unavailable")

    def _run(self, action, finish) -> None:
        params, now = action.params, self.clock()
        if message := self._problem(params):
            finish(ExecResult("failed", message))
            return
        with self.db.session.begin() as s:
            row = s.get(MemberRow, params["member"])
            fields = dict(team=params["team"], scopes=params["scopes"], budget_per_day=params["budget_per_day"],
                          session=params.get("session"), approved_by=(action.decided_by or {}).get("id"), updated_at=now)
            if row is None:
                s.add(MemberRow(member=params["member"], **fields))
            else:
                for k, v in fields.items():
                    setattr(row, k, v)
        self.audit.append("agent.team.hired", action.decided_by or {}, action.id,
                          {"team": params["team"], "member": params["member"], "scopes": params["scopes"],
                           "budget_per_day": params["budget_per_day"], "session": params.get("session")})
        finish(ExecResult("succeeded", "Member approved for the team."))

    # ---- enforcement -------------------------------------------------------------------------
    def check_member(self, p: Principal) -> None:
        """A team member is held to its own daily budget, on top of the agent-wide one."""
        if p.kind != "agent":
            return
        with self.db.session() as s:
            row = s.get(MemberRow, p.id)
            budget = row.budget_per_day if row is not None else None
        if budget is not None and self.agents.used_24h(p.id) >= budget:
            raise ApiError(429, "rate_limited", f"the team budget of {budget} requests a day is used up",
                           reason="team_member_budget", retry_after_s=3600)

    # ---- owner operations --------------------------------------------------------------------
    def _owner(self, p: Principal, what: str) -> None:
        if not p.is_owner:
            raise self.actions._deny(p, what)

    @staticmethod
    def _name(team: str) -> str:
        if not TEAM_RE.fullmatch(team):
            raise ApiError(422, "conflict", "team name: a-z, 0-9 and '-', up to 40 characters")
        return team

    def _member_view(self, row: MemberRow) -> dict:
        return {"id": row.member, "scopes": row.scopes, "budget_per_day": row.budget_per_day,
                "used_24h": self.agents.used_24h(row.member), "session": row.session, "approved_by": row.approved_by}

    def _pending(self) -> dict[str, list[dict]]:
        out: dict[str, list[dict]] = {}
        for a in self.actions.repo.list({"awaiting_approval"}):
            if a.type == HIRE_ACTION:
                out.setdefault(a.params["team"], []).append(
                    {"action_id": a.id, "member": a.params["member"], "scopes": a.params["scopes"],
                     "budget_per_day": a.params["budget_per_day"], "session": a.params.get("session"),
                     "requested_by": a.requested_by.get("id")})
        return out

    def list(self, p: Principal) -> dict:
        self._owner(p, "read agent teams")
        pending = self._pending()
        with self.db.session() as s:
            teams = list(s.scalars(select(TeamRow).order_by(TeamRow.name)))
            members = list(s.scalars(select(MemberRow).order_by(MemberRow.session, MemberRow.member)))
        out = []
        for t in teams:
            mine = [self._member_view(m) for m in members if m.team == t.name]
            groups: dict[str | None, list[dict]] = {}
            for m in mine:
                groups.setdefault(m["session"], []).append(m)
            out.append({"name": t.name, "controller": t.controller, "scopes": t.scopes, "updated_at": iso(utc(t.updated_at)),
                        "members": mine, "pending_hires": pending.get(t.name, []),
                        "sessions": [{"session": k, "members": [m["id"] for m in v]}
                                     for k, v in sorted(groups.items(), key=lambda kv: (kv[0] is None, kv[0] or ""))]})
        return {"teams": out}

    def put(self, p: Principal, name: str, body: TeamBody) -> dict:
        self._owner(p, "set an agent team")
        name, now = self._name(name), self.clock()
        narrowed: list[str] = []
        with self.db.session.begin() as s:
            team = s.get(TeamRow, name)
            if team is None:
                if s.scalar(select(TeamRow.name).where(TeamRow.controller == body.controller)) is not None:
                    raise ApiError(409, "conflict", "That agent already leads a team")
                if len(list(s.scalars(select(TeamRow.name)))) >= MAX_TEAMS:
                    raise ApiError(409, "conflict", "Too many teams")
                s.add(TeamRow(name=name, controller=body.controller, scopes=body.scopes, updated_at=now))
            else:
                team.controller, team.scopes, team.updated_at = body.controller, body.scopes, now
            if s.scalar(select(MemberRow.member).where(MemberRow.member == body.controller)) is not None:
                raise ApiError(409, "conflict", "A member cannot lead a team")
            for m in s.scalars(select(MemberRow).where(MemberRow.team == name)):
                kept = [sc for sc in m.scopes if within(sc, body.scopes)]
                if kept != m.scopes:
                    m.scopes, m.updated_at = kept, now
                    narrowed.append(m.member)
        self.audit.append("agent.team.set", p.as_dict(), None,
                          {"team": name, "controller": body.controller, "scopes": body.scopes, "narrowed": narrowed})
        return next(t for t in self.list(p)["teams"] if t["name"] == name)

    def delete(self, p: Principal, name: str) -> dict:
        self._owner(p, "remove an agent team")
        name = self._name(name)
        with self.db.session.begin() as s:
            if s.get(TeamRow, name) is None:
                raise ApiError(404, "not_found", "No such team")
            s.execute(delete(MemberRow).where(MemberRow.team == name))
            s.execute(delete(TeamRow).where(TeamRow.name == name))
        for a in self.actions.repo.list({"awaiting_approval"}):
            if a.type == HIRE_ACTION and a.params.get("team") == name:  # a hire into a gone team must not linger
                self.actions.repo.transition(a.id, {"awaiting_approval"}, "cancelled", self.clock(),
                                             decided_by=p.as_dict(), decided_at=self.clock())
        self.audit.append("agent.team.deleted", p.as_dict(), None, {"team": name})
        return {"name": name, "deleted": True}

    def _member(self, p: Principal, team: str, member: str, what: str) -> None:
        self._owner(p, what)
        self._name(team)
        AgentPrincipals.principal_id(member)

    def set_member_budget(self, p: Principal, team: str, member: str, budget: int) -> dict:
        self._member(p, team, member, "set a team member budget")
        with self.db.session.begin() as s:
            row = s.get(MemberRow, member)
            if row is None or row.team != team:
                raise ApiError(404, "not_found", "That agent is not on this team")
            row.budget_per_day, row.updated_at = budget, self.clock()
        self.audit.append("agent.team.budget_set", p.as_dict(), None, {"team": team, "member": member, "budget_per_day": budget})
        return next(t for t in self.list(p)["teams"] if t["name"] == team)

    def remove_member(self, p: Principal, team: str, member: str) -> dict:
        self._member(p, team, member, "remove a team member")
        with self.db.session.begin() as s:
            row = s.get(MemberRow, member)
            if row is None or row.team != team:
                raise ApiError(404, "not_found", "That agent is not on this team")
            s.delete(row)
        self.audit.append("agent.team.member_removed", p.as_dict(), None, {"team": team, "member": member})
        return next(t for t in self.list(p)["teams"] if t["name"] == team)
