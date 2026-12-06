# SPDX-License-Identifier: Apache-2.0
"""Contract §3: the action ledger routes (request, list, get, approve, deny)."""

from __future__ import annotations

import asyncio
import logging
import re
from contextlib import suppress
from typing import Literal
from urllib.parse import urlencode

from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from ..actions import ActionRequest, ActionRequestBody, ApprovalInput, DesktopInstallActionRequest, FeatureActionRequest
from ..agent_stop import is_agent
from ..ai_policy import actions_for_agent
from ..apimodels import Action
from ..appsecrets.api import SealedInput
from ..auth import Principal
from ..boxbundle import CONFIG_APPLY
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..identity.approver_keys import DeviceSignature
from ..jsonbody import JsonBody
from .identity import PasswordProof, PasswordTotpProof
from ..plugins.actions import own_actions, own_action
from ..taint import agent_answer, answer_source, rest_source
from .apps import app_rows


log = logging.getLogger(__name__)
DEFAULT_LIMIT, MAX_LIMIT = 100, 500
SWEEP_EVERY, SWEEP_BATCH = 60.0, 500  # seconds between passes; list_due's batch size
ActionState = Literal["requested", "awaiting_approval", "accepted", "dispatched", "succeeded", "failed",
                      "outcome_unknown", "expired", "cancelled"]


class OverrideInput(BaseModel):
    """F-7 owner override (override.py): why, and the app id typed as confirmation."""

    model_config = ConfigDict(extra="forbid")
    reason: str = Field(max_length=2000)
    confirm: str = Field(max_length=200)


class RememberApproval(JsonBody):
    """Gateway permissions PR 12: the rule exactly as approve-options returned it under remember.rule."""

    model_config = ConfigDict(extra="forbid")
    rule: dict = Field(description="the rule approve-options returned; stored only if its hash is the one the passkey signed")


class ApproveBody(JsonBody):
    """§12.4: optional approve body. `webauthn` is the passkey assertion over approve-options' challenge.

    sealed: the app's secrets form for app.install (appsecrets/); override: the F-7 owner override.
    """

    plan_sha256: str | None = Field(default=None, max_length=200)
    sealed: SealedInput | None = None
    override: OverrideInput | None = None
    accept_licence: str | None = Field(
        default=None, max_length=200,
        description="#173: the app id typed by the owner to accept a licence class that is not green "
        "(blocked or unknown). Required to approve app.install for such an app; ignored otherwise.",
    )
    accept_scan: str | None = Field(
        default=None, max_length=200,
        description="The app id typed by the owner to install an app whose images all ship in this OS image with "
        "the scan the release shipped, when that scan was more than 7 days old on the release date (the approval "
        "answered 409 with reason scan_unconfirmed and the plan's offline.scan shows the date); ignored otherwise.",
    )
    webauthn: dict | None = None
    password_totp: PasswordTotpProof | None = None
    # D-045: or the account password alone, for an L1 tier (approve-options method=password).
    password: PasswordProof | None = None
    box_code: str | None = Field(default=None, max_length=12, description="D-028 / N-1 b: the code the box's own "
                                 "screen shows, when approve-options said box_code_required")
    # #702: or a phone approver key's signature over approve-options' device_payload (identity guard).
    device_signature: DeviceSignature | None = None
    # #723 hold-to-approve: how long the approve control was held, in ms (a physical action needs
    # at least actions.HOLD_MIN_MS, with a passkey assertion and plan_sha256).
    hold_ms: int | None = Field(default=None, ge=0, le=600000)
    # I15: how the approve control was used. A spoken or gestured approval is refused outright: an
    # approval stays a tap, a key or a hold on a screen. Clients that do not say are unchanged.
    input: Literal["touch", "key", "voice", "gesture"] | None = None
    # Gateway permissions PR 12: approve and remember. Stored only when its canonical hash is the one bound into
    # the passkey challenge, and only after the approval itself went through.
    remember: RememberApproval | None = None


# Route order in the app and in /openapi.json (routers/__init__.py).
ORDER = 150

# G-03: the one opt-out from plan binding on POST /v1/actions/{id}/approve. The value names the old
# client (e.g. "onemind-cli/0.2") and only a name in LEGACY_CLIENTS counts: a missing, malformed or
# unknown name means the approval must carry plan_sha256. The name is the part before the first "/"
# (the version), compared case-insensitively. Each use logs a warning. Removal date: no later than the
# 1.0 release; delete this set, the header and the opt-out together (docs/DECISIONS.md follow-up).
LEGACY_CLIENT_HEADER = "OneMind-Legacy-Client"
LEGACY_CLIENTS: frozenset[str] = frozenset({"onemind-cli", "onemind-secrets", "onemind-mobile", "onemind-sdk"})
_LEGACY_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,63}")
_log = logging.getLogger("onemind.actions")


