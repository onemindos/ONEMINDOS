# SPDX-License-Identifier: Apache-2.0
"""The OneMind rail: the caller's moments, and their own choices about them (ONEMIND-EXPERIENCE §2.8, X3a).

Apps offer moments in-process through `app.state.moments.offer` (built-ins declare their kinds in the
registry manifest). People read them here, at most five, filtered by the box mode, and mute what they
do not want. Only `attention` moments may push, within the person's budget of at most three a day.
"""

from fastapi import Depends, FastAPI, Query, Request

from ..auth import Principal
from ..context import Gateway
from ..errors import error_responses
from ..identity.scopes import register_route_scope
from ..moments import Dismiss, Mode, MomentList, Moments, MomentSettings, MomentSettingsView

ORDER = 352
LIST = "/v1/me/moments"
SETTINGS = "/v1/me/moments/settings"
DISMISS = "/v1/me/moments/{moment_id}/dismiss"
register_route_scope("GET,HEAD", r"/v1/me/moments(/settings)?", ("notifications:read",))
register_route_scope("PUT", SETTINGS, ("notifications:write",))
register_route_scope("POST", r"/v1/me/moments/[^/]+/dismiss", ("notifications:read", "notifications:write"))


def register(app: FastAPI, gw: Gateway) -> None:
    moments = Moments(app, gw)
    app.state.moments = moments
    moments.register_producer("agents")
    gw.actions.proposal_listeners.append(moments.offer_proposal)

    def person(p: Principal = Depends(gw.principal)) -> Principal:
        if p.kind != "person":
            raise gw.actions._deny(p, "read moments (a person's own rail)")
        return p

    @app.get(LIST, tags=["moments"], operation_id="moments.list", response_model=MomentList,
             responses=error_responses(401, 403, 422),
             openapi_extra={"security": [{"bearer": ["notifications:read"]}]})
    def list_moments(request: Request, p: Principal = Depends(person),
                     mode: Mode | None = Query(default=None, description="Preview another mode; default: the box's mode")):
        """The caller's moments: at most five, attention first, filtered by the mode, with the reason for each."""
        return moments.list_for(p, request, mode)

    @app.get(SETTINGS, tags=["moments"], operation_id="moments.settings.get", response_model=MomentSettingsView,
             responses=error_responses(401, 403), openapi_extra={"security": [{"bearer": ["notifications:read"]}]})
    def get_settings(p: Principal = Depends(person)):
        """The caller's push budget (at most three a day), what it used, and the apps and kinds they muted."""
        return moments.settings(p.id)

    @app.put(SETTINGS, tags=["moments"], operation_id="moments.settings.put", response_model=MomentSettingsView,
             responses=error_responses(401, 403, 422), openapi_extra={"security": [{"bearer": ["notifications:write"]}]})
    def put_settings(body: MomentSettings, p: Principal = Depends(person)):
        """Replace the caller's own choices. The budget can be lowered, never raised above three."""
        return moments.save_settings(p.id, body)

    @app.post(DISMISS, tags=["moments"], operation_id="moments.dismiss", response_model=MomentSettingsView,
              responses=error_responses(401, 403, 404, 422),
              openapi_extra={"security": [{"bearer": ["notifications:read", "notifications:write"]}]})
    def dismiss(moment_id: str, body: Dismiss, request: Request, p: Principal = Depends(person)):
        """Hide one card for the caller, or mute its kind (Fewer like this) or its app (Not from this app)."""
        return moments.dismiss(p, request, moment_id, body.scope)
