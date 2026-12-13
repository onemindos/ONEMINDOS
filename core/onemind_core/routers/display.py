# SPDX-License-Identifier: Apache-2.0
"""I17: the box's own screen settings (display.py): when it blanks, its brightness, each monitor's mode and rotation.

GET /v1/system/display   owner: the saved settings, the monitors connected now (with the modes each lists) and the
                         main screen the dashboard is on (issue #2347)
PUT /v1/system/display   owner: replaces the settings; the gateway only writes files in /data/onemind/display, and
                         the screen session (onemind-display.service) picks them up within seconds

Like the kiosk switch (routers/kiosk.py) it is the owner's alone, reading too: the monitor list names the hardware.
An agent never changes the screen."""

from __future__ import annotations

from fastapi import Depends, FastAPI

from .. import display
from ..auth import Principal
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..identity.scopes import register_route_scope

ORDER = 176  # next to the kiosk switch (175)

register_route_scope("GET,HEAD", r"/v1/system/display", ("instance:read",))
register_route_scope("PUT", r"/v1/system/display", ("users:admin",))


def register(app: FastAPI, gw: Gateway) -> None:
    cfg = gw.settings.section(display.DisplaySettings)

    def owner_only(p: Principal, what: str) -> None:
        if not p.is_owner:
            gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": what, "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", f"{p.kind}/{p.role} may not change the box's own screen")

    @app.get("/v1/system/display", tags=["system"], operation_id="system.display.get", response_model=display.DisplayView,
             responses=error_responses(401, 403), openapi_extra={"security": [{"bearer": ["instance:read"]}]})
    def get_display(p: Principal = Depends(gw.principal)):
        """The screen's saved settings and the monitors connected now with the modes each lists."""
        owner_only(p, "read the screen settings")
        return display.view(display.load(cfg.dir), display.monitors(cfg.outputs_file), display.main_now(cfg.main_file))

    @app.put("/v1/system/display", tags=["system"], operation_id="system.display.set", response_model=display.DisplayView,
             responses=error_responses(401, 403, 422, 503), openapi_extra={"security": [{"bearer": ["users:admin"]}]})
    def set_display(body: display.DisplayChange, p: Principal = Depends(gw.principal)):
        """Replace the screen settings. A mode must be one a connected monitor lists; the screen applies it within seconds."""
        owner_only(p, "change the screen settings")
        connected = display.monitors(cfg.outputs_file)
        why = display.problems(body, connected, display.load(cfg.dir).main_screen)
        if why:
            raise ApiError(422, "conflict", "; ".join(why), reason="invalid_display")
        try:
            display.save(cfg.dir, body)
        except OSError as e:
            raise ApiError(503, "unavailable", f"the screen settings cannot be saved on this box: {e.strerror}") from e
        gw.audit.append("display.set", p.as_dict(), None, {"blank_after_minutes": body.blank_after_minutes,
                                                           "brightness_percent": body.brightness_percent,
                                                           "monitors": len(body.outputs),
                                                           "main_screen": "chosen" if body.main_screen else "automatic"})
        return display.view(body, connected, display.main_now(cfg.main_file))
