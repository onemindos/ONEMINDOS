# SPDX-License-Identifier: Apache-2.0
"""Session-bound Calls signaling with no shared cache."""

from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, Header, Request, Response

from ..auth import Principal
from ..builtin_apps.calls import Calls, CallsView, Signal
from ..context import Gateway
from ..errors import error_responses
from ..identity.scopes import register_route_scope

ORDER = 264
PATH = "/v1/calls"
SECURITY = {"security": [{"bearer": ["apps:read"]}]}
register_route_scope("GET,HEAD,POST", PATH, None)


def register(app: FastAPI, gw: Gateway) -> None:
    calls = Calls(app, gw)
    app.state.calls = calls
    principal = Depends(gw.principal)
    errors = error_responses(401, 403, 404, 409, 422, 503)

    @app.get(PATH, operation_id="calls.get", tags=["calls"], response_model=CallsView,
             responses=errors, openapi_extra=SECURITY)
    def get(request: Request, response: Response, p: Principal = principal, summary: bool = False):
        """Read the configured relay and current signed-in participant's call."""
        response.headers["Cache-Control"] = "no-store"
        return calls.view(calls.session(request, p), summary, request.url.hostname)

    @app.post(PATH, operation_id="calls.signal", tags=["calls"], response_model=CallsView,
              responses=errors, openapi_extra=SECURITY)
    def signal(body: Signal, key: Annotated[UUID, Header(alias="Idempotency-Key")],
               request: Request, response: Response, p: Principal = principal):
        """Send a private call invitation, offer, answer or hang-up from your own session."""
        response.headers["Cache-Control"] = "no-store"
        return calls.signal(calls.session(request, p), body, key, request.url.hostname)
