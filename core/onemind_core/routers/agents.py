# SPDX-License-Identifier: Apache-2.0
"""CORE-SEC-6 (#159): the agent kill switch, GET and PUT /v1/agents/kill-switch (agent_stop.py).
AIG-03 (#167): owner controls for AI agent principals (budget, cancel, resume), owner only.
#627: the owner registers or removes an agent's NATS public key (account AGENTS, agents_nats.py);
cancelling an agent removes its key too, so it is refused on its next NATS connect.
#1322 review (D-028, D-029): Resume after a cancel, a budget raise and registering or replacing a NATS
key add power, so each needs the owner's body-bound L2 step-up (levels.STEP_UP_ROWS). Cancel, a lower
budget and removing a key stay immediate. When an agent identity ends (ActionService.retire_agent) its
raised budget and standing approvals end with it, and its NATS user is revoked and the cutoff confirmed.

Any signed-in person may read it (an adult or guest should see why the AI went quiet); only the
owner changes it. While it is on, every agent principal is refused at the door, this route included.
"""

from __future__ import annotations

import asyncio
import contextlib
import re
from typing import Any, Literal

from fastapi import Depends, FastAPI, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..agent_access import JoinedAgent
from ..agent_connect import CONNECT_ACTION, connect_action
from ..agent_runs import AgentRuns
from ..agent_discovery import (JOIN_ACTION, AgentDiscovery, AgentDiscoveryView, AgentJoinRow, AgentSubjectBinding,
                               Connection)
from ..agent_lobby import AgentLobby
from ..agent_principals import MAX_BUDGET_PER_DAY, AgentPrincipals
from ..agent_rpc import AgentRpc
from ..agent_teams import AgentTeams, MemberBudgetBody, TeamBody
from ..agents_nats import AgentNatsKeys
from ..agent_stop import AgentStop
from ..apimodels import PrincipalRef
from ..auth import Principal
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..identity import ctx_of
from ..identity.scopes import register_route_scope
from ..identity.settings import IdentitySettings
from ..jsonbody import JsonBody
from ..natsconf import AgentBinding
from ..taint_store import INPUT_KINDS, MAX_ACCEPT, NAME_RE, AgentInputs, TaintStore

# Route order in the app and in /openapi.json (routers/__init__.py).
ORDER = 155  # right after actions: its approval guard must see the actions it refuses

TAGS = ["agents"]
# Identity endings the owner's own key routes cause: the route revokes the old key itself.
OWN_KEY_CHANGES = frozenset({"nats_key_replaced", "nats_key_removed"})

# Scope rows are registered once, at import (#323): register() runs per app and must not grow the
# global registry. PUT is owner only: its row asks for every scope. Later rows override earlier
# ones (scopes.required_scopes), so the AIG-03 catch-all comes first and the kill-switch rows win.
register_route_scope("GET,HEAD,PUT,POST", r"/v1/agents(/.*)?", ("users:admin",))
register_route_scope("GET,HEAD", r"/v1/agents/kill-switch", ("instance:read",))
register_route_scope("PUT", r"/v1/agents/kill-switch", ("*",))
register_route_scope("DELETE", r"/v1/agents/[^/]+/nats-key", ("users:admin",))
register_route_scope("DELETE", r"/v1/agents/teams/[^/]+(/members/[^/]+)?", ("users:admin",))  # MH-17, owner only
register_route_scope("GET,HEAD", r"/v1/agents/[^/]+/inputs", ("users:admin",))
register_route_scope("PUT", r"/v1/agents/[^/]+/inputs", ("*",))  # owner only: it can loosen an agent


class KillSwitch(BaseModel):
    """The agent kill switch. `on: true` means every AI agent is refused until the owner turns it off."""

    model_config = ConfigDict(extra="allow")
    on: bool
    changed_by: PrincipalRef | None = None
    changed_at: str | None = Field(default=None, description="RFC 3339 time of the last change; null if never changed")
    reason: str | None = None
    broker_cutoff_confirmed: bool | None = None


