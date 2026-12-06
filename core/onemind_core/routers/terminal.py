# SPDX-License-Identifier: Apache-2.0
"""The dashboard Terminal (worklist #35): `GET /v1/terminal`, `POST /v1/terminal/sessions`.

A shell on the box is root-equivalent (the admin account has sudo), so a ticket goes only to an owner who signed in with
a browser session and passed a fresh step-up. An agent, an app, the automation engine or an API token never gets one.
The WebSocket itself is core/onemind_core/terminal.py.
"""

from __future__ import annotations

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ..auth import Principal
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..identity.levels import TERMINAL_OP
from ..identity.scopes import register_route_scope
from ..identity.service import ctx_of
from ..terminal import TerminalBroker, TerminalMiddleware, TerminalSettings

# Route order in the app and in /openapi.json (routers/__init__.py): right after SSH (338).
ORDER = 339
OP = TERMINAL_OP  # identity/levels.py FRESH_OPS: a fixed L1 step-up, made in place by the SDK
OWNER_ONLY = {"security": [{"bearer": ["system:admin"]}]}

# The scope of /v1/system/controls and /v1/ssh: minted to no one, so only the owner role (every scope) holds it.
register_route_scope("GET,HEAD", r"/v1/terminal", ("system:admin",))
register_route_scope("POST", r"/v1/terminal/sessions", ("system:admin",))


class TerminalTarget(BaseModel):
    id: str
    name: str
    available: bool


class TerminalInfo(BaseModel):
    available: bool = Field(description="Whether this box can open a shell now (its terminal service is there)")
    reason: str | None = Field(description="terminal_unavailable when it cannot; null otherwise")
    message: str | None = Field(description="Why not, in plain words")
    user: str = Field(description="The account the shell logs in as (the box's admin, as for SSH)")
    idle_timeout_s: int
    max_session_s: int
    open_sessions: int
    max_sessions: int
    targets: list[TerminalTarget]
    machines_note: str
    cli_hint: str


class TerminalTicket(BaseModel):
    ticket: str = Field(description="Single use, for one minute: GET {path}?ticket=...&cols=..&rows=.. as a WebSocket")
    expires_at: str
    path: str
    idle_timeout_s: int


def register(app: FastAPI, gw: Gateway) -> None:
    broker = TerminalBroker(gw.settings.section(TerminalSettings),
                            lambda event, who, data: gw.audit.append(event, who or None, None, data), gw.clock)
    app.state.terminal = broker
    app.add_middleware(TerminalMiddleware, broker=broker)

    def owner(p: Principal, what: str) -> None:
        if not p.is_owner:
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": what, "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", "only an owner may open a terminal on the box")

    @app.get("/v1/terminal", tags=["system"], operation_id="terminal.get", response_model=TerminalInfo,
             responses=error_responses(401, 403), openapi_extra=OWNER_ONLY)
    def terminal_get(p: Principal = Depends(gw.principal)):
        """Whether the box can open a shell, as whom, and its timeouts (owner only)."""
        owner(p, "read the terminal")
        return broker.status()

    @app.post("/v1/terminal/sessions", tags=["system"], operation_id="terminal.sessions.create", status_code=201,
              response_model=TerminalTicket, responses=error_responses(401, 403, 409), openapi_extra=OWNER_ONLY)
    def terminal_session(request: Request, p: Principal = Depends(gw.principal)):
        """A one-minute, single-use ticket for the terminal WebSocket (`GET /v1/terminal/ws`). Owner only, from a
        signed-in browser session, after a fresh step-up (a password and authenticator code, or a passkey; 401
        step_up_required names it). 409 when this box has no terminal service or too many sessions are open. The
        start and end of the session are audited, never what is typed."""
        owner(p, "open a terminal")
        status = broker.status()
        if not status["available"]:
            raise ApiError(409, "conflict", status["message"], reason=status["reason"])
        if broker.at_capacity():
            raise ApiError(409, "conflict", "Too many terminal sessions are open. Close one first.", reason="too_many_sessions")
        identity = getattr(request.app.state, "identity", None)
        ctx = ctx_of(request)
        if identity is None or ctx is None or ctx.session is None:
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": "open a terminal", "reason": "session_required"})
            raise ApiError(403, "permission_denied", "A terminal opens only from a signed-in browser session, never with an "
                           "API token.", reason="session_required")
        via = identity.require_step_up(ctx, p, "open a terminal on the box", op=OP)
        out = broker.mint(p.as_dict())
        gw.audit.append("terminal.ticket", p.as_dict(), None, {"via": via, "expires_at": out["expires_at"]})
        return JSONResponse(status_code=201, content=out, headers={"Cache-Control": "no-store"})
