# SPDX-License-Identifier: Apache-2.0
"""Update apps automatically from the OneMind catalogue: the switch and its wiring (appstore/autoupdate.py).

`GET /v1/update-policy/auto-update` says whether it is on, the standing approval it made, the maintenance window,
and per installed app whether the catalogue marks it as safe to update on its own (and if not, why).
`PUT /v1/update-policy/auto-update {"on": true|false}` turns it on (owner only, with the owner's step-up: it makes
a standing approval) or off (owner only, no step-up: ending a rule only narrows). The rule it makes is listed and
revocable under Standing approvals like any other.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI, Header, Request
from pydantic import BaseModel, ConfigDict, Field

from ..appstore.autoupdate import AutoUpdate
from ..auth import Principal
from ..context import Gateway
from ..errors import error_responses
from ..identity import ctx_of
from ..identity.scopes import register_route_scope
from ..jsonbody import JsonBody

# After app_releases and permissions (290): the health watch it extends, and the permission modes it sets.
ORDER = 295
PATH = "/v1/update-policy/auto-update"

# Reading is an update or automation read (like the update policy); changing it is `updates:admin`, which only the
# owner role holds, and the service refuses every principal that is not an owner (agents included).
register_route_scope("GET,HEAD", PATH, ("updates:read", "automation:read"))
register_route_scope("PUT", PATH, ("updates:admin",))


class AutoUpdateApp(BaseModel):
    app_id: str
    name: str
    eligible: bool = Field(description="the signed catalogue marks it as safe to update on its own (auto: true)")
    reason: str | None = Field(description="why the switch never covers it: not_marked_auto, not_in_the_signed_catalogue, "
                                           "tier_blocked, updated_with_the_os")


class AutoUpdateWindow(BaseModel):
    id: str
    name: str
    open_now: bool


class AutoUpdateView(BaseModel):
    """Automatic app updates from the OneMind catalogue: on or off, and what they cover."""

    on: bool
    policy_id: str | None = Field(description="the standing approval it made (Settings > Permissions > Standing approvals)")
    state: str | None = Field(description="that rule's state: active, paused, expired; null when there is none")
    paused_reason: str | None = None
    expires_at: str | None = Field(description="when the rule ends; null for a rule with no end date")
    forever: bool
    window: AutoUpdateWindow | None = Field(description="the maintenance window updates run in")
    apps: list[AutoUpdateApp]
    text: list[str] = Field(description="what it does, in plain words")


class AutoUpdateChange(JsonBody):
    model_config = ConfigDict(extra="forbid")
    on: bool = Field(description="true: update the apps the catalogue marks auto: true without asking; false: stop")


def register(app: FastAPI, gw: Gateway) -> None:
    svc = AutoUpdate(
        gw, automation=lambda: app.state.automation,
        update_policy=lambda: getattr(app.state, "update_policy", None),
        appstore=lambda: getattr(app.state, "appstore", None),
        releases=lambda: getattr(app.state, "app_releases", None),
        proxy=lambda: getattr(app.state, "app_proxy", None),
        modes=lambda: getattr(getattr(app.state, "permissions", None), "modes", None))
    app.state.app_autoupdate = svc
    app.state.automation.policies.auto_update_gate = svc.gate
    releases = getattr(app.state, "app_releases", None)
    if releases is not None:
        releases.auto = svc
    store = getattr(app.state, "appstore", None)
    if store is not None:
        store.watch.defer = svc.defer
    notify = getattr(app.state, "notify", None)
    if notify is not None:
        notify.quiet = svc.quiet
    gw.actions.after_dispatch.append(svc.after_dispatch)
    svc.attach()
    tags = ["updates"]

    def user_of(request: Request) -> str | None:
        ctx = ctx_of(request)
        return ctx.user.id if ctx is not None and ctx.user is not None else None

    @app.get(PATH, operation_id="updates.autoupdate.get", tags=tags, response_model=AutoUpdateView,
             openapi_extra={"security": [{"bearer": ["updates:read"]}]}, responses=error_responses(401))
    def get_auto_update(_: Principal = Depends(gw.principal)):
        """Whether apps update automatically from the OneMind catalogue, and which installed apps that covers."""
        return svc.status()

    @app.put(PATH, operation_id="updates.autoupdate.set", tags=tags, response_model=AutoUpdateView,
             openapi_extra={"security": [{"bearer": ["updates:admin"]}]}, responses=error_responses(401, 403, 409, 422))
    def set_auto_update(body: AutoUpdateChange, request: Request,
                        key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=200)],
                        p: Principal = Depends(gw.principal)):
        """Turn automatic app updates on (owner only, with the owner's step-up: it makes a standing approval) or off."""
        uid = user_of(request)
        if not body.on:
            return svc.turn_off(p, uid)
        via = "token"
        ident = getattr(app.state, "identity", None)
        if svc.needs_step_up(p, uid) and ident is not None:
            via = ident.require_step_up(ctx_of(request), p, "update apps automatically from the OneMind catalogue",
                                        op="updates.autoupdate.set", target="app-autoupdate",
                                        body=body.model_dump(mode="json"))
        return svc.turn_on(p, via, uid)
