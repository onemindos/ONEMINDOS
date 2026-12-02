# SPDX-License-Identifier: Apache-2.0
"""Studio plans only bundled templates using the owner-approved custom app path."""

from typing import Literal

from fastapi import Depends, FastAPI
from pydantic import BaseModel, ConfigDict, Field

from ..auth import Principal
from ..builtin_apps.studio.templates import template_files, templates
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..identity.scopes import register_route_scope
from ..jsonbody import JsonBody
from .appstore import CUSTOM_WRITE, CustomPlanResult

ORDER = 138
BASE = "/v1/studio"
register_route_scope("GET,HEAD", r"/v1/studio/templates", ("apps:read",))
register_route_scope("POST", r"/v1/studio/plan", ("actions:approve",))


class StudioTemplate(BaseModel):
    id: Literal["private-web"]
    name: str
    description: str
    image: str


class StudioTemplates(BaseModel):
    templates: list[StudioTemplate]


class StudioPlanBody(JsonBody):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    template: Literal["private-web"]
    app_id: str = Field(min_length=1, max_length=59, pattern=r"^[a-z](?:[a-z0-9-]{0,57}[a-z0-9])?$")
    name: str = Field(min_length=1, max_length=80)


def register(app: FastAPI, gw: Gateway) -> None:
    @app.get(BASE + "/templates", operation_id="studio.templates", tags=["studio"], response_model=StudioTemplates,
             openapi_extra={"security": [{"bearer": ["apps:read"]}]}, responses=error_responses(401, 403))
    def list_templates(_: Principal = Depends(gw.principal)):
        """List the templates bundled on this hub and their pinned images."""
        return templates()

    @app.post(BASE + "/plan", operation_id="studio.plan", tags=["studio"], dependencies=CUSTOM_WRITE,
              response_model=CustomPlanResult, responses=error_responses(401, 403, 409, 422))
    def plan(body: StudioPlanBody, p: Principal = Depends(gw.principal)):
        """Prepare and scan this template using the custom app plan. Installs and updates need approval."""
        if not p.is_owner:
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": "plan a Studio app", "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", "only an owner can plan a Studio app")
        if body.app_id in app.state.builtin_apps.registry:
            raise ApiError(409, "stale_precondition", "the app ID belongs to a built-in app", reason="app_id_taken")
        files = template_files(body.app_id, body.name)
        result = app.state.appstore.custom.plan_studio(p, body.template, body.app_id, files)
        gw.events.publish_event("studio", "planned", {
            "app_id": result["app_id"], "revision": result["revision"], "verdict": result["verdict"],
        }, principal=p.as_dict(), resource={"kind": "app", "id": body.app_id})
        return result
