# SPDX-License-Identifier: Apache-2.0
"""I17: the box's own screen settings (display.py): when it blanks, its brightness, each monitor's mode and rotation.

GET /v1/system/display   owner: the saved settings and the monitors connected now (with the modes each lists)
PUT /v1/system/display   owner: replaces the settings; the gateway only writes files in /data/onemind/display, and
                         the screen session (onemind-display.service) picks them up within seconds
POST /v1/system/screen-keys   the box's own screen only: may this press of a brightness key change the panel?

Like the kiosk switch (routers/kiosk.py) it is the owner's alone, reading too: the monitor list names the hardware.
An agent never changes the screen.

The keys (WO-71). They work at the lock screen, so nobody is signed in: what counts is where the question comes from.
Only OneMind's program on the box's own screen gets an answer (screenpeer.py); everyone else gets 404, an owner too.
The gateway checks the word and the level, writes one audit line for one hold of a key, and says yes. It changes
nothing itself: the program at the screen sets the panel after the yes (onemind_display.py)."""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Literal

from fastapi import Depends, FastAPI, Request
from pydantic import BaseModel, ConfigDict, Field

from .. import display
from ..auth import Principal
from ..context import Gateway
from ..errors import ApiError, error_response, error_responses
from ..identity.scopes import register_route_scope
from ..jsonbody import JsonBody
from ..screenpeer import from_box_screen_program

ORDER = 176  # next to the kiosk switch (175)

register_route_scope("GET,HEAD", r"/v1/system/display", ("instance:read",))
register_route_scope("PUT", r"/v1/system/display", ("users:admin",))


KEYS_PATH = "/v1/system/screen-keys"
SAME_HOLD = timedelta(seconds=2)   # a held key repeats: a press this soon after the last one belongs to the same hold


class ScreenKey(JsonBody):
    model_config = ConfigDict(extra="forbid")
    key: Literal["brighter", "dimmer"] = Field(description="which key was pressed; a closed list")
    level: int = Field(ge=5, le=100, description="the level in percent this press leads to")


class ScreenKeyAnswer(BaseModel):
    allowed: Literal[True] = Field(default=True, description="yes; a no is an error answer, and then nothing may change")


class Holds:
    """Tells a new hold of a key from a repeat of the last one. In memory only: a restart starts a new hold."""

    def __init__(self) -> None:
        self._last: tuple[str, datetime] | None = None
        self._lock = threading.Lock()

    def press(self, key: str, now: datetime, log: Callable[[], object]) -> None:
        """Log a press that starts a hold. A log that fails raises, and the hold counts as not logged: the next press of
        it is logged, or fails, again."""
        with self._lock:
            last = self._last
            if last is None or last[0] != key or not timedelta(0) <= now - last[1] <= SAME_HOLD:
                log()
            self._last = (key, now)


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
        return display.view(display.load(cfg.dir), display.monitors(cfg.outputs_file))

    @app.put("/v1/system/display", tags=["system"], operation_id="system.display.set", response_model=display.DisplayView,
             responses=error_responses(401, 403, 422, 503), openapi_extra={"security": [{"bearer": ["users:admin"]}]})
    def set_display(body: display.DisplayChange, p: Principal = Depends(gw.principal)):
        """Replace the screen settings. A mode must be one a connected monitor lists; the screen applies it within seconds."""
        owner_only(p, "change the screen settings")
        connected = display.monitors(cfg.outputs_file)
        why = display.problems(body, connected)
        if why:
            raise ApiError(422, "conflict", "; ".join(why), reason="invalid_display")
        try:
            display.save(cfg.dir, body)
        except OSError as e:
            raise ApiError(503, "unavailable", f"the screen settings cannot be saved on this box: {e.strerror}") from e
        gw.audit.append("display.set", p.as_dict(), None, {"blank_after_minutes": body.blank_after_minutes,
                                                           "brightness_percent": body.brightness_percent,
                                                           "monitors": len(body.outputs)})
        return display.view(body, connected)

    holds = Holds()

    def not_found_first(request: Request, _errors):
        """A body that does not fit is a 404 as well for a caller that is not the box's screen, so it learns nothing."""
        if request.url.path == KEYS_PATH and not from_box_screen_program(request):
            return error_response(404, "not_found", "not found")
        return None
    app.state.validation_overrides = [*getattr(app.state, "validation_overrides", []), not_found_first]

    @app.post(KEYS_PATH, tags=["system"], operation_id="system.screen_keys.press", response_model=ScreenKeyAnswer,
              responses=error_responses(404, 422))
    def screen_key(body: ScreenKey, request: Request):
        """May this press of a brightness key change the panel (WO-71)? Asked by OneMind's program on the box's own
        screen, also while it is locked; 404 to everyone else (the home network, an owner's token, apps, other local
        accounts, web pages in the box's browser). Changes nothing; one audit line for one hold of a key."""
        if not from_box_screen_program(request):
            raise ApiError(404, "not_found", "not found")
        # An audit log that cannot be written is a 500, so a no: the key works without the gateway only after a 503.
        holds.press(body.key, gw.clock(), lambda: gw.audit.append(
            "display.key", None, None, {"key": body.key, "level": body.level, "from": "box screen"}))
        return ScreenKeyAnswer()