def legacy_client(request: Request) -> str | None:
    name = request.headers.get(LEGACY_CLIENT_HEADER)
    if name is None:
        return None
    if not _LEGACY_NAME.fullmatch(name) or name.split("/", 1)[0].lower() not in LEGACY_CLIENTS:
        _log.warning("approve: %s names an unknown legacy client, plan_sha256 is required", LEGACY_CLIENT_HEADER)
        return None
    _log.warning("approve: legacy client %r approves without plan_sha256; it must be updated", name)
    return name


def register(app: FastAPI, gw: Gateway) -> None:
    actions = gw.actions
    principal = gw.principal

    def taint_rest_reads(request: Request, p: Principal) -> None:
        """AIG-04: an agent that reads over REST is tainted like one that reads over MCP (taint.py).

        Marked when the caller is known, before the route runs: a read that then fails still counts,
        which can only make the agent wait for a person, never the other way round.
        """
        if is_agent(p):
            source = rest_source(request.scope)
            if source is not None:
                actions.taint.mark(p.id, source)

    gw.principal_guards.append(taint_rest_reads)

    def seen_by(p: Principal, rows: list[dict]) -> list[dict]:
        if not p.is_owner:
            # Keep the decision status visible without exposing either copy of the configuration.
            rows = [
                {**a, "params": {}, "plan": None, "plan_sha256": None} if a["type"] == CONFIG_APPLY else a
                for a in rows
            ]
        if not p.is_owner:
            # Keep the decision status visible without exposing either copy of the configuration.
            rows = [
                {**a, "params": {}, "plan": None, "plan_sha256": None} if a["type"] == CONFIG_APPLY else a
                for a in rows
            ]
        # aiPolicy (#165): an app's tool output reaches an agent only when the app allows app data
        # to go to an AI, the same rule as the MCP tools. People and plugins see the action as stored.
        if is_agent(p):
            return actions_for_agent(rows, lambda: app_rows(gw))
        for view in gw.action_views:  # identity: required_level on a request waiting for approval (D-028)
            rows = [view(r) for r in rows]
        return rows

    def postable_feature_types() -> list[str]:
        # Only a type registered with a params model is filed through POST /v1/actions; the rest
        # (backup.*, migrate.*, storage.*) have their own routes.
        return sorted(t for t, spec in actions.feature_types.items() if spec.params_model is not None)

    build = app.openapi

    def openapi() -> dict:
        # Feature action types (source.*, exposure.*, ...) are registered at startup, after the models
        # are defined, so the published variant lists them here: /openapi.json never offers a type the
        # server refuses (an unregistered one is a 422 at the body, like a bad lifecycle type).
        doc = build()
        feature = doc.get("components", {}).get("schemas", {}).get("FeatureActionRequest")
        if feature and (posted := postable_feature_types()):
            feature["properties"]["type"] = {"type": "string", "enum": posted, "title": "Type"}
        return doc

    app.openapi = openapi  # type: ignore[method-assign]

    @app.post(
        "/v1/actions",
        tags=["actions"],
        status_code=201,
        operation_id="actions.create",
        responses={
            201: {"model": Action, "description": "Created, in awaiting_approval"},
            200: {"model": Action, "description": "Idempotent replay: the action created earlier with this idempotency_key"},
            **error_responses(401, 403, 404, 409, 422, 429),
        },
    )
    def create_action(req: ActionRequestBody, request: Request, p: Principal = Depends(principal)):
        if isinstance(req, FeatureActionRequest) and req.type not in postable_feature_types():
            # Same 422 a lifecycle body with a bad type gets: only registered types are requests.
            raise RequestValidationError([{"type": "literal_error", "loc": ("body", "type"),
                                           "msg": f"unknown action type {req.type!r}", "input": req.type}])
        canonical = (req.canonical() if isinstance(req, DesktopInstallActionRequest)
                     else ActionRequest.model_validate(req.model_dump()))
        body, created = actions.create(p, canonical)
        if is_agent(p):  # AIG-04: the agent's answer carries no third-party text (taint.agent_answer)
            body = agent_answer(body)
            if source := answer_source(request.scope, body):
                actions.taint.mark(p.id, source)
        # An idempotent replay returns the stored action, result included.
        return JSONResponse(status_code=201 if created else 200, content=seen_by(p, [body])[0])

    @app.get(
        "/v1/actions", tags=["actions"], operation_id="actions.list",
        responses={200: {"model": list[Action], "headers": {"Link": {"description": "rel=next when more pages follow", "schema": {"type": "string"}}}}, **error_responses(401, 422)},
    )
    def list_actions(
        p: Principal = Depends(principal),
        limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT, description="Page size, newest first"),
        cursor: str | None = Query(None, max_length=200, description="Opaque; from the Link rel=next of the previous page"),
        state: ActionState | None = Query(None, description="Only actions in this state"),
    ):
        if p.kind == "plugin":
            return own_actions(gw, p)
        rows, nxt = actions.page(limit, cursor, state)
        headers = {}
        if nxt:
            q = {"limit": str(limit), "cursor": nxt, **({"state": state} if state else {})}
            headers["Link"] = f'</v1/actions?{urlencode(q)}>; rel="next"'
        return JSONResponse(seen_by(p, rows), headers=headers)

    # Undecided actions past expires_at are expired by a sweep too, so a listing never has to do it.
    sweeper: dict[str, asyncio.Task] = {}

    async def sweep_loop():
        while True:
            try:
                if await asyncio.to_thread(actions.sweep_expired) >= SWEEP_BATCH:
                    continue  # a full batch: more may be due, go again at once
            except Exception:  # one failed pass must not end the sweep
                log.exception("action expiry sweep failed")
            await asyncio.sleep(SWEEP_EVERY)

    async def sweep_start():
        sweeper["task"] = asyncio.create_task(sweep_loop())

    async def sweep_stop():
        if task := sweeper.pop("task", None):
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    gw.on_startup(sweep_start)
    gw.on_shutdown(sweep_stop)

    @app.get(
        "/v1/actions/{action_id}", tags=["actions"], operation_id="actions.get",
        responses={200: {"model": Action}, **error_responses(401, 404, 422)},
    )
    def get_action(action_id: str, p: Principal = Depends(principal)):
        if p.kind == "plugin":
            return own_action(gw, p, action_id)
        return seen_by(p, [actions.get(action_id)])[0]

    @app.post(
        "/v1/actions/{action_id}/approve", tags=["actions"], operation_id="actions.approve",
        responses={200: {"model": Action}, **error_responses(401, 403, 404, 409, 422)},
    )
    def approve_action(
        action_id: str, request: Request, body: ApproveBody | None = None, p: Principal = Depends(principal)
    ):
        """Approve an action (owner only). When the action has a plan_sha256, the body must name it: none is
        409 plan_unchecked, another one 409 plan_changed. Only a client that names itself in the
        OneMind-Legacy-Client header may leave it out; the audit line records that client."""
        if body and body.input in ("voice", "gesture"):
            raise ApiError(403, "permission_denied", "Approving needs a person on a screen: a tap, a key or a hold, "
                           "not a voice or a gesture", reason="approval_not_by_voice")
        for guard in gw.approval_guards:  # identity: passkey step-up (F-2); raises to refuse
            guard(p, action_id, body.model_dump() if body else {}, request)
        # G-03: an approval names the plan the owner read (contract §12.4). Only a client that names
        # itself in LEGACY_CLIENT_HEADER may approve unbound, and the audit line records which one;
        # OneMind-API-Version: 1 always binds.
        legacy = legacy_client(request)
        strict = legacy is None or request.headers.get("OneMind-API-Version") == "1"
        extra = ApprovalInput(
            legacy_client=None if strict else legacy,
            sealed=body.sealed.model_dump(exclude_none=True) if body and body.sealed else None,
            override=body.override.model_dump() if body and body.override else None,
            accept_licence=body.accept_licence if body else None,
            accept_scan=body.accept_scan if body else None,
            webauthn=bool(body and body.webauthn),
            verified_presence=bool(getattr(request.state, "action_bound_proof", False)),
            hold_ms=body.hold_ms if body else None,
        )
        rule = getattr(request.state, "remember_rule", None)
        if body is not None and body.remember is not None and rule is None:  # no guard bound it to a passkey
            raise ApiError(401, "unauthenticated", "approve and remember needs your passkey", reason="step_up_required")
        if rule is not None:  # checked again just before the yes, so the rule is never half made
            request.app.state.identity.remember_creatable(rule)
        action = actions.approve(p, action_id, body.plan_sha256 if body else None, strict, extra)
        svc = getattr(request.app.state, "automation", None)
        if rule is not None and svc is not None:
            from ..automation.policies import PolicyBody

            made = svc.policies.create(p, PolicyBody.model_validate(rule),
                                       approval=getattr(request.state, "remember_approval", "passkey"),
                                       created_from=action_id)
            if isinstance(action, dict):
                action = {**action, "remembered_policy": made["id"]}
        for observe in gw.approval_observers:
            observe(request, p, action)
        return action

    @app.post(
        "/v1/actions/{action_id}/deny", tags=["actions"], operation_id="actions.deny",
        responses={200: {"model": Action}, **error_responses(401, 403, 404, 409, 422)},
    )
    def deny_action(action_id: str, p: Principal = Depends(principal)):
        return actions.deny(p, action_id)