class KillSwitchBody(JsonBody):
    model_config = ConfigDict(extra="forbid")
    # JsonBody: JSON true/false only; lax mode took 0 and 1 (found by api-fuzz).
    on: bool = Field(description="true stops every AI agent; false lets them work again")
    reason: str | None = Field(default=None, description="Why, for the audit record (at most 500 characters)")

    # Checked here rather than as maxLength in the schema: a constrained `reason` would renumber the
    # shared generated `Reason` type in the Python SDK for every other route.
    @field_validator("reason")
    @classmethod
    def _short(cls, v: str | None) -> str | None:
        if v is not None and len(v) > 500:
            raise ValueError("reason is at most 500 characters")
        return v


RUN_AGENT_RE = re.compile(r"^[a-z0-9_-]{1,63}(\.[a-z0-9_-]{1,63}){0,31}$")  # one subject token per dotted part


class AgentRunRecord(BaseModel):
    """One signed step of a run: prompt, chunk summary, question, approval link or outcome."""

    seq: int = Field(description="Position in the AGENT_RUNS stream")
    kind: Literal["prompt", "chunk", "question", "approval", "outcome"]
    at: str | None = None
    detail: dict[str, Any]
    signature: Literal["verified", "invalid", "unsigned"] = Field(
        description="The gateway's Agent-Sender signature on the record, checked now against its stored subject and body")


class AgentRun(BaseModel):
    run_id: str
    agent: str
    started_at: str | None = None
    state: Literal["running", "completed", "failed"]
    reason: str | None = Field(default=None, description="Why a run failed, for example gateway_restarted")
    records: list[AgentRunRecord]


class AgentRunHistory(BaseModel):
    state: Literal["ready", "unavailable", "off"] = Field(
        description="off: the hub has no NATS; unavailable: the ledger could not be read now; ready: runs is the history")
    runs: list[AgentRun]


class AgentView(BaseModel):
    id: str
    budget_per_day: int
    used_24h: int
    pending_approvals: int
    cancelled: bool
    cancelled_at: str | None = None


class AgentCancelled(AgentView):
    requests_cancelled: int
    tokens_revoked: int
    nats_disconnect_confirmed: bool | None = Field(
        default=None, description="null: the agent had no NATS user; false: its user is removed from the "
                                  "accounts file but the broker has not confirmed the cutoff yet")


class AgentNatsKey(BaseModel):
    """An agent's NATS user in account AGENTS (#627). `nkey` null: the agent has no NATS user."""

    id: str
    account: str
    nkey: str | None = None
    added_at: str | None = None
    inbox_prefix: str
    binding: AgentSubjectBinding | None = Field(
        default=None, description="MH-3: the subjects the key is bound to; null: agents.*.<name>.*.* (before MH-3)")
    subjects: list[str] = Field(description="what the agent may publish and subscribe on, besides replies")
    request_subject: str | None = None
    tools: list[str] = Field(description="Tools are checked through the approved gateway grant")
    disconnect_confirmed: bool | None = None


class NatsKeyBody(JsonBody):
    model_config = ConfigDict(extra="forbid")
    nkey: str = Field(description="the agent's NATS user public key (U...); the seed stays with the agent")
    binding: AgentSubjectBinding | None = Field(
        default=None, description="MH-3: bind the key to agents.<verb>.<harness>.<owner>.<instance> (what a stock "
        "Synadia plugin uses); leave it out to keep agents.*.<name>.*.*")


class LobbyCandidate(BaseModel):
    """MH-6: an unknown key that signed in and waits for the owner. It may only publish heartbeat_subject."""

    nkey: str
    pairing_code: str = Field(description="compare with the code the agent shows (XXXX-XXXX)")
    first_seen: str
    expires_at: str = Field(description="the broker disconnects it then and the hub drops it")
    last_heartbeat: str | None = None
    heartbeat_subject: str


class AgentLobbyView(BaseModel):
    enabled: bool = Field(description="false: the auth callout is off, so unknown keys are refused outright")
    open: bool = Field(description="false while every agent is stopped: unknown keys are refused")
    ttl_seconds: int
    limit: int = Field(description="how many unknown keys may wait at once")
    candidates: list[LobbyCandidate]


