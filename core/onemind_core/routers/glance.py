# SPDX-License-Identifier: Apache-2.0
"""A compact glance for small surfaces (watch, car): what needs you, Stop, mode, the brief, the next event.

Every part is read through the same role- and scope-checked gateway views the person could open (the Legacy
briefing does the same), so a role never sees more here than elsewhere. A part that cannot be read is null,
never invented. The glance is read-only: Stop is applied and released on /v1/stop, with a hold on the watch.
"""

from datetime import datetime
from typing import Literal
from urllib.parse import parse_qs, urlparse

from fastapi import Depends, FastAPI, Request
from pydantic import AwareDatetime, BaseModel, Field

from ..auth import Principal
from ..builtin_apps.calendar.record import parse_event
from ..context import Gateway
from ..errors import error_responses
from ..identity.scopes import register_route_scope
from ..legacy.context import Context
from ..ledger import utc

ORDER = 349
PATH = "/v1/glance"
TOP_ITEMS = 3
CALENDAR_PAGES = 20
register_route_scope("GET,HEAD", PATH, ("instance:read",))


class GlanceItem(BaseModel):
    id: str
    kind: Literal["approval", "alert"]
    title: str
    severity: str | None = None
    at: str | None = None


class GlanceNeeds(BaseModel):
    count: int
    items: list[GlanceItem]
    unavailable: list[Literal["approvals", "alerts"]]


class GlanceStop(BaseModel):
    active: bool
    holds: int


class GlanceMode(BaseModel):
    mode: str
    expires_at: datetime | None = None


class GlanceEvent(BaseModel):
    id: str
    title: str
    starts_at: AwareDatetime
    ends_at: AwareDatetime


class Glance(BaseModel):
    schema_: Literal["onemind.glance/v1"] = Field(default="onemind.glance/v1", alias="schema")
    generated_at: datetime
    role: str
    needs_you: GlanceNeeds
    stop: GlanceStop | None = None
    mode: GlanceMode | None = None
    brief: str
    calendar: Literal["ready", "not_set_up"]
    next_event: GlanceEvent | None = None

    model_config = {"populate_by_name": True}


def action_title(action: dict) -> str:
    return "Approval: " + str(action.get("type", "action"))


def brief_line(needs: GlanceNeeds, mode: GlanceMode | None, stop: GlanceStop | None, event: GlanceEvent | None) -> str:
    parts = []
    if stop is not None and stop.active:
        parts.append("Stop is on")
    parts.append(f"{needs.count} need{'s' if needs.count == 1 else ''} you" if needs.count else "Nothing needs you")
    if needs.unavailable:
        parts.append(f"{' and '.join(needs.unavailable)} unavailable")
    if mode is not None:
        parts.append(f"{mode.mode} mode")
    if event is not None:
        parts.append(f"next: {event.title} at {utc(event.starts_at).strftime('%H:%M')} UTC")
    return " · ".join(parts) + "."


def register(app: FastAPI, gw: Gateway) -> None:
    @app.get(PATH, tags=["instance"], operation_id="glance.get", response_model=Glance, response_model_by_alias=True,
             responses=error_responses(401, 403), openapi_extra={"security": [{"bearer": ["instance:read"]}]})
    async def glance(request: Request, p: Principal = Depends(gw.principal)):
        """The small-surface summary for the signed-in person. Stop and approvals are the owner's alone."""
        if p.kind != "person":
            raise gw.actions._deny(p, "read the glance")
        now = gw.clock()
        context = Context(app, gw, request, p)

        async def read(path, **params):
            response = await context.http.get(path, params=params)
            return response if response.is_success else None

        async with context.http:
            unavailable: list[str] = []
            items: list[GlanceItem] = []
            if p.is_owner:
                actions = await read("/v1/actions")
                if actions is None:
                    unavailable.append("approvals")
                else:
                    items += [GlanceItem(id=a["id"], kind="approval", title=action_title(a), at=a.get("created_at"))
                              for a in actions.json() if a["state"] == "awaiting_approval"]
            alerts = await read("/v1/alerts", state="open")
            if alerts is None:
                unavailable.append("alerts")
            else:
                items += [GlanceItem(id=a["id"], kind="alert", title=a["title"], severity=a["severity"],
                                     at=a["opened_at"]) for a in alerts.json() if a["type"] != "approval.requested"]
            items.sort(key=lambda i: i.at or "", reverse=True)
            needs = GlanceNeeds(count=len(items), items=items[:TOP_ITEMS], unavailable=unavailable)

            mode_response = await read("/v1/instance/mode")
            mode = None
            if mode_response is not None:
                body = mode_response.json()
                mode = GlanceMode(mode=body["mode"], expires_at=body.get("expires_at"))

            stop = None
            if p.is_owner:
                live = [row for row in app.state.stop.listing() if row["active"]]
                stop = GlanceStop(active=bool(live), holds=len(live))

            event = None
            calendar = "not_set_up"
            cursor = None
            for _ in range(CALENDAR_PAGES):
                params = {"limit": 100} | ({"cursor": cursor} if cursor else {})
                page = await read("/v1/builtin-apps/calendar/records", **params)
                if page is None:
                    break
                calendar = "ready"
                for row in page.json():
                    fields = None
                    try:
                        fields = parse_event(row["body"])
                    except ValueError:
                        pass
                    if fields and utc(fields.ends_at) > now and (event is None or fields.starts_at < event.starts_at):
                        event = GlanceEvent(id=row["id"], title=row["title"], starts_at=fields.starts_at,
                                            ends_at=fields.ends_at)
                link = page.headers.get("Link")
                cursor = parse_qs(urlparse(link[1:link.index(">")]).query).get("cursor", [None])[0] if link else None
                if not cursor:
                    break
        return Glance(generated_at=now, role=p.role, needs_you=needs, stop=stop, mode=mode,
                      brief=brief_line(needs, mode, stop, event), calendar=calendar, next_event=event)
