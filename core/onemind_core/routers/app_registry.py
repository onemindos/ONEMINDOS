# SPDX-License-Identifier: Apache-2.0
"""One registry of every app on the box (Market 2.0 task 9, D-035): `GET /v1/app-registry`.

The built-in registry (builtin_apps, D0) listed only the apps that ship with the box. A Market app, an app brought
from Git, Compose or Helm, and a Flathub desktop app each lived in their own list, so the launcher, the Spaces panel
picker, the command bar, search and MCP each had to know every list. Here they meet in one shape, one row per app:

| Field | What surfaces use it for |
|---|---|
| `kind` | builtin, market, custom (Git, Compose, Helm, Studio), community (a source the owner added) or desktop (Flathub) |
| `open` | the launcher and dock: a dashboard route, or a Flatpak to launch |
| `panels` | the Spaces panel picker: a built-in's own panels, else the app's category |
| `verbs` | the command bar. Every verb that changes something files a request an owner approves; none acts directly |
| `search` | the words search matches (name, id, category, description) |
| `mcp_tools` | the MCP tools that read the app or request a change to it |

Nothing is stored: a row exists exactly while its app is installed (Flatpak and the app states are the truth, read on
each call), so installing registers an app and removing it unregisters it, with no second list that could drift.
Who sees a row follows each list's own rule: built-ins by role and sharing, catalog apps by the app filters of
GET /v1/apps, desktop apps for the owner only (like GET /v1/desktop-apps).
"""

from __future__ import annotations

from typing import Literal

from fastapi import Depends, FastAPI, Request
from pydantic import BaseModel

from ..appstore.custom import CustomAppEntry
from ..appstore.sources import SourceAppEntry
from ..auth import Principal
from ..context import Gateway
from ..errors import error_responses
from ..identity.scopes import register_route_scope
from .apps import app_rows

ORDER = 340  # after the built-ins (136), the app store (130) and desktop apps (338) whose state it reads
register_route_scope("GET,HEAD", r"/v1/app-registry", ("apps:read",))

APP_VERBS = ["open", "start", "stop", "restart", "update", "remove", "logs"]
APP_TOOLS = ["get_app", "read_app_logs", "request_action"]
DESKTOP_VERBS = ["launch", "update", "remove"]


class RegistryOpen(BaseModel):
    route: str | None = None
    flatpak: str | None = None


class RegistryRow(BaseModel):
    id: str
    name: str
    kind: Literal["builtin", "market", "custom", "community", "desktop"]
    icon: str | None = None
    open: RegistryOpen
    panels: list[str]
    verbs: list[str]
    search: list[str]
    mcp_tools: list[str]
    cli: str | None = None


def _kind(entry: object) -> str:
    if isinstance(entry, CustomAppEntry):
        return "custom"
    if isinstance(entry, SourceAppEntry):
        return "community"
    return "market"


def _words(*parts: object) -> list[str]:
    seen: list[str] = []
    for part in parts:
        if isinstance(part, str) and part.strip() and part.strip().lower() not in seen:
            seen.append(part.strip().lower())
    return seen


def rows(app: FastAPI, gw: Gateway, request: Request, p: Principal) -> list[dict]:
    out: list[dict] = []
    builtins = getattr(app.state, "builtin_apps", None)
    for entry in (builtins.registry.values() if builtins is not None else []):
        if not builtins.allows(entry, request, p):
            continue
        out.append({"id": entry.id, "name": entry.name, "kind": "builtin", "icon": entry.icon,
                    "open": {"route": entry.route}, "panels": list(entry.panels), "verbs": ["open"],
                    "search": _words(entry.name, entry.id, entry.description), "mcp_tools": list(entry.mcp_tools),
                    "cli": entry.cli_group})
    taken = {r["id"] for r in out}
    for row in app_rows(gw):
        if not row["installed"] or row["id"] in taken or not all(f(request, p, row["id"]) for f in gw.app_filters):
            continue
        entry = gw.catalog.get(row["id"])
        category = row.get("category") if isinstance(row.get("category"), str) else None
        out.append({"id": row["id"], "name": row.get("name") or row["id"], "kind": _kind(entry), "icon": row.get("icon"),
                    "open": {"route": f"/installed/{row['id']}"}, "panels": [category] if category else [],
                    "verbs": APP_VERBS, "search": _words(row.get("name"), row["id"], category, row.get("description")),
                    "mcp_tools": APP_TOOLS, "cli": f"apps info {row['id']}"})
    desktop = getattr(app.state, "desktop_apps", None)
    if desktop is not None and p.is_owner:
        ok, _, _, installed = desktop.host.status()
        for a in installed if ok else []:
            app_id = str(a.get("app_id") or "")
            if not app_id:
                continue
            out.append({"id": app_id, "name": str(a.get("name") or app_id), "kind": "desktop", "icon": None,
                        "open": {"flatpak": app_id}, "panels": ["desktop"], "verbs": DESKTOP_VERBS,
                        "search": _words(a.get("name"), app_id, a.get("summary")), "mcp_tools": ["request_action"],
                        "cli": f"desktop-app launch {app_id}"})
    return out


def register(app: FastAPI, gw: Gateway) -> None:
    @app.get("/v1/app-registry", operation_id="apps.registry", tags=["apps"], response_model=list[RegistryRow],
             openapi_extra={"security": [{"bearer": ["apps:read"]}]}, responses=error_responses(401))
    def app_registry(request: Request, p: Principal = Depends(gw.principal)):
        """Every app this caller may see, built-in or installed, in one shape: how to open it, its Spaces panels,
        its command-bar verbs (each change is a request an owner approves), its search words and its MCP tools."""
        return rows(app, gw, request, p)
