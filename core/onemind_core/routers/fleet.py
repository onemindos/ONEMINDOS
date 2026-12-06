# SPDX-License-Identifier: Apache-2.0
"""OneFleet: GET /v1/fleet, every machine and device that joined this OneMind in one list (fleet.py).

A read that joins existing sources; it adds no new way to change anything. The actions each member lists are
filed through their own existing routes, so the owner's approval and every check stay where they were.
"""

from __future__ import annotations

from fastapi import Depends, FastAPI, Request

from ..auth import Principal
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..fleet import FleetService, FleetView
from ..identity import ctx_of
from ..identity.scopes import register_route_scope

# Route order in the app and in /openapi.json (routers/__init__.py): right after the OS fleet and rollouts (335).
ORDER = 336

# The machines and devices are what /v1/nodes and /v1/os/fleet show: nodes:read, and (as for /v1/os/fleet) the
# household rule below, so guests and children do not see the fleet.
register_route_scope("GET,HEAD", r"/v1/fleet", ("nodes:read",))


def register(app: FastAPI, gw: Gateway) -> None:
    svc = FleetService(app.state, gw)
    app.state.fleet = svc  # the get_fleet MCP read tool (mcp/read_tools.py)

    @app.get("/v1/fleet", tags=["fleet"], operation_id="fleet.list", response_model=FleetView,
             responses=error_responses(401, 403), openapi_extra={"security": [{"bearer": ["nodes:read"]}]})
    def fleet_list(request: Request, p: Principal = Depends(gw.principal)):
        """Every machine (hub, workers, leaves), virtual machine, phone and app install, mesh device and integration
        device, with health, OS version, update and rollout state, position when known, and (owners only) the
        actions the API already offers for each. Owners, adults and agents; not guests or children."""
        if not (p.is_owner or p.role in ("adult", "agent")):
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": "read the fleet", "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", f"{p.kind}/{p.role} may not read the fleet")
        return svc.view(p, ctx_of(request))
