# SPDX-License-Identifier: Apache-2.0
"""UX-07 (#242 part 2): the owner turns the box's own screen into the full-screen dashboard (kiosk).

GET /v1/instance/kiosk          owner: {enabled, apply}
PUT /v1/instance/kiosk          owner: {enabled} creates or removes the flag file the screen units test
GET /v1/instance/kiosk/screen   the box's own screen only: the code it must show while setup or pairing is open

The flag file (ConditionPathExists in onemind-kiosk.service and onemind-screen.service) is the whole
switch, so this is the way an owner reaches it on a box with a locked root account and no SSH. First boot
creates it once on the boards made for a monitor (kiosk on by default, founder decision 2026-11-28). The
gateway user owns /data/onemind/kiosk only; onemind-kiosk.path notices the change and restarts the
screen units, so the gateway holds no privilege to do it. The kiosk launcher holds no token; the keyboard and mouse on the
box stay live, so whoever sits at it can sign in through the browser, and that session (its token in the
browser) locks after an idle time the dashboard does not let anyone switch off in the kiosk.

The box code on the kiosk (founder "Not built" list, "showing the box code while kiosk is on"): with the kiosk on,
the text screen that shows the 6-digit box code (identity/presence.py) is not running, so a person setting up the
box could not read the code. GET /v1/instance/kiosk/screen gives the code to the box's own screen and to nothing
else: the request must come over loopback straight to the gateway (no proxy headers) from a process of the screen's
account (onemind-kiosk, looked up in the kernel's socket table, screenpeer.py); every other caller gets 404, so the
LAN, apps and other local accounts learn nothing, not even that the route exists. It shows
- the box code only while setup is open (no account on the box yet), and
- the phone pairing QR only while an owner has opened pairing on the box's screen (`onemind fabric phone`),
and nothing once an owner exists unless that owner opens pairing.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ..auth import Principal
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..identity.models import UserRow
from ..identity.scopes import register_route_scope
from ..jsonbody import JsonBody
from ..netconf import FabricSettings
from .. import screenpeer

# Route order in the app and in /openapi.json (routers/__init__.py).
ORDER = 175

FLAG_ENV = "ONEMIND_KIOSK_FLAG"
DEFAULT_FLAG = "/data/onemind/kiosk/enabled"

# Module level so the scope table knows these routes (#323 rule); the handlers also demand the owner.
register_route_scope("GET,HEAD", r"/v1/instance/kiosk", ("instance:read",))
register_route_scope("PUT", r"/v1/instance/kiosk", ("users:admin",))


class KioskState(BaseModel):
    enabled: bool
    # What happens after a change: the screen switches by itself within seconds.
    apply: str = "The box's own screen switches within a few seconds."


class KioskChange(JsonBody):
    enabled: bool


class ScreenBoxCode(BaseModel):
    code: str = Field(description="the 6-digit box code (D-034); typed back where OneMind asks for it")
    what: str = Field(description="what it confirms, in plain words")
    expires_at: int = Field(description="Unix time when it stops working (2 minutes after it was made)")


class ScreenPhonePair(BaseModel):
    payload: str = Field(description="the one-use onemind-join:v2 QR payload the phone app scans")
    expires_at: float


class KioskScreen(BaseModel):
    box_code: ScreenBoxCode | None = None
    phone_pair: ScreenPhonePair | None = None


def read_phone_pair(path: Path | None) -> ScreenPhonePair | None:
    """The pairing QR an owner put on the box's screen (phonepair.PhoneDisplay writes it), while it lasts."""
    if path is None:
        return None
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        payload, until = doc["payload"], float(doc["expires_at"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if (not isinstance(payload, str) or not 0 < len(payload) <= 154 or not payload.startswith("onemind-join:v2?")
            or until <= time.time()):
        return None
    return ScreenPhonePair(payload=payload, expires_at=until)


def register(app: FastAPI, gw: Gateway) -> None:
    principal = gw.principal
    flag = Path(os.environ.get(FLAG_ENV, DEFAULT_FLAG))
    pair_file = gw.settings.section(FabricSettings).screen_pairing_file

    def owner_only(p: Principal, what: str) -> None:
        if not p.is_owner:
            gw.audit.append("authz.denied", p.as_dict(), None,
                            {"attempted": what, "reason": "permission_denied"})
            raise ApiError(403, "permission_denied", f"{p.kind}/{p.role} may not change the box's own screen")

    @app.get("/v1/instance/kiosk", tags=["instance"], operation_id="instance.kiosk.get",
             response_model=KioskState, responses=error_responses(401, 403))
    def get_kiosk(p: Principal = Depends(principal)):
        owner_only(p, "read kiosk mode")
        return KioskState(enabled=flag.exists())

    @app.put("/v1/instance/kiosk", tags=["instance"], operation_id="instance.kiosk.set",
             response_model=KioskState, responses=error_responses(401, 403, 503))
    def set_kiosk(body: KioskChange, p: Principal = Depends(principal)):
        owner_only(p, "change kiosk mode")
        try:
            if body.enabled:
                flag.parent.mkdir(parents=True, exist_ok=True)
                flag.write_text("on\n")
            else:
                flag.unlink(missing_ok=True)
        except OSError as e:
            raise ApiError(503, "unavailable", f"kiosk mode cannot be changed on this box: {e.strerror}") from e
        gw.audit.append("kiosk.set", p.as_dict(), None, {"enabled": body.enabled})
        return KioskState(enabled=flag.exists())

    @app.get("/v1/instance/kiosk/screen", tags=["instance"], operation_id="instance.kiosk.screen",
             response_model=KioskScreen, responses={
                 404: {**error_responses(404)[404],
                       "description": "Caller is outside the local kiosk account (not_found), including owner API clients"},
             })
    def kiosk_screen(request: Request):
        """What the box's own screen must show now: the box code while setup is open, the phone pairing QR while an
        owner has opened pairing there. Answers only the box screen's own account over loopback; 404 to everyone
        else (the LAN, apps, other local accounts), so it is no oracle."""
        if not screenpeer.from_box_screen(request):
            raise ApiError(404, "not_found", "not found")
        ident = getattr(app.state, "identity", None)
        out = KioskScreen()
        if ident is not None and not ident.repo.count(UserRow):
            shown = ident.presence.showing()
            if shown:
                out.box_code = ScreenBoxCode(**shown)
        out.phone_pair = read_phone_pair(pair_file)
        return JSONResponse(out.model_dump(), headers={"Cache-Control": "no-store"})
