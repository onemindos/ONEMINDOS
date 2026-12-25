# SPDX-License-Identifier: Apache-2.0
"""Contract §12.17: automation rules, runs, schedules, standing approvals, windows, kill switch."""

from __future__ import annotations

import re
from typing import Any, Literal

from fastapi import Depends, FastAPI, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from ..auth import Principal
from ..automation import AutomationService
from ..automation.cron import parse_ranges
from ..automation.engine import DryRunBody, PauseBody, RuleBody, RulePatch, RuleRevision
from ..automation.policies import Allow, Limits, PolicyBody, PolicyPatch
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..identity import ctx_of
from ..identity.scopes import register_route_scope
from ..ledger import iso

WINDOW_ID_RE = re.compile(r"^win_[a-z0-9_]{1,36}$")


class RevokeAllBody(BaseModel):
    """Revoke every rule naming one principal (a person: only rules naming agents they own), or every rule."""

    model_config = ConfigDict(extra="forbid")
    principal: str | None = Field(default=None, max_length=100,
                                  description="revoke every rule naming this principal; null (owner only) revokes every rule")


class WindowBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=80)
    tz: str = Field(default="box", max_length=64)
    ranges: list[dict]


class ApprovalPolicy(BaseModel):
    """A standing approval as the owner sees it (policies.to_json). Documents the answer for the SDK; the routes
    still return the service's dict unchanged."""

    id: str
    revision: int
    name: str | None
    allow: Allow
    limits: Limits
    window_id: str | None
    expires_at: str | None = Field(description="null for a forever rule")
    forever: bool = False
    notify_after: Literal["each", "digest", "silent"] = "digest"
    lapse_unused_days: int | None = Field(default=None, description="ends after this many days without a use")
    target: dict[str, Any] | None = None
    paused_reason: str | None = Field(default=None, description="why a paused rule waits for the owner")
    uses: int = Field(default=0, description="uses in total (max_uses counts these)")
    last_used_at: str | None = None
    review_due: bool = Field(default=False, description="a forever rule's 90-day review is due; it ends nothing")
    created_by: dict[str, Any]
    created_at: str
    state: Literal["active", "paused", "expired"] = Field(
        description="paused: waits until the owner confirms it again: a legacy wildcard rule migration paused, "
                    "a rule whose maintenance window was edited, or one naming an agent identity that ended")
    uses_24h: int = Field(description="requests it approved in the last 24 hours")


# Route order in the app and in /openapi.json (routers/__init__.py).
ORDER = 280

# Gateway permissions PR 9. Revoking only narrows: the owner, or a person for rules naming only agents they
# own (the handler checks). Editing and keeping are the owner's (the handler checks too). A rule paused because
# its agent changed is confirmed again with the existing POST .../confirm (L2).
register_route_scope("PATCH", r"/v1/approval-policies/[^/]+", ("*",))
register_route_scope("POST", r"/v1/approval-policies/[^/]+/keep", ("*",))
register_route_scope("POST", r"/v1/approval-policies/([^/]+/revoke|revoke-all)", ("tokens:self",))


