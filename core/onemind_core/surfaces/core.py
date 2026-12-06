# SPDX-License-Identifier: Apache-2.0
"""The gateway's own tools, each declared once with its REST route, effect, exposure and scope (#605).

One `ToolSurface` per tool. From this list the gateway builds the MCP catalogue (mcp/tools.py
`TOOLS`), the per-tool scopes on /mcp (mcp/authz.py `TOOL_SCOPES`), the tools in GET /v1/surfaces
and the route side of the parity test (tests/test_surfaces.py). Adding a tool means adding one entry
here; there is no second list to edit by hand.

A read tool returns the same body as its REST route for the same caller: the REST object itself, or,
for a route that answers a JSON array, that array under `body_key` (an MCP result is always an
object). `row_of` names the argument that picks one row (by `id`) of a list route, `adds` the keys a tool
puts beside the REST body, and `projection` a filter the REST route does not apply (`ai_policy`: rows
whose aiPolicy keeps them away from AI are left out).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

Effect = Literal["read", "write", "destructive"]
Exposure = Literal["mcp", "rest", "cli"]
EFFECTS: tuple[str, ...] = ("read", "write", "destructive")
EXPOSURES: tuple[str, ...] = ("mcp", "rest", "cli")

LIST_ACTIONS_MAX = 50
AUDIT_MAX = 100
MAX_REASON = 500


def obj(props: dict | None = None, required: list[str] | None = None) -> dict:
    s: dict[str, Any] = {"type": "object", "properties": props or {}, "additionalProperties": False}
    if required:
        s["required"] = required
    return s


def list_of(key: str) -> dict:
    return {"type": "object", "properties": {key: {"type": "array", "items": {"type": "object"}},
                                             "next_cursor": {"type": ["string", "null"]}}, "required": [key]}


ID = {"type": "string", "minLength": 1, "maxLength": 200}
ANY_OBJ = {"type": "object"}
FILED = {"type": "object", "properties": {"action_id": {"type": "string"}, "state": {"type": "string"}},
         "required": ["action_id", "state"]}


@dataclass(frozen=True)
class ToolSurface:
    name: str
    title: str
    description: str
    effect: Effect
    route: str  # "METHOD /path": the REST operation this tool is a thin call into
    scope: str  # the token scope /mcp needs; "actions:request:*" means the requested type's own scope
    input: dict
    output: dict = field(default_factory=lambda: dict(ANY_OBJ))
    exposure: tuple[Exposure, ...] = ("mcp", "rest")
    body_key: str | None = None
    row_of: str | None = None
    adds: tuple[str, ...] = ()
    projection: Literal["ai_policy"] | None = None

    def __post_init__(self) -> None:
        if self.effect not in EFFECTS or not set(self.exposure) <= set(EXPOSURES):
            raise ValueError(f"tool {self.name}: undeclared effect or exposure")

    def annotations(self) -> dict:
        if self.effect == "read":
            return {"readOnlyHint": True, "openWorldHint": False}
        return {"readOnlyHint": False, "destructiveHint": self.effect == "destructive",
                "idempotentHint": False, "openWorldHint": False}

    def mcp_tool(self) -> dict:
        return {"name": self.name, "title": self.title, "description": self.description,
                "inputSchema": self.input, "outputSchema": self.output, "annotations": self.annotations()}


CORE_TOOLS: tuple[ToolSurface, ...] = (
    ToolSurface(
        "get_instance", "About this OneMind",
        "The box name, gateway version, hub node id and the MCP revisions it speaks. "
        "Same data as GET /v1/instance. Read-only.",
        "read", "GET /v1/instance", "instance:read", obj(), adds=("mcp",),
    ),
    ToolSurface(
        "list_nodes", "List OneMind nodes",
        "Every machine that has joined this OneMind, with its hardware, OS, k3s state and "
        "status (online, stale or offline). Same data as GET /v1/nodes. Read-only.",
        "read", "GET /v1/nodes", "nodes:read", obj(), list_of("nodes"), body_key="nodes",
    ),
    ToolSurface(
        "get_node", "One node",
        "One machine by node_id. Same data as GET /v1/nodes/{node_id}. Read-only.",
        "read", "GET /v1/nodes/{node_id}", "nodes:read", obj({"node_id": ID}, ["node_id"]),
    ),
    ToolSurface(
        "get_oneradio", "OneRadio",
        "The box's radio side: the ham radio and LoRa tools in its image with their Debian versions, the RTL-SDR "
        "receivers and USB radios the machines report, and the OneRadio kits with what the image has. Same data as "
        "GET /v1/oneradio. Read-only: nothing is opened, probed or sent.",
        "read", "GET /v1/oneradio", "nodes:read", obj(),
    ),
    ToolSurface(
        "list_apps", "List Market apps",
        "The app catalog with install status, links, licence, tier and last scan. Same data "
        "as GET /v1/apps. Optional filters: category, installed. Read-only.",
        "read", "GET /v1/apps", "apps:read",
        obj({"category": {"type": "string", "maxLength": 80}, "installed": {"type": "boolean"},
             "cursor": {"type": "string", "maxLength": 20}}),
        list_of("apps"), body_key="apps", projection="ai_policy",
    ),
    ToolSurface(
        "get_app", "One Market app",
        "One catalog entry with its links, tier, scan result and requirements. Read-only.",
        "read", "GET /v1/apps", "apps:read", obj({"app_id": ID}, ["app_id"]), row_of="app_id",
        projection="ai_policy",
    ),
    ToolSurface(
        "list_actions", "List my requests",
        "Actions this agent requested, newest first, with their state "
        "(awaiting_approval, accepted, succeeded, cancelled, expired, ...). Read-only.",
        "read", "GET /v1/actions", "actions:read:own",
        obj({"state": {"type": "string", "maxLength": 40}, "type": {"type": "string", "maxLength": 40},
             "limit": {"type": "integer", "minimum": 1, "maximum": LIST_ACTIONS_MAX}}),
        list_of("actions"), body_key="actions",
    ),
    ToolSurface(
        "get_action", "One of my requests",
        "One action this agent requested, by id: its state, who decided it and the result. "
        "Use it to see whether the owner approved a request. Read-only.",
        "read", "GET /v1/actions/{action_id}", "actions:read:own", obj({"action_id": ID}, ["action_id"]),
    ),
    ToolSurface(
        "search_audit", "Search my audit records",
        "Hash-chained audit records about this agent and its requests, oldest first. "
        "Filters: event (glob, e.g. action.*), since/until (RFC 3339), after_seq. Read-only.",
        "read", "GET /v1/audit/events", "audit:read:own",
        obj({"event": {"type": "string", "maxLength": 200}, "since": {"type": "string", "maxLength": 40},
             "until": {"type": "string", "maxLength": 40}, "after_seq": {"type": "integer", "minimum": 0},
             "limit": {"type": "integer", "minimum": 1, "maximum": AUDIT_MAX}}),
        list_of("entries"), body_key="entries",
    ),
    ToolSurface(
        "request_action", "Request an app install or removal",
        "Files a request to install, remove, start, stop, restart or update an app. Removing keeps its data. "
        "Nothing changes until the owner approves it in the OneMind app; you cannot approve it yourself. "
        "The request expires after 24 hours. Returns the action id and its state (awaiting_approval); check "
        "it later with get_action. If the same request is already waiting, its id is returned instead of a new one.",
        "write", "POST /v1/actions", "actions:request:*",
        obj({"type": {"type": "string",
                      "enum": ["app.install", "app.remove", "app.start", "app.stop", "app.restart", "app.update"]},
             "app_id": {"type": "string", "minLength": 1, "maxLength": 59},
             "reason": {"type": "string", "maxLength": MAX_REASON,
                        "description": "Why you ask; shown to the owner, marked as written by an agent."}},
            ["type", "app_id"]),
        FILED,
    ),
)

# ---- area read tools (#632): backups, OS updates, file metadata, machines, storage, alerts, settings, logs ----
# Served by mcp/read_tools.py, which redacts secrets, marks third-party text untrusted, caps every list at
# AREA_PAGE_MAX and pages the list tools with cursor/limit. Each calls the same service as its REST route.
AREA_PAGE_MAX = 100
LOG_LINES_MAX = 500
LOG_TAIL_ASK_MAX = 2000  # the REST route's own tail limit; more than LOG_LINES_MAX comes back truncated
_PAGE = {"cursor": {"type": "string", "maxLength": 20, "description": "next_cursor of the previous page"},
         "limit": {"type": "integer", "minimum": 1, "maximum": AREA_PAGE_MAX}}
_SAFE = " Secrets are redacted, third-party text is marked untrusted, lists are capped. Read-only."


def _area(name: str, title: str, description: str, route: str, scope: str, args: dict | None = None,
          required: list[str] | None = None, key: str | None = None) -> ToolSurface:
    props = {**(args or {}), **(_PAGE if key else {})}
    return ToolSurface(name, title, description + _SAFE, "read", route, scope, obj(props, required),
                       list_of(key) if key else dict(ANY_OBJ), body_key=key, adds=("next_cursor",) if key else ())


AREA_TOOLS: tuple[ToolSurface, ...] = (
    _area("list_studio_templates", "Studio templates", "List bundled templates and pinned images.",
          "GET /v1/studio/templates", "apps:read"),
    _area("market_catalogue", "Signed Market catalogue", "Apps the signed OS image or catalog channel offers, with each "
          "image's registry reference, tag and digest. Same data as GET /v1/market/catalogue.", "GET /v1/market/catalogue",
          "apps:read", key="apps"),
    _area("market_updates", "Proposed app updates", "Installed apps the signed catalogue has an update for, ready or "
          "blocked with why, and the open request. Same data as GET /v1/market/updates.", "GET /v1/market/updates",
          "apps:read", key="updates"),
    _area("get_calls_status", "Calls relay status", "Whether the local Calls relay is configured. "
          "Returns only a boolean.", "GET /v1/calls", "apps:read"),
    _area("get_weather", "Weather forecast", "Read the configured box-wide forecast and when it was fetched.",
          "GET /v1/weather", "weather:read"),
    _area("get_nearby_status", "Nearby Share status", "Whether the Nearby Share app is enabled. "
          "Returns only a boolean.", "GET /v1/nearby-share", "apps:read"),
    _area("calculate", "Calculator", "Evaluate a short arithmetic expression without storing it.",
          "GET /v1/calculator", "apps:read", {"expression": {"type": "string", "minLength": 1, "maxLength": 160}},
          required=["expression"]),
    _area("native_library_status", "Native library setup", "Read whether a Market library is available. Private entries require an owner session.",
          "GET /v1/native-library/{kind}", "apps:read",
          {"kind": {"type": "string", "enum": ["media", "news", "library"]}}, required=["kind"]),
    _area("map_packs_list", "Offline map packs", "Installed map packs, free disk bytes, and an optional signed region preview. "
          "Same data as GET /v1/map/packs.", "GET /v1/map/packs", "nodes:read",
          {"region": {"type": "string", "maxLength": 64, "description": "Region ID to preview"}}),
    _area("map_places_search", "Find a place offline", "Find a town or city by name on this box (offline GeoNames index): "
          "name, state or province, country and a city-centre position. No street addresses. Same data as GET /v1/map/places.",
          "GET /v1/map/places", "nodes:read",
          {"q": {"type": "string", "minLength": 1, "maxLength": 256, "description": "Place name, e.g. 'Springfield, IL'"},
           "limit": {"type": "integer", "minimum": 1, "maximum": 20}}, required=["q"]),
    _area("work_tasks_list", "Work tasks", "List visible Work tasks.", "GET /v1/work/tasks", "work:read"),
    _area("work_task_get", "Work task", "Read one visible Work task.",
          "GET /v1/work/projects/{project_id}/tasks/{task_id}", "work:read",
          {"project_id": {"type": "string", "maxLength": 40}, "task_id": {"type": "string", "maxLength": 40}},
          required=["project_id", "task_id"]),
    _area("get_backup_status", "Backup status", "Whether backups are on, the last run and the next one. "
          "Same data as GET /v1/backups/status.", "GET /v1/backups/status", "backups:read"),
    _area("get_app_backup", "App backup", "Where one app is backed up from (the hub or the worker machine it runs on) and what "
          "that machine last reported. Same data as GET /v1/backups/apps/{app_id}.", "GET /v1/backups/apps/{app_id}",
          "backups:read", {"app_id": {"type": "string", "maxLength": 59}}, ["app_id"]),
    _area("list_backup_runs", "Backup runs", "Backup runs, newest first, with their state and size. "
          "Same data as GET /v1/backups/runs.", "GET /v1/backups/runs", "backups:read", key="runs"),
    _area("list_backup_snapshots", "Backup snapshots", "Snapshots in the backup repository; filter by app_id "
          "or unit. Same data as GET /v1/backups/snapshots.", "GET /v1/backups/snapshots", "backups:read",
          {"app_id": {"type": "string", "maxLength": 59}, "unit": {"type": "string", "maxLength": 128}},
          key="snapshots"),
    _area("get_box_status", "Box status", "One read of the whole box: alerts, approvals, apps, storage, backups, "
          "updates and mesh, each with a state and when it was read; a source that cannot be read is unknown, "
          "never ok. Same data as GET /v1/status.", "GET /v1/status", "monitoring:read"),
    _area("run_selftest", "Self-test", "Try every read tool this token may use once and report per feature whether "
          "it works, works partly (off, not set up or not allowed) or is broken. Read only; tools that need input "
          "are skipped. Same data as GET /v1/selftest.", "GET /v1/selftest", "nodes:read"),
    _area("get_os_updates", "OS updates", "Per node: running OS version, booted A/B slot and the update on offer. "
          "Same data as GET /v1/os/updates.", "GET /v1/os/updates", "nodes:read"),
    _area("get_os_update_history", "OS update history", "Commits and rollbacks the nodes reported and the install "
          "requests filed. Same data as GET /v1/os/updates/history.", "GET /v1/os/updates/history", "nodes:read"),
    _area("stat_file", "File details", "Metadata of one file or folder (size, times, revision), never its bytes, "
          "as far as this agent may see it. Same data as GET /v1/files/stat.", "GET /v1/files/stat", "files:read",
          {"root": {"type": "string", "maxLength": 205}, "path": {"type": "string", "maxLength": 4096}}, ["root"]),
    _area("list_machines", "Virtual machines", "The virtual machines on this box with their state and quota. "
          "Same data as GET /v1/machines.", "GET /v1/machines", "nodes:read", key="machines"),
    _area("get_machine", "One virtual machine", "One virtual machine by name. Same data as GET /v1/machines/{name}.",
          "GET /v1/machines/{name}", "nodes:read", {"name": ID}, ["name"]),
    _area("get_storage", "Storage", "The data set of this box: state, members, running operation, no disk "
          "identities. Same data as GET /v1/storage.", "GET /v1/storage", "nodes:read"),
    _area("list_alerts", "Alerts", "Alerts addressed to the owner; state filter: open, acknowledged, resolved "
          "(comma = or). Same data as GET /v1/alerts.", "GET /v1/alerts", "alerts:read",
          {"state": {"type": "string", "maxLength": 40}}, key="alerts"),
    _area("get_alert", "One alert", "One alert by id. Same data as GET /v1/alerts/{alert_id}.",
          "GET /v1/alerts/{alert_id}", "alerts:read", {"alert_id": ID}, ["alert_id"]),
    _area("get_fabric_snapshot", "Machines' stop snapshot", "The signed stop and revoke snapshot every joined machine "
          "keeps and enforces, also offline: its epoch, the stop switches, revoked job keys and which epoch each "
          "machine has on the hub (D-029). Same data as GET /v1/fabric/policy.", "GET /v1/fabric/policy", "nodes:read"),
    _area("get_mesh", "Mesh", "Whether the mesh is on, the coordinator's state, the machines and people's devices "
          "on it with online state (no addresses), the box's names and the app links. Same data as GET /v1/mesh.",
          "GET /v1/mesh", "nodes:read"),
    _area("get_fleet", "Fleet", "OneFleet: every machine and device that joined this OneMind (hub, nodes, virtual "
          "machines, mesh and integration devices) with health, OS version, update and rollout state and position when "
          "known. Changes are filed with request_action. Same data as GET /v1/fleet.", "GET /v1/fleet", "nodes:read"),
    _area("get_update_settings", "Update settings", "The owner's app update settings and the apps whose "
          "auto-update is paused. Same data as GET /v1/update-policy.", "GET /v1/update-policy", "updates:read"),
    _area("get_app_releases", "App releases", "An installed app's kept releases (version, images, whether its data from "
          "before the next update was kept) and which release app.rollback would return to. To roll back, file "
          "request_action type app.rollback; the owner approves it. Same data as GET /v1/apps/{app_id}/releases.",
          "GET /v1/apps/{app_id}/releases", "apps:read", {"app_id": {"type": "string", "minLength": 1, "maxLength": 59}},
          ["app_id"]),
    _area("read_app_logs", "App logs", f"The last lines of an installed app's log for troubleshooting, at most "
          f"{LOG_LINES_MAX}; asking for more returns {LOG_LINES_MAX} with truncated true. Same lines as "
          "GET /v1/apps/{app_id}/logs, redacted.", "GET /v1/apps/{app_id}/logs", "logs:read",
          {"app_id": {"type": "string", "minLength": 1, "maxLength": 59},
           "component": {"type": "string", "maxLength": 253},
           "tail": {"type": "integer", "minimum": 1, "maximum": LOG_TAIL_ASK_MAX}}, ["app_id"]),
)
CORE_TOOLS = CORE_TOOLS + AREA_TOOLS

CORE_TOOL_NAMES: tuple[str, ...] = tuple(t.name for t in CORE_TOOLS)
