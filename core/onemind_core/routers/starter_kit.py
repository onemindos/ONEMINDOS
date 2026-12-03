# SPDX-License-Identifier: Apache-2.0
"""GET /v1/starter-kit: the optional starter kit (real Market apps, Space layouts). Read only."""
from fastapi import Depends, FastAPI, Request

from ..auth import Principal
from ..context import Gateway
from ..errors import error_responses
from ..identity.scopes import register_route_scope
from ..starter_kit import StarterKit, load_kit, resolve
from .apps import app_rows

ORDER = 217
register_route_scope("GET,HEAD", r"/v1/starter-kit", ("apps:read",))  # same reach as the Market list


def register(app: FastAPI, gw: Gateway) -> None:
    kit = load_kit()
    principal = gw.principal

    @app.get("/v1/starter-kit", tags=["apps"], operation_id="apps.starter_kit.get", response_model=StarterKit,
             responses=error_responses(401), openapi_extra={"security": [{"bearer": ["*"]}]})
    def starter_kit(request: Request, p: Principal = Depends(principal)) -> StarterKit:
        """What the kit offers. Installing still goes through an app.install request an owner approves."""
        rows = [r for r in app_rows(gw) if all(f(request, p, r["id"]) for f in gw.app_filters)]
        return resolve(kit, rows)
