# SPDX-License-Identifier: Apache-2.0
"""Calculator API."""
from typing import Annotated

from fastapi import Depends, FastAPI, Query, Request, Response
from pydantic import BaseModel

from ..auth import Principal
from ..builtin_apps.calculator import evaluate
from ..context import Gateway
from ..errors import error_responses
from ..identity.scopes import register_route_scope

ORDER = 137
ROUTE = "/v1/calculator"
register_route_scope("GET,HEAD", ROUTE, ("apps:read",))


class Calculation(BaseModel):
    result: str


def register(app: FastAPI, gw: Gateway):
    @app.get(ROUTE, operation_id="calculator.calculate", tags=["calculator"], response_model=Calculation,
             openapi_extra={"security": [{"bearer": ["apps:read"]}]}, responses=error_responses(401, 403, 422))
    def calculate(expression: Annotated[str, Query(min_length=1, max_length=160)],
                  request: Request, response: Response, p: Principal = Depends(gw.principal)):
        """Evaluate decimal arithmetic without storing the expression."""
        registry = app.state.builtin_apps
        entry = registry.registry.get("calculator")
        if not entry or not registry.allows(entry, request, p):
            raise app.state.identity.deny(p, "use Calculator", reason="app_access", tell=True)
        response.headers["Cache-Control"] = "no-store"
        return Calculation(result=evaluate(expression))
