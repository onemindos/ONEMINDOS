# SPDX-License-Identifier: Apache-2.0
"""Owner-session-only Find endpoints, after the paired-device registry."""
from typing import Annotated

from fastapi import Depends, FastAPI, Header, Path, Request, Response

from ..actions import FeatureAction
from ..apimodels import Action
from ..auth import Principal
from ..builtin_apps.find import Find, FindConsent, FindUpdate, FindView, RING
from ..context import Gateway
from ..errors import error_responses
from ..identity.scopes import register_route_scope

ORDER = 263
BASE = "/v1/find"
DEVICE = BASE + "/device"
RING_REQUEST = BASE + "/devices/{device_id}/ring"
SECURITY = {"security": [{"bearer": ["*"]}]}
Key = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128)]
register_route_scope("GET,HEAD", BASE, None)
register_route_scope("PUT", DEVICE, None)
register_route_scope("POST", r"/v1/find/devices/[^/]+/ring", None)


def register(app: FastAPI, gw: Gateway) -> None:
    if "find" not in app.state.builtin_apps.registry:
        return
    find = Find(app, gw)
    app.state.find = find
    gw.actions.register_type(RING, FeatureAction("actuate", find.queue_ring))
    principal = Depends(gw.principal)
    errors = error_responses(401, 403, 404, 409, 422, 503)

    @app.get(BASE, operation_id="find.list", tags=["find"], openapi_extra=SECURITY, response_model=FindView, responses=errors)
    def list_devices(request: Request, response: Response, p: Principal = principal):
        """List the signed-in owner's devices and their last voluntarily shared coordinates."""
        response.headers["Cache-Control"] = "no-store"
        return find.view(find.session(request, p))

    @app.put(DEVICE, operation_id="find.update_device", tags=["find"], openapi_extra=SECURITY, response_model=FindConsent, responses=errors)
    def update_device(body: FindUpdate, request: Request, response: Response, key: Key, p: Principal = principal):
        """Change this install's consent, share one fix, or accept a pending sound request."""
        response.headers["Cache-Control"] = "no-store"
        return find.update(find.session(request, p), body, p, key)

    @app.post(RING_REQUEST, operation_id="find.request_ring", tags=["find"], openapi_extra=SECURITY, response_model=Action, responses=errors)
    def request_ring(request: Request, device_id: Annotated[str, Path(pattern=r"^mdv_[a-f0-9]{24}$")],
                     key: Key,
                     p: Principal = principal):
        """Ask the owner to approve a short-lived sound request for one of their devices."""
        return find.request_ring(find.session(request, p), device_id, p, key)
