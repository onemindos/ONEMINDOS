# SPDX-License-Identifier: Apache-2.0
"""WO-91 (point 2, the output only): what the box's own screen plays through now.

GET /v1/system/sound   owner: the kind of output, its level and whether it is off, or a plain reason why that is not known

Read only: there is no route that changes the sound yet. It is the owner's alone, like the screen settings
(routers/display.py). `node` names a machine; only the hub's own computer can answer, and no other one is asked.
What makes a report believable: onemind_core/sound.py."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI, Query, Request, Response

from ..auth import Principal
from ..context import Gateway
from ..display import DisplaySettings
from ..errors import ApiError, error_responses
from ..identity.scopes import register_route_scope
from ..sound import SoundOutput, SoundReports, unavailable

ORDER = 178  # after the box's own screen (175 to 177)

register_route_scope("GET,HEAD", r"/v1/system/sound", ("instance:read",))


def register(app: FastAPI, gw: Gateway) -> None:
    reports = SoundReports(gw.settings.section(DisplaySettings).outputs_file.with_name("sound.json"))

    def live_seat(request: Request) -> str | None:
        """The launch generation of the seat that is live and unlocked now, or None."""
        screen = request.app.state.identity.screen
        with screen.transition:
            return screen.desktop_launch_generation()

    @app.get("/v1/system/sound", tags=["system"], operation_id="system.sound.get", response_model=SoundOutput,
             responses=error_responses(401, 403, 422), openapi_extra={"security": [{"bearer": ["instance:read"]}]})
    def get_sound(request: Request, response: Response, p: Principal = Depends(gw.principal),
                  node: Annotated[str | None, Query(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$",
                                                    description="the machine meant; left out: the hub itself")] = None):
        """The output the box's own screen plays through now: its kind, level and whether it is off. Owner only."""
        if not p.is_owner:
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": "read the box's sound", "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", f"{p.kind}/{p.role} may not read the box's own sound")
        response.headers["Cache-Control"] = "no-store"
        if node is not None and node != gw.settings.node_id:
            return unavailable("other_machine")
        generation = live_seat(request)
        if generation is None:
            return unavailable("no_session")
        said = reports.read(generation)
        return said if live_seat(request) == generation else unavailable("no_session")
