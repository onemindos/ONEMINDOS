# SPDX-License-Identifier: Apache-2.0
"""Native read-only views of on-box libraries."""
from fastapi import Depends, FastAPI, Request, Response

from ..auth import Principal
from ..builtin_apps.media.catalogue import CatalogKind, Catalogue, CatalogueView
from ..context import Gateway
from ..errors import error_responses
from ..identity import ctx_of
from ..identity.scopes import register_route_scope

ORDER = 271
ROUTE = "/v1/native-library/{kind}"
register_route_scope("GET,HEAD", r"/v1/native-library/[^/]+", ("apps:read",))


def register(app: FastAPI, gw: Gateway):
    catalogue = Catalogue(gw)
    app.state.native_library = catalogue

    @app.get(ROUTE, operation_id="nativelibrary.list", response_model=CatalogueView, tags=["native-library"],
             openapi_extra={"security": [{"bearer": ["apps:read"]}]}, responses=error_responses(401, 403, 422))
    def list_items(kind: CatalogKind, request: Request, response: Response, p: Principal = Depends(gw.principal)):
        """Read the selected installed Market engine for the signed-in owner."""
        registry = app.state.builtin_apps
        entry = registry.registry.get(kind)
        ctx = ctx_of(request)
        if not (ctx and ctx.session and p.is_owner and entry and registry.allows(entry, request, p)):
            raise app.state.identity.deny(p, "read a private library", reason="session_required", tell=True)
        if any(not check(request, p, catalogue.status(kind).engine) for check in gw.app_filters):
            raise app.state.identity.deny(p, "read a private library", reason="engine_access", tell=True)
        response.headers["Cache-Control"] = "no-store"
        return catalogue.read(kind)
