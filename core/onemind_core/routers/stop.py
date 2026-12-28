# SPDX-License-Identifier: Apache-2.0
"""C9 software Stop. Tightening is L0. Releasing a hold requires the owner's step-up."""

import re
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..auth import Principal
from ..catalog import APP_ID_RE
from ..context import Gateway
from ..errors import error_responses
from ..identity import ctx_of
from ..identity.scopes import register_route_scope
from ..jsonbody import JsonBody
from ..machines.spec import NAME_PATTERN
from ..stop import StopService

ORDER = 345  # agent, identity, fabric, and Machines adapters are registered
register_route_scope("GET,HEAD,POST", r"/v1/stop", ("*",))
register_route_scope("DELETE", r"/v1/stop/[^/]+", ("*",))

CATEGORIES = frozenset({"agents", "actions", "apps", "machines", "sessions", "tokens", "network", "physical"})
IdempotencyKey = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=200)]


class StopScope(JsonBody):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["everything", "category", "place", "node", "started_by", "app", "machine"]
    id: str | None = Field(default=None, min_length=1, max_length=100)

    @model_validator(mode="after")
    def valid_target(self):
        if (self.kind == "everything") != (self.id is None):
            raise ValueError("Everything takes no id. A scoped Stop requires the target id.")
        if self.kind == "category" and self.id not in CATEGORIES:
            raise ValueError("Unknown Stop category")
        if self.kind == "app" and not APP_ID_RE.fullmatch(self.id):
            raise ValueError("Invalid app ID")
        if self.kind == "machine" and not re.fullmatch(NAME_PATTERN, self.id):
            raise ValueError("Invalid virtual machine name")
        return self


class StopRequest(JsonBody):
    model_config = ConfigDict(extra="forbid")
    scope: StopScope
    level: Literal["pause", "freeze", "safe_state"]
    duration: Literal["15m", "1h", "until_resumed"]


class StopTarget(BaseModel):
    kind: str
    id: str
    status: Literal["confirmed", "unconfirmed"]
    detail: str


class StopView(StopRequest):
    id: str
    active: bool
    created_at: str
    expires_at: str | None
    resumed_at: str | None
    targets: list[StopTarget]


def register(app: FastAPI, gw: Gateway) -> None:
    stop = StopService(gw, app)
    app.state.stop = stop
    app.state.agent_stop.scoped_hold = stop.agent_held
    app.state.agent_stop.update_bus = stop.update_kill_switch_bus
    gw.actions.stop_held = stop.action_held
    fabric = gw.actions.handlers.get("node.join")
    if fabric is not None:
        fabric.agent_held = app.state.agent_stop.held
    gw.on_startup(stop.start)
    gw.on_shutdown(stop.close)

    options = {"tags": ["stop"], "openapi_extra": {"security": [{"bearer": ["*"]}]}}

    @app.get("/v1/stop", operation_id="stop.list", response_model=list[StopView],
             responses=error_responses(401, 403), **options)
    def listing(p: Principal = Depends(gw.principal)):
        stop.owner_only(p)
        return stop.listing()

    @app.post("/v1/stop", operation_id="stop.apply", response_model=StopView,
              responses=error_responses(401, 403, 404, 409, 422), **options)
    def apply(body: StopRequest, request: Request, key: IdempotencyKey, p: Principal = Depends(gw.principal)):
        return stop.activate(p, ctx_of(request), body.model_dump(mode="json"), key)

    @app.delete("/v1/stop/{stop_id}", operation_id="stop.resume", response_model=StopView,
                responses=error_responses(401, 403, 404, 409, 422), **options)
    def resume(stop_id: str, request: Request, _key: IdempotencyKey, p: Principal = Depends(gw.principal)):
        stop.owner_only(p)
        app.state.identity.require_step_up(ctx_of(request), p, "release this software Stop",
                                           op="stop.resume", target=stop_id)
        return stop.resume(p, stop_id)
