# SPDX-License-Identifier: Apache-2.0
"""Authenticated household offerings and explicit recipient decisions."""

from typing import Annotated
from uuid import NAMESPACE_URL, uuid5

from fastapi import Depends, FastAPI, Header, Request, Response

from ..auth import Principal
from ..builtin_apps.nearby import Change, Nearby, NearbyView
from ..context import Gateway
from ..errors import error_responses
from ..identity.scopes import register_route_scope

ORDER = 306
PATH = "/v1/nearby-share"
SECURITY = {"security": [{"bearer": ["files:use"]}]}
register_route_scope("GET,HEAD,POST", PATH, ("files:use",))


def register(app: FastAPI, gw: Gateway) -> None:
    nearby = Nearby(app, gw)
    app.state.nearby = nearby
    gw.on_startup(nearby.reclaim_staging)
    principal = Depends(gw.principal)
    errors = error_responses(401, 403, 404, 409, 413, 422, 429, 503)

    @app.get(PATH, operation_id="nearby.get", tags=["nearby"], response_model=NearbyView,
             responses=errors, openapi_extra=SECURITY)
    def get(request: Request, response: Response, p: Principal = principal):
        """List the signed-in household member's own nearby offers and eligible recipients."""
        response.headers["Cache-Control"] = "no-store"
        return nearby.view(nearby.session(request, p))

    @app.post(PATH, operation_id="nearby.change", tags=["nearby"], response_model=NearbyView,
              responses=errors, openapi_extra=SECURITY)
    def change(body: Change, key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=200)],
               request: Request, response: Response, p: Principal = principal):
        """Offer a file, or explicitly accept, decline or withdraw the offer."""
        response.headers["Cache-Control"] = "no-store"
        session = nearby.session(request, p)
        return nearby.apply(session, p, body, uuid5(NAMESPACE_URL, f"nearby:{session.id}:{key}"))
