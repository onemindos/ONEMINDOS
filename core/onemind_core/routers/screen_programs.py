# SPDX-License-Identifier: Apache-2.0
"""WO-75: the box's own screen asks what this box has, and opens one of the box's own three programs.

GET  /v1/instance/screen        which programs the screen can open, the battery, the network in one word
POST /v1/instance/screen/open   {program}: opens the box's browser, terminal or file manager on the box's screen

Both answer OneMind's own page on the box's own screen and nothing else (screenprograms.own_page): the network, a
proxy, another account on the box and another web page in the box's browser all get the same 404. Opening also needs a
person signed in with their own session on that screen, unlocked, and an owner for the terminal, which is a shell on
the box; a caller with no credential gets 401 first, as on every route. It needs no approval: the same person opens the
same programs from the box's own bar with one press. Every opening is in the audit log with the person. How the
request reaches the screen: screenprograms.py.
"""

from __future__ import annotations

import threading
import time

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from ..auth import Principal
from ..context import Gateway
from ..display import DisplaySettings
from ..errors import ApiError, error_response, error_responses
from ..hostnet import HostNetClient, read_view
from ..identity.scopes import register_route_scope
from ..identity.service import ctx_of
from ..jsonbody import JsonBody
from ..mcp.limits import Window
from ..netconf import NetSettings
from ..screenprograms import NetworkWord, ProgramName, Programs, battery, network_word, own_page

# Route order in the app and in /openapi.json (routers/__init__.py): next to the kiosk switch (175).
ORDER = 177

# Every person of the household may ask, with their own session (no token can); the handler refuses the rest.
register_route_scope("POST", r"/v1/instance/screen/open", None)

OPEN_PATH = "/v1/instance/screen/open"
OPENS_PER_SECOND = 3
NETWORK_FOR_S = 5.0  # the host service is asked at most this often, however many pages ask
NAMES = {"browser": "The browser", "terminal": "The terminal", "files": "Files on this computer"}


class ScreenBattery(BaseModel):
    percent: int = Field(ge=0, le=100)
    charging: bool = Field(description="true while the box runs on its charger")


class BoxScreen(BaseModel):
    programs: list[ProgramName] = Field(description="the box's own programs this screen can open now")
    battery: ScreenBattery | None = Field(description="null: no battery, or its state is not known now")
    network: NetworkWord | None = Field(description="how the box is connected; null when it is not known now")


class ProgramOpen(JsonBody):
    model_config = ConfigDict(extra="forbid")
    program: ProgramName


class ProgramOpened(BaseModel):
    program: ProgramName
    came_forward: bool = Field(description="true when it was open already and came to the front")


def at_the_screen(request: Request) -> None:
    if not own_page(request):
        raise ApiError(404, "not_found", "not found")


def register(app: FastAPI, gw: Gateway) -> None:
    net, display = gw.settings.section(NetSettings), gw.settings.section(DisplaySettings)
    client = HostNetClient(str(net.host_socket), min(net.host_timeout_s, 2.0))
    programs = Programs(display.dir, display.session_dir, gw.clock)
    limit = Window(OPENS_PER_SECOND, 1, gw.clock)
    known: dict = {"until": 0.0, "word": None}
    reading = threading.Lock()

    def network() -> NetworkWord | None:
        with reading:
            if time.monotonic() >= known["until"]:
                known["word"] = network_word(read_view(client))
                known["until"] = time.monotonic() + NETWORK_FOR_S
            return known["word"]

    def refuse(p: Principal, program: str, reason: str, message: str) -> ApiError:
        gw.audit.append("authz.denied", p.as_dict(), None,
                        {"attempted": f"open the box's {program}", "reason": reason})
        return ApiError(403, "permission_denied", message, reason=reason)

    def not_found_first(request: Request, _errors):
        """A body that is not JSON is refused before any check of ours: that must read 404 elsewhere too."""
        if request.url.path == OPEN_PATH and not own_page(request):
            return error_response(404, "not_found", "not found")
        return None
    app.state.validation_overrides = [*getattr(app.state, "validation_overrides", []), not_found_first]

    @app.get("/v1/instance/screen", tags=["instance"], operation_id="instance.screen.get", response_model=BoxScreen,
             responses=error_responses(404), dependencies=[Depends(at_the_screen)])
    def get_screen():
        """What OneMind's page on the box's own screen shows there and nowhere else. It names no address, network or
        machine. 404 to everyone else, so a page can also learn from it where it runs."""
        power = battery(gw.registry.get(gw.settings.node_id) if gw.settings.node_id else None)
        out = BoxScreen(programs=programs.offered(), network=network(),
                        battery=ScreenBattery(percent=power[0], charging=power[1]) if power else None)
        return JSONResponse(out.model_dump(), headers={"Cache-Control": "no-store"})

    @app.post(OPEN_PATH, tags=["instance"], operation_id="instance.screen.open",
              response_model=ProgramOpened, responses=error_responses(401, 403, 404, 409, 422, 429, 503),
              # Who asks comes first (401), like on every route; then whether it is this page on this screen (404).
              dependencies=[Depends(gw.principal), Depends(at_the_screen)], openapi_extra={"security": [{"bearer": ["*"]}]})
    def open_program(body: ProgramOpen, request: Request, p: Principal = Depends(gw.principal)):
        """Open one of the box's own programs on the box's screen, or bring it to the front when it is open already.
        Answers within five seconds, also when it did not open."""
        name = body.program
        if wait := limit.hit("open"):
            raise ApiError(429, "rate_limited", "Too many programs at once. Wait a second and try again.", retry_after_s=wait)
        ctx = ctx_of(request)  # a locked session never gets here: gw.principal refused it (401 screen_locked)
        if p.kind != "person" or ctx is None or ctx.session is None or not ctx.session.screen:
            raise refuse(p, name, "not_signed_in_here", "Sign in on this screen first.")
        if name == "terminal" and not p.is_owner:
            raise refuse(p, name, "owner_only", "Only an owner can open the terminal.")
        if name not in programs.offered():
            raise ApiError(409, "conflict", f"{NAMES[name]} cannot be opened on this screen now.", reason="not_offered")
        gw.audit.append("screen.program_open", p.as_dict(), None, {"program": name})  # before, so no opening goes unwritten
        said = programs.open(name)
        if said == "busy":
            raise ApiError(429, "rate_limited", "Another program is still opening. Try again in a moment.", retry_after_s=1)
        if said == "failed":
            gw.audit.append("screen.program_failed", p.as_dict(), None, {"program": name})
            raise ApiError(503, "unavailable", f"{NAMES[name]} did not open. Try again.", reason="did_not_open")
        return ProgramOpened(program=name, came_forward=said == "front")
