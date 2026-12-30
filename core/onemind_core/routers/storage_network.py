# SPDX-License-Identifier: Apache-2.0
"""Network locations in Storage (#718, item 303): another NAS's share, mounted read-only on this box.

GET  /v1/storage/network                  owner: what the box says now about each location, never a sign-in
POST /v1/storage/network                  owner: files storage.network.connect, approved with the owner's passkey
GET  /v1/storage/network/requests/{id}    the owner who asked: the exact target, which the action itself never names
POST /v1/storage/network/{id}/disconnect  owner: disconnects exactly the connection named by its generation

The logic is in netlocations.py. There is no route that searches the network or mounts anything else.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI, Header, Path, Response
from fastapi.responses import JSONResponse

from ..apimodels import Action as ActionModel
from ..auth import Principal
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..identity.scopes import register_route_scope
from ..netlocations import (
    ID_RE,
    NetworkLocationConnectRequest,
    NetworkLocationDisconnectRequest,
    NetworkLocation,
    NetworkLocationRequest,
    NetworkLocations,
    NetworkLocationService,
)

ORDER = 311  # after storage (310)
OWNER_SECURITY = {"security": [{"bearer": ["*"]}]}
# Every scope is asked for, as for SMB shares: a scoped token never reaches these.
register_route_scope("GET,HEAD,POST", r"/v1/storage/network", ("*",))
register_route_scope("GET,HEAD", r"/v1/storage/network/requests/[^/]+", ("*",))
register_route_scope("POST", r"/v1/storage/network/[^/]+/disconnect", ("*",))


def register(app: FastAPI, gw: Gateway) -> None:
    svc = NetworkLocationService(gw, gw.actions.app_secrets.key)  # set by routers/secrets.py (ORDER 160)
    svc.register()
    app.state.network_locations = svc

    def owner(p: Principal = Depends(gw.principal)) -> Principal:
        if p.kind != "person" or not p.is_owner:
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": "network locations", "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", "only an owner manages network locations")
        return p

    @app.get("/v1/storage/network", tags=["storage"], operation_id="storage.network.list",
             responses=error_responses(401, 403), response_model=NetworkLocations, openapi_extra=OWNER_SECURITY)
    def network_list(response: Response, _: Principal = Depends(owner)):
        """Each network location with its state, read from the box now. Owners only."""
        response.headers["Cache-Control"] = "no-store"
        return svc.view()

    @app.get("/v1/storage/network/requests/{action_id}", tags=["storage"], operation_id="storage.network.request",
             responses=error_responses(401, 403, 404, 409), response_model=NetworkLocationRequest,
             openapi_extra=OWNER_SECURITY)
    def network_request(action_id: Annotated[str, Path(max_length=64)], response: Response, p: Principal = Depends(owner)):
        """The exact NAS and share of a waiting request. Only the owner who asked reads it, and must before approving."""
        response.headers["Cache-Control"] = "no-store"
        return svc.preview(p, action_id)

    @app.post("/v1/storage/network", tags=["storage"], operation_id="storage.network.connect", status_code=202,
              response_model=ActionModel, openapi_extra=OWNER_SECURITY,
              responses={200: {"description": "Idempotent replay", "model": ActionModel}, **error_responses(401, 403, 409, 422)})
    def network_connect(req: NetworkLocationConnectRequest, p: Principal = Depends(owner),
                        idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=200)):
        """Ask to connect one share, read-only. Nothing is contacted until the same owner approves with a passkey."""
        action, created = svc.request(p, req, idempotency_key)
        return JSONResponse(status_code=202 if created else 200, content=action,
                            headers={"Location": f"/v1/actions/{action['id']}"})

    @app.post("/v1/storage/network/{location_id}/disconnect", tags=["storage"], operation_id="storage.network.disconnect",
              response_model=NetworkLocation, responses=error_responses(401, 403, 404, 409, 422),
              openapi_extra=OWNER_SECURITY)
    def network_disconnect(location_id: Annotated[str, Path(pattern=ID_RE)], req: NetworkLocationDisconnectRequest,
                           p: Principal = Depends(owner)):
        """Disconnect one exact connection. Taking access away needs no approval; it is audited. The answer's state is
        "disconnected" only when the box confirmed it, else "uncertain" or what the box says now."""
        return svc.disconnect(p, location_id, req.generation)
