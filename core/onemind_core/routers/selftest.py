# SPDX-License-Identifier: Apache-2.0
"""K4: `GET /v1/selftest`, the box walks its own read tools and reports works, partly or broken per feature."""
from fastapi import Depends, FastAPI

from ..auth import Principal
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..identity.scopes import register_route_scope
from ..selftest import SelftestView, walk

ORDER = 345  # after /mcp (140): it walks that endpoint

register_route_scope("GET,HEAD", r"/v1/selftest", ("nodes:read",))


def register(app: FastAPI, gw: Gateway) -> None:
    def reader(p: Principal = Depends(gw.principal)) -> Principal:
        # Like /v1/status: owner, adult and agent read; guests and children do not.
        if not (p.is_owner or p.role in ("adult", "agent")):
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": "read selftest", "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", f"{p.kind}/{p.role} may not run the self-test")
        return p

    @app.get("/v1/selftest", tags=["status"], operation_id="selftest.run", response_model=SelftestView,
             response_model_by_alias=True, responses=error_responses(401, 403),
             openapi_extra={"security": [{"bearer": ["nodes:read"]}]})
    def run_selftest(p: Principal = Depends(reader)):
        """Read every read tool this caller may use, once, and say per feature: works, partly (off, not set up
        or not allowed), broken or skipped (needs input). Read only: nothing on the box changes."""
        return walk(app.state.mcp_endpoint, p)
