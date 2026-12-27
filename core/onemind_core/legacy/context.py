# SPDX-License-Identifier: Apache-2.0
"""Read the same role- and scope-checked gateway views the person can open."""

from datetime import datetime, time, timedelta
from urllib.parse import quote
from zoneinfo import ZoneInfo

import httpx

from ..mcp.read_tools import redact
from ..protocol import PROTOCOL_CURRENT, PROTOCOL_HEADER

RECORD_APPS = ("calendar", "notes", "projects")
AUDIT_EVENTS = "action.approved,action.failed,action.rolled_back,app.status,app.healthy,app.unhealthy,node.status"
MAX_ROWS = 12


def overnight_bounds(now: datetime, zone: ZoneInfo) -> tuple[datetime, datetime]:
    """18:00 yesterday until 08:00 today (or until now, before eight)."""
    morning = min(now, datetime.combine(now.date(), time(8), zone))
    return datetime.combine(morning.date() - timedelta(days=1), time(18), zone), morning


def pick(row, *keys):
    return {key: row[key] for key in keys if key in row}


def at_the_same_place(app, request):
    """The gateway for the hub's own reads: they keep the place the real request proved, settled once, here."""
    place = app.state.identity.place_of(request)

    async def inner(scope, receive, send):
        await app({**scope, **place}, receive, send)

    return inner


class Context:
    def __init__(self, app, gw, request, principal):
        self.gw, self.principal = gw, principal
        headers = {k: v for k, v in request.headers.items() if k in {"authorization", "cookie", "host"}}
        headers[PROTOCOL_HEADER] = str(PROTOCOL_CURRENT)
        self.http = httpx.AsyncClient(
            base_url="http://legacy.internal", headers=headers,
            transport=httpx.ASGITransport(app=at_the_same_place(app, request),
                                          client=(request.client.host, 0) if request.client else ("", 0)),
        )
        self.sources = []

    async def fetch(self, source, path, **params):
        """(status, JSON body or None): the brief tells a view the person may not open from one that failed."""
        response = await self.http.get(path, params=params)
        self.gw.audit.append("legacy.read", self.principal.as_dict(), None,
                             {"source": source, "status": response.status_code})
        if response.is_success:
            self.sources.append(source)
            return response.status_code, response.json()
        return response.status_code, None

    async def read(self, source, path, **params):
        return (await self.fetch(source, path, **params))[1]

    async def attention(self):
        actions = await self.read("approvals", "/v1/actions")
        alerts = await self.read("alerts", "/v1/alerts", state="open")
        return {
            "approvals": None if actions is None else [
                pick(a, "id", "type", "created_at") for a in actions if a["state"] == "awaiting_approval"
            ],
            "alerts": None if alerts is None else [
                pick(a, "id", "type", "severity", "title", "state")
                for a in alerts if a["type"] != "approval.requested"
            ],
        }

    async def devices(self):
        """Joined integration devices (J3), read only. A simulator says so; a command is never filed from here:
        a person requests it from the Devices panel and approves it (device.command is a physical action)."""
        rows = await self.read("devices", "/v1/integration-devices")
        return {"devices": None if rows is None else [
            {**pick(d, "id", "name", "type", "integration_id", "simulated", "health", "battery", "updated_at"),
             "position": pick(d["fix"], "lat", "lon", "heading", "speed", "at") if d.get("fix") else None}
            for d in rows
        ], "requests": "Commands are requested from the Devices panel and need a person's approval."}

    async def window(self, start: datetime, end: datetime):
        """Box activity between two times; None when the person may not read the activity feed."""
        code, events = await self.fetch("feed", "/v1/audit/events", event=AUDIT_EVENTS,
                                        since=start.isoformat(), until=end.isoformat(), limit=100)
        if code in (403, 404):
            return None
        return {"start": start.isoformat(), "end": end.isoformat(),
                "events": None if events is None else [pick(e, "seq", "ts", "event", "action_id") for e in events],
                "window_full": events is not None and len(events) == 100}

    async def overnight(self, zone: ZoneInfo):
        night, morning = overnight_bounds(self.gw.clock().astimezone(zone), zone)
        found = await self.window(night, morning)
        return found or {"start": night.isoformat(), "end": morning.isoformat(), "events": None, "window_full": False}

    async def place(self, place_id):
        sites = await self.read("places", "/v1/sites")
        found = next((site for site in sites or [] if site["id"] == place_id), None)
        if found is None:
            return None
        spaces = await self.read("spaces", "/v1/me/spaces")
        nodes = await self.read("nodes", "/v1/nodes")
        result = {
            "site": pick(found, "id", "name", "label"),
            "spaces": None if spaces is None else [
                pick(space, "id", "name", "kind", "layout", "slots")
                for space in spaces.get("spaces", []) if space.get("placeId", space.get("place_id")) == place_id
            ],
            "nodes": None if nodes is None else [
                pick(node, "node_id", "hostname", "status", "presence") for node in nodes
                if node.get("site_id", node.get("place_id")) == place_id
            ],
            "records": {},
        }
        for app_id in RECORD_APPS:
            rows = await self.read(app_id, f"/v1/builtin-apps/{app_id}/records", limit=100)
            if rows is not None:
                matching = (row for row in rows if row.get("place_id") == place_id)
                result["records"][app_id] = [pick(row, "id", "title", "kind", "updated_at") for row in matching][:MAX_ROWS]
        return result


def safe_context(data):
    # Context is data rather than a system instruction. Strip secrets and keep its model cost bounded.
    def cap(value):
        if isinstance(value, dict):
            return {k: cap(v) for k, v in value.items()}
        if isinstance(value, list):
            return [cap(v) for v in value[:MAX_ROWS]]
        return value[:400] if isinstance(value, str) else value

    return cap(redact(data))


def context_references(data):
    """Source links are generated from the same bounded fields the model received."""
    refs = []
    for space in data.get("spaces") or []:
        if not space.get("id"):
            continue
        panels = dict.fromkeys(tab for slot in space.get("slots", []) for tab in slot.get("tabs", []))
        for panel in panels:
            refs.append({"kind": "panel", "label": f"{space.get('name', space['id'])} · {panel}",
                         "href": f"/spaces?show={quote(space['id'], safe='')}", "id": panel})
    for app_id, rows in (data.get("records") or {}).items():
        for row in rows:
            refs.append({"kind": "record", "label": row["title"], "href": f"/apps/{quote(app_id, safe='')}",
                         "id": row["id"], "app_id": app_id})
    return refs[:MAX_ROWS * 2]
