# SPDX-License-Identifier: Apache-2.0
"""Pick up where you left off: GET, PUT and DELETE /v1/me/continuity (continuity.py has the rules)."""
from typing import Annotated

from fastapi import Depends, FastAPI, Query, Response

from ..auth import Principal
from ..context import Gateway
from ..continuity import ContinuityStore, DeviceId, PickUp, PickUps, Publish
from ..errors import ApiError, error_responses
from ..identity.scopes import register_route_scope

ORDER = 217
PATH = "/v1/me/continuity"
SECURITY = {"security": [{"bearer": ["*"]}]}

# Like /v1/me/spaces, the handler checks the caller is a person.
register_route_scope("GET,HEAD,PUT,DELETE", PATH, None)


def register(app: FastAPI, gw: Gateway) -> None:
    store = ContinuityStore(gw.db)

    def person(p: Principal = Depends(gw.principal)) -> Principal:
        if p.kind != "person":
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": "me.continuity", "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", "only a person has devices to pick up from")
        return p

    @app.put(PATH, operation_id="me.continuity.publish", tags=["me"], response_model=PickUp,
             responses=error_responses(401, 403, 422), openapi_extra=SECURITY)
    def publish(body: Publish, response: Response, p: Principal = Depends(person)) -> PickUp:
        """Tell the box what this device has open (a pointer only). Kept for 12 hours, one per device."""
        response.headers["Cache-Control"] = "no-store"
        return store.publish(p.id, body, gw.clock())

    @app.get(PATH, operation_id="me.continuity.list", tags=["me"], response_model=PickUps,
             responses=error_responses(401, 403, 422), openapi_extra=SECURITY)
    def pick_up(response: Response, device: Annotated[DeviceId, Query(description="this device's id; its own pointer is left out")],
                p: Principal = Depends(person)) -> PickUps:
        """What the person's other devices have open now, newest first. Only the caller's own, never anyone else's."""
        response.headers["Cache-Control"] = "no-store"
        return PickUps(items=store.others(p.id, device, gw.clock()))

    @app.delete(PATH, operation_id="me.continuity.stop", tags=["me"], status_code=204,
                responses=error_responses(401, 403, 422), openapi_extra=SECURITY)
    def stop(device: Annotated[DeviceId, Query(description="the device that stops sharing; its pointer is deleted now")],
             p: Principal = Depends(person)) -> Response:
        store.stop(p.id, device)
        return Response(status_code=204)