class LobbyApproveBody(JsonBody):
    model_config = ConfigDict(extra="forbid")
    pairing_code: str = Field(max_length=16, description="the code the agent shows (XXXX-XXXX)")
    name: str = Field(pattern=r"^agent:[a-z0-9_-]{1,63}$", description="the agent's name on this hub")
    binding: AgentSubjectBinding | None = Field(default=None,
                                                description="MH-3: optional subject binding, as for nats-key")


class AgentInputsView(BaseModel):
    """What an agent can read that the gateway cannot see, and the taint that follows from it."""

    id: str
    external_inputs: list[str] = Field(description="web, email, files, chat (a host with many chats), app, plugin or agent")
    declared: bool = Field(description="false: the list is the default for this kind of principal (every agent and plugin is exposed until the owner declares otherwise)")
    exposed: bool = Field(description="true when external_inputs is not empty")
    permanently_tainted: bool = Field(description="an exposed agent is tainted all the time: no standing approval accepts its requests")
    accept_injection_risk: list[str] = Field(description="write types the owner accepted the risk for; recorded, not yet in effect")
    accept_injection_risk_effective: bool = Field(description="always false until the permission engine reads the flag")
    updated_at: str | None = None
    updated_by: str | None = None


class AgentInputsBody(JsonBody):
    model_config = ConfigDict(extra="forbid")
    external_inputs: list[Literal["web", "email", "files", "chat"]] = Field(
        max_length=len(INPUT_KINDS), description="the outside text this agent can read; empty means none (owner only)")
    accept_injection_risk: list[str] = Field(default_factory=list, max_length=MAX_ACCEPT,
                                             description="write action types the owner accepts the injection risk for")


class TeamMember(BaseModel):
    id: str
    scopes: list[str] = Field(description="a subset of the team ceiling")
    budget_per_day: int
    used_24h: int
    session: str | None = None
    approved_by: str | None = None


class TeamPendingHire(BaseModel):
    action_id: str = Field(description="the agent.team.hire request waiting in Approvals; only the owner approves it")
    member: str
    scopes: list[str]
    budget_per_day: int
    session: str | None = None
    requested_by: str | None = None


class TeamSession(BaseModel):
    session: str | None = Field(description="the harness session the members run in; null: not set")
    members: list[str]


class TeamView(BaseModel):
    """MH-17: one team in the org chart: its controller, ceiling, members, sessions and hires waiting."""

    name: str
    controller: str
    scopes: list[str] = Field(description="the ceiling: no member holds a scope outside it")
    updated_at: str | None = None
    members: list[TeamMember]
    pending_hires: list[TeamPendingHire]
    sessions: list[TeamSession]


class TeamList(BaseModel):
    teams: list[TeamView]


class TeamDeleted(BaseModel):
    name: str
    deleted: bool


class BudgetBody(JsonBody):
    model_config = ConfigDict(extra="forbid")
    budget_per_day: int = Field(ge=0, le=MAX_BUDGET_PER_DAY)


