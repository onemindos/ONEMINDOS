# SPDX-License-Identifier: Apache-2.0
"""`GET /v1/appearance`: how the box looks, for the phone and the desktop app (TASKS-G, "theme from the box").

Read-only and self-service, like Home: a person gets their own choices from Home (`/v1/me/home`) plus the box's accent
colours and brand; an agent has no look and is refused. Changing the look stays a Home write (`PUT /v1/me/home`), so
there is one place that holds it. Supports `If-None-Match`, so a client that polls to stay live costs one 304.
"""
from fastapi import Depends, FastAPI, Request, Response

from ..appearance import AppearanceView, etag_of, resolve
from ..auth import Principal
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..home import HomeService
from ..identity.scopes import register_route_scope
from ..onboarding import OnboardingService

# After home (215): it reads the same document.
ORDER = 216

register_route_scope("GET,HEAD", r"/v1/appearance", None)


def register(app: FastAPI, gw: Gateway) -> None:
    homes = HomeService(gw.db)
    principal = gw.principal

    @app.get("/v1/appearance", operation_id="appearance.get", tags=["me"], response_model=AppearanceView,
             openapi_extra={"security": [{"bearer": ["auth"]}]},
             responses={304: {"description": "The ETag still matches."}, **error_responses(401, 403)})
    def read(request: Request, response: Response, p: Principal = Depends(principal)):
        if p.kind != "person":
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": "appearance", "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", "only a person has a look")
        stored = homes.stored(p.id)
        name = OnboardingService(gw.db).read()["box_name"] or gw.settings.instance_name
        view = resolve(stored, name)
        tag = etag_of(view)
        headers = {"ETag": tag, "Cache-Control": "no-store"}
        if request.headers.get("if-none-match", "").removeprefix("W/") == tag:
            return Response(status_code=304, headers=headers)
        response.headers.update(headers)
        return view