def register(app: FastAPI, gw: Gateway) -> None:
    svc = AutomationService(gw)
    policies = svc.policies
    principal = gw.principal
    gw.actions.standing_approvals.append(lambda a: policies.decide(a, svc.paused()))
    gw.actions.agent_retired.append(policies.pause_for_agent)
    policies.can_file = gw.actions.can_file
    # Gateway permissions PR 9: what a request writes to and how much (FeatureAction.target_for / size_for),
    # and the triggers that pause a rule until the owner confirms it again (design §3.6.2 item 7).

    def target_of(action_type: str, params: dict | None):
        spec = gw.actions.feature_types.get(action_type)
        if spec is None or spec.target_for is None:
            return None
        return ("?", "?") if params is None else spec.target_for(params)

    def size_of(action_type: str, params: dict) -> tuple[int, int]:
        spec = gw.actions.feature_types.get(action_type)
        return spec.size_for(params) if spec is not None and spec.size_for is not None else (0, 1)

    policies.target_of = target_of
    policies.size_of = size_of

    def owned_agents(user_id: str | None) -> set[str]:
        if not user_id:
            return set()
        try:
            from ..identity.models import TokenRow
        except Exception:
            return set()
        from sqlalchemy import select

        with gw.db.session() as s:
            return set(s.scalars(select(TokenRow.principal_id).where(
                TokenRow.owner_user_id == user_id, TokenRow.kind.in_(("agent", "plugin")), TokenRow.revoked_at.is_(None))))

    def on_role_change(user_id: str, _role: str, _by) -> None:
        for name in owned_agents(user_id) | {f"person:{user_id}"}:
            policies.pause_naming(name, "owner_role_changed")

    def wire_identity() -> None:
        ident = getattr(app.state, "identity", None)
        if ident is not None and on_role_change not in ident.role_hooks:
            ident.role_hooks.append(on_role_change)
            ident.credential_hooks.append(policies.pause_naming)

    wire_identity()
    gw.events.subscribe(">", svc.on_event)
    gw.on_startup(svc.start)
    gw.on_shutdown(svc.stop)
    app.state.automation = svc

    tags = ["automation"]

    def step_up(request: Request, p: Principal, what: str, op: str | None = None, target: str = "",
                body: dict | None = None) -> str:
        """F-2: pre-approving agent actions adds power, so once passkeys are active it needs a fresh
        passkey sign-in, like put_access and create_user. Returns how presence was proved."""
        ident = getattr(app.state, "identity", None)
        if ident is None or not p.is_owner:
            return "token"  # non-owners are refused by the service with 403 right after
        return ident.require_step_up(ctx_of(request), p, what, op=op, target=target, body=body)

    # ---- rules ---------------------------------------------------------------------------------
    # Endpoint audit 2026-12-06: an agent that reads the owner's rules can shape its requests to fit one (as with
    # standing approvals, gap 3), and a guest has no business seeing the household's schedule. Rules and schedules
    # are for the owner and adults; an agent reads only the runs of rules it made. Refusals are audited.
    def household_reader(p: Principal, what: str) -> None:
        if not (p.kind == "person" and p.role in ("owner", "adult")):
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": what, "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", f"{p.kind}/{p.role} may not {what}")

    @app.get("/v1/automation/rules", operation_id="automation.rules.list", tags=tags, responses=error_responses(401, 403))
    def list_rules(p: Principal = Depends(principal)):
        household_reader(p, "read automation rules")
        return svc.list()

    @app.post("/v1/automation/rules", operation_id="automation.rules.create", tags=tags, status_code=201, responses=error_responses(401, 403, 404, 422))
    def create_rule(body: RuleBody, p: Principal = Depends(principal)):
        return JSONResponse(status_code=201, content=svc.create(p, body))

    @app.get("/v1/automation/rules/{rule_id}", operation_id="automation.rules.get", tags=tags, responses=error_responses(401, 403, 404))
    def get_rule(rule_id: str, p: Principal = Depends(principal)):
        household_reader(p, "read automation rules")
        return svc.get(rule_id)

    @app.patch("/v1/automation/rules/{rule_id}", operation_id="automation.rules.update", tags=tags, responses=error_responses(401, 403, 404, 409, 422))
    def update_rule(rule_id: str, body: RulePatch, p: Principal = Depends(principal)):
        return svc.update(p, rule_id, body)

    @app.post("/v1/automation/rules/{rule_id}/enable", operation_id="automation.rules.enable", tags=tags, responses=error_responses(401, 403, 404, 409))
    def enable_rule(rule_id: str, body: RuleRevision | None = None, p: Principal = Depends(principal)):
        return svc.enable(p, rule_id, body.expected_revision if body else None)

    @app.post("/v1/automation/rules/{rule_id}/disable", operation_id="automation.rules.disable", tags=tags, responses=error_responses(401, 403, 404))
    def disable_rule(rule_id: str, p: Principal = Depends(principal)):
        return svc.disable(p, rule_id)

    @app.delete("/v1/automation/rules/{rule_id}", operation_id="automation.rules.delete", tags=tags, status_code=204, responses=error_responses(401, 403, 404))
    def delete_rule(rule_id: str, p: Principal = Depends(principal)):
        svc.delete(p, rule_id)
        return Response(status_code=204)

    @app.post("/v1/automation/rules/{rule_id}/dry-run", operation_id="automation.rules.dry_run", tags=tags, responses=error_responses(401, 403, 404, 422))
    def dry_run(rule_id: str, body: DryRunBody | None = None, p: Principal = Depends(principal)):
        return svc.dry_run(p, rule_id, body or DryRunBody())

    @app.get("/v1/automation/runs", operation_id="automation.runs.list", tags=tags, responses=error_responses(401, 403, 422))
    def list_runs(rule_id: str | None = None, limit: int = Query(100, ge=1, le=500),
                  p: Principal = Depends(principal)):
        """The owner and adults see every run; an agent only the runs of rules it made itself."""
        if p.kind in ("agent", "plugin"):
            mine = {r.id for r in svc.repo.list_rules() if (r.created_by or {}).get("id") == p.id}
            if rule_id is not None and rule_id not in mine:
                return []
            return [run for run in svc.runs(rule_id, limit) if run["rule_id"] in mine] if mine else []
        household_reader(p, "read automation runs")
        return svc.runs(rule_id, limit)

    @app.get("/v1/automation/schedules", operation_id="automation.schedules.list", tags=tags, responses=error_responses(401, 403))
    def list_schedules(p: Principal = Depends(principal)):
        household_reader(p, "read automation schedules")
        return svc.schedules()

    # ---- kill switch ---------------------------------------------------------------------------
    @app.get("/v1/automation/state", operation_id="automation.state.get", tags=tags, responses=error_responses(401))
    def get_state(_: Principal = Depends(principal)):
        return svc.state()

    @app.post("/v1/automation/pause", operation_id="automation.pause", tags=tags, responses=error_responses(401, 403, 422))
    def pause(body: PauseBody | None = None, p: Principal = Depends(principal)):
        return svc.set_paused(p, True, (body or PauseBody()).reason)

    @app.post("/v1/automation/resume", operation_id="automation.resume", tags=tags, responses=error_responses(401, 403, 422))
    def resume(request: Request, body: PauseBody | None = None, p: Principal = Depends(principal)):
        body = body or PauseBody()
        if p.is_owner and svc.paused():  # Pause stays immediate; letting every rule run again needs L2
            step_up(request, p, "resume automation", op="automation.resume", body=body.model_dump(mode="json"))
        return svc.set_paused(p, False, body.reason)

    # ---- standing approvals --------------------------------------------------------------------
    @app.get("/v1/approval-policies", operation_id="approvals.policies.list", tags=tags,
             responses={200: {"model": list[ApprovalPolicy]}, **error_responses(401, 403)})
    def list_policies(p: Principal = Depends(principal)):
        # Gateway permissions design gap 3: the rules are the owner's. An agent that can read them can shape its
        # requests to fit one, so every other principal is refused (and the refusal is audited).
        if not p.is_owner:
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": "list standing approvals", "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", f"{p.kind}/{p.role} may not list standing approvals")
        policies.lapse_due(gw.clock())
        return [policies.to_json(x) for x in svc.repo.list_policies(with_paused=True)]

    @app.post("/v1/approval-policies", operation_id="approvals.policies.create", tags=tags, status_code=201,
              responses={201: {"model": ApprovalPolicy}, **error_responses(401, 403, 404, 422)})
    def create_policy(body: PolicyBody, request: Request, p: Principal = Depends(principal)):
        via = step_up(request, p, "create standing approval", op="approvals.policies.create",
                      body=body.model_dump(mode="json"))
        return JSONResponse(status_code=201, content=policies.create(p, body, approval=via))

    @app.post("/v1/approval-policies/{policy_id}/confirm", operation_id="approvals.policies.confirm", tags=tags,
              responses={200: {"model": ApprovalPolicy}, **error_responses(401, 403, 404, 409)}, openapi_extra={"security": [{"bearer": ["*"]}]})
    def confirm_policy(policy_id: str, request: Request, p: Principal = Depends(principal)):
        step_up(request, p, "confirm standing approval", op="approvals.policies.confirm", target=policy_id)
        return policies.confirm(p, policy_id)

    def caller_user(request: Request) -> str | None:
        ctx = ctx_of(request)
        return ctx.user.id if ctx is not None and ctx.user is not None else None

    @app.patch("/v1/approval-policies/{policy_id}", operation_id="approvals.policies.update", tags=tags,
               responses=error_responses(401, 403, 404, 409, 422), openapi_extra={"security": [{"bearer": ["*"]}]})
    def update_policy(policy_id: str, body: PolicyPatch, request: Request, p: Principal = Depends(principal)):
        # Narrowing applies at once: the owner editing it is the approval. Widening is the security.settings
        # row (L2 by default, D-028), bound to this rule and this exact change.
        if not p.is_owner:
            policies._owner_only(p, "edit standing approvals")
        direction, _ = policies.plan_revision(policy_id, body)
        via = step_up(request, p, "widen a standing approval", op="approvals.policies.update", target=policy_id,
                      body=body.model_dump(mode="json", exclude_unset=True)) if direction == "widen" else None
        return policies.revise(p, policy_id, body, via)

    @app.post("/v1/approval-policies/{policy_id}/revoke", operation_id="approvals.policies.revoke", tags=tags,
              responses=error_responses(401, 403, 404), openapi_extra={"security": [{"bearer": ["tokens:self"]}]})
    def revoke_policy(policy_id: str, request: Request, p: Principal = Depends(principal)):
        # One tap, no step-up (L0): ending a rule only narrows (design §3.6.2 item 3).
        if not (p.kind == "person" and p.role in ("owner", "adult")):  # people who can own an agent
            policies._owner_only(p, "revoke standing approvals")
        return policies.revoke(p, policy_id, owned_agents(caller_user(request)))

    @app.post("/v1/approval-policies/revoke-all", operation_id="approvals.policies.revoke_all", tags=tags,
              responses=error_responses(401, 403, 422), openapi_extra={"security": [{"bearer": ["tokens:self"]}]})
    def revoke_all(body: RevokeAllBody, request: Request, p: Principal = Depends(principal)):
        if not (p.kind == "person" and p.role in ("owner", "adult")):
            policies._owner_only(p, "revoke standing approvals")
        return {"revoked": policies.revoke_all(p, body.principal, owned_agents(caller_user(request)))}

    @app.post("/v1/approval-policies/{policy_id}/keep", operation_id="approvals.policies.keep", tags=tags,
              responses=error_responses(401, 403, 404), openapi_extra={"security": [{"bearer": ["*"]}]})
    def keep_policy(policy_id: str, p: Principal = Depends(principal)):
        return policies.keep(p, policy_id)

    @app.delete("/v1/approval-policies/{policy_id}", operation_id="approvals.policies.delete", tags=tags, status_code=204,
                responses=error_responses(401, 403, 404))
    def delete_policy(policy_id: str, p: Principal = Depends(principal)):
        policies.delete(p, policy_id)
        return Response(status_code=204)

    # ---- maintenance windows -------------------------------------------------------------------
    def window_json(w: dict) -> dict:
        return {"id": w["id"], "name": w["name"], "tz": w["tz"], "ranges": w["ranges"],
                "updated_at": iso(w["updated_at"]), "open_now": policies.window_is_open(w["id"], gw.clock())}

    @app.get("/v1/windows", operation_id="windows.list", tags=tags, responses=error_responses(401))
    def list_windows(_: Principal = Depends(principal)):
        return [window_json(w) for w in svc.repo.list_windows()]

    @app.put("/v1/windows/{window_id}", operation_id="windows.put", tags=tags, responses=error_responses(401, 403, 422))
    def put_window(window_id: str, body: WindowBody, request: Request, p: Principal = Depends(principal)):
        if not p.is_owner:
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": "edit windows", "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", f"{p.kind}/{p.role} may not edit windows")
        via = step_up(request, p, "edit a maintenance window")  # a window is what a standing approval waits for
        if not WINDOW_ID_RE.match(window_id):
            raise ApiError(422, "conflict", "window ids look like win_<lower-case name>")
        try:
            parse_ranges(body.ranges)
            svc.tz(body.tz)
        except ValueError as exc:
            raise ApiError(422, "conflict", str(exc)) from None
        old = svc.repo.get_window(window_id)
        changed = old is None or (old["tz"], old["ranges"]) != (body.tz, body.ranges)
        # §12.17: editing a window a standing approval uses bumps that approval's revision. A rule is bound to
        # the window it was reviewed with (#1322 review): new hours pause it until the owner confirms it (L2),
        # before the new hours take effect, so the rule never runs in hours nobody approved it for.
        bumped = svc.repo.bump_policies_for_window(window_id, pause=changed)
        svc.repo.put_window(window_id, body.name, body.tz, body.ranges, gw.clock())
        gw.audit.append("automation.window.updated", p.as_dict(), None,
                        {"window_id": window_id, "tz": body.tz, "ranges": body.ranges, "policies_bumped": bumped,
                         "policies_paused": bumped if changed else [], "approval": via})
        return window_json(svc.repo.get_window(window_id))  # type: ignore[arg-type]