def register(app: FastAPI, gw: Gateway) -> None:
    stop = AgentStop(gw)
    gw.principal_guards.append(stop.refuse_agent_request)
    gw.approval_guards.append(stop.refuse_agent_approval)
    app.state.agent_stop = stop
    principal = gw.principal

    @app.get("/v1/agents/kill-switch", operation_id="agents.kill_switch.get", tags=TAGS,
             response_model=KillSwitch, responses=error_responses(401, 403))
    def get_kill_switch(_: Principal = Depends(principal)):
        return stop.state()

    @app.put("/v1/agents/kill-switch", operation_id="agents.kill_switch.set", tags=TAGS,
             response_model=KillSwitch, responses=error_responses(401, 403, 422))
    def set_kill_switch(body: KillSwitchBody, request: Request, p: Principal = Depends(principal)):
        if not body.on and p.is_owner:
            app.state.identity.require_step_up(ctx_of(request), p, "release Stop all AI",
                                               op="stop.resume", target="agents:global")
        return stop.set(p, body.on, body.reason)

    # AIG-03 routes come after the kill switch so /v1/agents/kill-switch is not read as an agent name.
    svc = AgentPrincipals(gw.db, gw.actions, gw.audit, gw.clock)

    def rewrite_accounts() -> None:  # the fabric service writes the one accounts file (routers/net.py)
        fabric = gw.actions.handlers.get("node.join")
        if fabric is not None:
            fabric.write_accounts()

    keys = AgentNatsKeys(gw.db, gw.audit, gw.clock, apply=rewrite_accounts,
                         confirm=lambda nkeys: app.state.stop.confirm_agent_disconnect(nkeys))

    def revoke_bus_access(pid: str, reason: str) -> None:
        if reason not in OWN_KEY_CHANGES:  # the owner's key route has already taken the old key out
            keys.revoke(pid, reason)

    gw.actions.agent_retired.extend([svc.retire, revoke_bus_access])

    def step_up(request: Request, p: Principal, what: str, op: str, target: str, body: dict) -> str:
        """The owner's body-bound step-up at the row levels.STEP_UP_ROWS names for op (L2 by default)."""
        return request.app.state.identity.require_step_up(ctx_of(request), p, what, op=op, target=target, body=body)

    gw.actions.agent_key_join = keys.join_approved

    def leave_bus(principal_id: str) -> None:
        if keys._row(principal_id) is not None:  # only a harness app has a key to drop
            keys.remove(None, principal_id, why="app removed")

    gw.actions.agent_key_leave = leave_bus

    def register_key(request: Request, p: Principal, name: str, nkey: str, binding: AgentBinding | None,
                     what: str, body: dict) -> dict:
        """#1322 review: registering or replacing an agent's NATS key needs the owner's body-bound step-up
        (agents.nats_key.set), on the key route and on a lobby approval alike. Sending the saved key again only
        retries the broker write; a new key is a new holder, so what the old identity was granted ends first."""
        pid = keys.validate_set(p, name, nkey)
        saved = keys.saved_key(pid)
        if saved == nkey:
            return keys.set(p, pid, nkey, binding)
        via = step_up(request, p, what, "agents.nats_key.set", pid, body)
        if saved is not None:
            gw.actions.retire_agent(pid, "nats_key_replaced", strict=True)
        return keys.set(p, pid, nkey, binding, via=via)

    @app.get("/v1/agents", operation_id="agents.list", tags=TAGS,
             responses={200: {"model": list[AgentView]}, **error_responses(401, 403)})
    def list_agents(p: Principal = Depends(principal)):
        return svc.list(p)

    discovery = AgentDiscovery(gw.db, gw.clock, enforce_role_scopes=gw.settings.section(IdentitySettings).enforce_role_scopes,
                               rewrite=keys.rewrite, disconnect_confirmed=keys.confirm_pending)
    app.state.agent_discovery = discovery
    gw.bus.agent_observer = discovery.ingest
    gw.bus.agent_registration = discovery.ingest_registration
    gw.bus.agent_rpc = AgentRpc(app, gw)

    def require_bound_credential(_request, caller: Principal):
        if caller.kind != "agent" or isinstance(caller, JoinedAgent):
            return
        with gw.db.session() as session:
            if session.get(AgentJoinRow, caller.id) is not None:
                raise gw.actions._deny(caller, "use a credential outside the agent's approved registration")

    gw.principal_guards.append(require_bound_credential)
    gw.actions.register_type(JOIN_ACTION, discovery.action())
    gw.actions.register_type(CONNECT_ACTION, connect_action(gw.registry, gw.audit))  # MH-11

    @app.get("/v1/agents/discovered", operation_id="agents.discovered", tags=TAGS,
             response_model=AgentDiscoveryView, responses=error_responses(401, 403),
             openapi_extra={"security": [{"bearer": ["users:admin"]}]})
    def discovered_agents(response: Response, p: Principal = Depends(principal)):
        """Recent broker signals from registered agent keys, and the scopes of active API grants."""
        if not p.is_owner:
            raise gw.actions._deny(p, "read agent discovery")
        response.headers["Cache-Control"] = "no-store"
        connection: Connection = "live" if gw.bus.connected else "disconnected" if gw.bus.url else "off"
        return discovery.view(connection)

    runs = AgentRuns(gw.bus, gw.clock)
    app.state.agent_runs = runs  # routers/legacy.py (ORDER 349) records Legacy's turns here
    sweep: dict[str, asyncio.Task] = {}

    @gw.on_startup
    async def _sweep_open_runs() -> None:  # MH-13: runs a restart left open are marked failed, never retried
        if gw.bus.url:
            sweep["task"] = asyncio.create_task(runs.sweep_once(), name="agent-runs-sweep")

    @gw.on_shutdown
    async def _stop_sweep() -> None:
        task = sweep.pop("task", None)
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task

    @app.get("/v1/agents/{name}/runs", operation_id="agents.runs", tags=TAGS,
             response_model=AgentRunHistory, responses=error_responses(401, 403, 422),
             openapi_extra={"security": [{"bearer": ["users:admin"]}]})
    async def agent_runs(name: str, response: Response, p: Principal = Depends(principal)):
        """The latest runs of one agent from the AGENT_RUNS ledger, newest first. Owner only."""
        if not p.is_owner:
            raise gw.actions._deny(p, "read agent run history")
        token = name.removeprefix("agent:")
        if not RUN_AGENT_RE.fullmatch(token):
            raise ApiError(422, "conflict", "That is not an agent name")
        response.headers["Cache-Control"] = "no-store"
        return await runs.history(token)

    lobby = AgentLobby(gw.db, gw.audit, gw.clock, closed=lambda: stop.held(None))
    app.state.agent_lobby = lobby  # routers/net.py enables it with the auth callout
    discovery.lobby_heard = lobby.heard

    def owner_binding(body: NatsKeyBody | LobbyApproveBody, p: Principal) -> AgentBinding | None:
        try:  # the owner check in keys.set comes first: a non-owner learns nothing about the binding
            return AgentBinding(**body.binding.model_dump()) if body.binding is not None and p.is_owner else None
        except ValueError as exc:
            raise ApiError(422, "conflict", str(exc)) from None

    @app.get("/v1/agents/lobby", operation_id="agents.lobby.list", tags=TAGS, response_model=AgentLobbyView,
             responses=error_responses(401, 403), openapi_extra={"security": [{"bearer": ["users:admin"]}]})
    def lobby_list(response: Response, p: Principal = Depends(principal)):
        """MH-6: unknown agent keys waiting for the owner, with candidate rights (heartbeat only) until they expire."""
        response.headers["Cache-Control"] = "no-store"
        return lobby.get(p)

    @app.post("/v1/agents/lobby/approve", operation_id="agents.lobby.approve", tags=TAGS,
              responses={200: {"model": AgentNatsKey}, **error_responses(401, 403, 404, 409, 422, 503)},
              openapi_extra={"security": [{"bearer": ["users:admin"]}]})
    def lobby_approve(body: LobbyApproveBody, request: Request, p: Principal = Depends(principal)):
        """MH-6, owner only: register the waiting key that shows this pairing code under `name` (the same
        step-up as PUT /v1/agents/{name}/nats-key, bound to this request's body)."""
        if body.name == "agent:legacy" and p.is_owner:
            raise ApiError(422, "conflict", "Legacy's name belongs to the hub runtime")
        binding = owner_binding(body, p)
        return lobby.approve(p, body.pairing_code, lambda nkey: register_key(
            request, p, body.name, nkey, binding, "approve an agent waiting in the lobby",
            body.model_dump(mode="json", exclude_unset=True)))

    teams = AgentTeams(gw.db, gw.actions, gw.audit, gw.clock, svc)
    app.state.agent_teams = teams
    TEAM_OWNER = {"security": [{"bearer": ["users:admin"]}]}

    # MH-17 routes sit before /v1/agents/{name} so "teams" is not read as an agent name.
    @app.get("/v1/agents/teams", operation_id="agents.teams.list", tags=TAGS, response_model=TeamList,
             responses=error_responses(401, 403), openapi_extra=TEAM_OWNER)
    def list_teams(response: Response, p: Principal = Depends(principal)):
        """MH-17, owner only: every team with its controller, ceiling, members, sessions and hires waiting."""
        response.headers["Cache-Control"] = "no-store"
        return teams.list(p)

    @app.put("/v1/agents/teams/{team}", operation_id="agents.teams.set", tags=TAGS, response_model=TeamView,
             responses=error_responses(401, 403, 409, 422), openapi_extra=TEAM_OWNER)
    def set_team(team: str, body: TeamBody, p: Principal = Depends(principal)):
        """MH-17, owner only: create a team or change its controller and ceiling. Lowering the ceiling cuts members' scopes to fit."""
        return teams.put(p, team, body)

    @app.delete("/v1/agents/teams/{team}", operation_id="agents.teams.delete", tags=TAGS, response_model=TeamDeleted,
                responses=error_responses(401, 403, 404, 422), openapi_extra=TEAM_OWNER)
    def delete_team(team: str, p: Principal = Depends(principal)):
        """MH-17, owner only: dissolve a team; its members keep their agent-wide budget and approvals."""
        return teams.delete(p, team)

    @app.put("/v1/agents/teams/{team}/members/{member}/budget", operation_id="agents.teams.member_budget",
             tags=TAGS, response_model=TeamView, responses=error_responses(401, 403, 404, 422), openapi_extra=TEAM_OWNER)
    def set_member_budget(team: str, member: str, body: MemberBudgetBody, p: Principal = Depends(principal)):
        """MH-17, owner only: the daily request budget of one member."""
        return teams.set_member_budget(p, team, member, body.budget_per_day)

    @app.delete("/v1/agents/teams/{team}/members/{member}", operation_id="agents.teams.member_remove",
                tags=TAGS, response_model=TeamView, responses=error_responses(401, 403, 404, 422), openapi_extra=TEAM_OWNER)
    def remove_member(team: str, member: str, p: Principal = Depends(principal)):
        """MH-17, owner only: take a member off the team. A new hire goes through the agent.team.hire action."""
        return teams.remove_member(p, team, member)

    @app.get("/v1/agents/{name}", operation_id="agents.get", tags=TAGS,
             responses={200: {"model": AgentView}, **error_responses(401, 403, 422)})
    def get_agent(name: str, p: Principal = Depends(principal)):
        return svc.get(p, name)

    inputs = AgentInputs(gw.db, gw.audit, gw.catalog, gw.clock)
    app.state.agent_inputs = inputs
    gw.actions.agent_forgotten = inputs.forget
    gw.actions.taint.attach(
        TaintStore(gw.db), inputs.exposure,
        lambda event, pid, data: gw.audit.append(event, {"id": pid, "kind": "agent"}, None, data))

    @app.get("/v1/agents/{name}/inputs", operation_id="agents.inputs.get", tags=TAGS,
             responses={200: {"model": AgentInputsView}, **error_responses(401, 403, 422)},
             openapi_extra={"security": [{"bearer": ["users:admin"]}]})
    def get_inputs(name: str, p: Principal = Depends(principal)):
        if not p.is_owner:  # an agent that could read its own rules and taint could shape requests to fit
            gw.audit.append("authz.denied", p.as_dict(), None,
                            {"attempted": "read agent inputs", "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", f"{p.kind}/{p.role} may not read what an agent reads")
        return inputs.view(AgentPrincipals.principal_id(name))

    @app.put("/v1/agents/{name}/inputs", operation_id="agents.inputs.set", tags=TAGS,
             responses={200: {"model": AgentInputsView}, **error_responses(401, 403, 422)},
             openapi_extra={"security": [{"bearer": ["*"]}]})
    def set_inputs(name: str, body: AgentInputsBody, request: Request, p: Principal = Depends(principal)):
        # Declaring fewer inputs loosens an agent, and accepting a risk does too: owner only, and a
        # fresh passkey sign-in once passkeys are active, like a standing approval (F-2). Adding an
        # input or removing an accepted risk only tightens, which stays at L0 (D-028).
        pid = AgentPrincipals.principal_id(name)
        ident = getattr(request.app.state, "identity", None)
        via = None  # how the owner proved presence; only asked (and audited) when this loosens
        if (ident is not None and p.is_owner and NAME_RE.fullmatch(pid)
                and inputs.loosens(pid, body.external_inputs, body.accept_injection_risk)):
            via = ident.require_step_up(ctx_of(request), p, "declare what an agent reads", op="agents.inputs.set",
                                        target=name, body=body.model_dump(mode="json"))
        before = set(inputs.inputs(pid, "agent")) if NAME_RE.fullmatch(pid) else set()
        out = inputs.set(p, pid, body.external_inputs, body.accept_injection_risk, via=via)
        if set(body.external_inputs) - before:
            # Gateway permissions PR 9: it now reads more outside text, so the rules naming it wait for the
            # owner to confirm them again (the AIG-04 guard refuses its tainted requests either way).
            svc = getattr(request.app.state, "automation", None)
            if svc is not None:
                svc.policies.pause_naming(pid if pid.startswith("agent:") else f"agent:{pid}", "became_exposed")
        return out

    @app.put("/v1/agents/{name}/budget", operation_id="agents.budget.set", tags=TAGS,
             responses={200: {"model": AgentView}, **error_responses(401, 403, 422)})
    def set_budget(name: str, body: BudgetBody, request: Request, p: Principal = Depends(principal)):
        svc.owner_only(p, "set an agent budget")
        pid = AgentPrincipals.principal_id(name)
        via = None  # lowering only tightens (L0); a raise needs L2
        if body.budget_per_day > svc.budget(pid):
            via = step_up(request, p, "raise an agent's budget", "agents.budget.set", pid, body.model_dump(mode="json"))
        return svc.set_budget(p, pid, body.budget_per_day, via=via)

    @app.post("/v1/agents/{name}/cancel", operation_id="agents.cancel", tags=TAGS,
              responses={200: {"model": AgentCancelled}, **error_responses(401, 403, 422, 503)})
    def cancel_agent(name: str, p: Principal = Depends(principal)):
        out = svc.cancel(p, name)
        # The cancel stands even if a listener fails; a failed accounts write is reported (503) and a
        # retried cancel takes the user line out (the revocation stays pending until confirmed).
        gw.actions.retire_agent(out["id"], "agent_cancelled", strict=True)
        return {**svc.view(out["id"]), "requests_cancelled": out["requests_cancelled"],
                "tokens_revoked": out["tokens_revoked"], "nats_disconnect_confirmed": bus_cutoff(out["id"])}

    def bus_cutoff(pid: str) -> bool | None:
        try:
            return keys.view(pid)["disconnect_confirmed"]
        except ValueError:  # a static or dotted id never had a NATS user
            return None

    @app.post("/v1/agents/{name}/resume", operation_id="agents.resume", tags=TAGS,
              responses={200: {"model": AgentView}, **error_responses(401, 403, 422)})
    def resume_agent(name: str, request: Request, p: Principal = Depends(principal)):
        svc.owner_only(p, "resume an agent")
        pid = AgentPrincipals.principal_id(name)
        via = step_up(request, p, "resume an agent", "agents.resume", pid, {}) if svc.cancelled(pid) else None
        return svc.resume(p, pid, via=via)

    @app.get("/v1/agents/{name}/nats-key", operation_id="agents.nats_key.get", tags=TAGS,
             responses={200: {"model": AgentNatsKey}, **error_responses(401, 403, 422)})
    def get_nats_key(name: str, p: Principal = Depends(principal)):
        return keys.get(p, name)

    @app.put("/v1/agents/{name}/nats-key", operation_id="agents.nats_key.set", tags=TAGS,
             responses={200: {"model": AgentNatsKey}, **error_responses(401, 403, 422, 503)})
    def set_nats_key(name: str, body: NatsKeyBody, request: Request, p: Principal = Depends(principal)):
        if name == "agent:legacy" and p.is_owner:
            raise ApiError(422, "conflict", "Legacy's name belongs to the hub runtime")
        # Bound to the fields the request sent (#1322's {"nkey"} body stays the same with MH-3's optional binding).
        return register_key(request, p, name, body.nkey, owner_binding(body, p), "register an agent's NATS key",
                            body.model_dump(mode="json", exclude_unset=True))

    @app.delete("/v1/agents/{name}/nats-key", operation_id="agents.nats_key.delete", tags=TAGS,
                responses={200: {"model": AgentNatsKey}, **error_responses(401, 403, 422, 503)})
    def delete_nats_key(name: str, p: Principal = Depends(principal)):
        if keys.get(p, name)["nkey"] is not None:  # owner only; ends the identity before the key goes
            gw.actions.retire_agent(name, "nats_key_removed", strict=True)
        return keys.remove(p, name)
