# SPDX-License-Identifier: Apache-2.0
"""The MCP catalogue: read tools, the one request-only tool, and resources (MCP.md §4).

Every tool is a thin call into the same service functions as a /v1 route (MCP.md §3 rule 2).
There is no approve, deny, grant, token or policy tool, and nothing in this package can reach
the approve or deny path: the router hands it a `Services` object that has no such function
(checked by tests/test_mcp_catalogue.py).

Agents read only their own actions and audit records (`actions:read:own`, `audit:read:own`, F-19).
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from pydantic import ValidationError

from .. import __version__
from ..actions import APP_CLAIMS, ActionParams, ActionRequest
from ..agent_access import JoinedAgent
from ..ai_policy import actions_for_agent, catalog_visible_to_ai, shown_policy
from ..auth import Principal
from ..errors import ApiError
from ..surfaces.core import AREA_TOOLS, AUDIT_MAX, CORE_TOOLS, LIST_ACTIONS_MAX, MAX_REASON, obj
from .limits import Limits
from .untrusted import META_KEY, mark

CATALOG_VERSION = "1.1.0"
REQUEST_TTL = timedelta(hours=24)
POLL_AFTER_S = 10
APPS_PAGE = 100
INVALID_PARAMS = -32602


def _check_reason(reason: object) -> None:
    """A reason is text the audit log will hash: a lone UTF-16 surrogate cannot be UTF-8 encoded, so it is
    refused here, before any ledger row is written (a 500 after the write would leave an unaudited action)."""
    if reason is None:
        return
    if not isinstance(reason, str) or len(reason) > MAX_REASON:
        raise RpcError(INVALID_PARAMS, f"reason must be a string of at most {MAX_REASON} characters")
    try:
        reason.encode("utf-8")
    except UnicodeEncodeError:
        raise RpcError(INVALID_PARAMS, "reason must be valid Unicode text (no lone surrogates)") from None


class RpcError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class Services:
    """What the MCP layer may call. Built by routers/mcp.py from the gateway; read and request only."""

    instance: Callable[[], dict]
    list_nodes: Callable[[], list[dict]]
    get_node: Callable[[str], dict | None]
    list_apps: Callable[[], list[dict]]
    own_actions: Callable[[str], list[dict]]
    get_action: Callable[[str], dict]
    request: Callable[[Principal, ActionRequest, str | None], tuple[dict, bool]]
    audit_list: Callable[..., tuple[list[dict], bool]]
    clock: Callable[[], datetime]
    # AIG-04: called as (principal, source) when a result carried third-party text; the gateway then
    # treats every later request from that agent as tainted (taint.py). None in a bare Services.
    mark_tainted: Callable[[Principal, str], None] | None = None
    # Request-only tools built from the descriptors of switched-on built-ins (builtins.py, #603):
    # tool name -> (action type, title, app name). A switched-off built-in's tools are not here.
    builtin_actions: Callable[[], dict[str, tuple[str, str, str]]] = lambda: {}
    # The area read tools' services (mcp/read_tools.py AreaReads, #632); None serves them as unavailable.
    area_reads: Any = None
    record_tools: Any = None
    # GET /v1/oneradio's view (oneradio.py); None serves get_oneradio as unavailable.
    oneradio: Callable[[], dict] | None = None


# ---- the catalogue: generated from the surface registry (surfaces/core.py, #605) -------------------
_obj = obj
# Every core tool is declared once in surfaces/core.py with its route, effect, exposure and scope;
# this list is generated from it. Do not add a tool here: add a ToolSurface there.
TOOLS: list[dict] = [t.mcp_tool() for t in CORE_TOOLS if "mcp" in t.exposure]
TOOL_NAMES = [t["name"] for t in TOOLS]
TOOL_ROUTES = {t.name: t.route for t in CORE_TOOLS if t.name in TOOL_NAMES}
READ_TOOLS = {t.name for t in CORE_TOOLS if t.effect == "read" and t.name in TOOL_NAMES}
AREA_TOOL_NAMES = frozenset(t.name for t in AREA_TOOLS)
APP_BOUND_TOOLS = frozenset({"list_apps", "get_app", "request_action", "list_actions", "get_action"})

RESOURCES = [
    {"uri": "onemind://catalog", "name": "catalog", "title": "App catalog",
     "description": "Every Market app: id, name, version, category, tier, scan, install status.",
     "mimeType": "application/json"},
    {"uri": "onemind://nodes", "name": "nodes", "title": "Nodes", "description": "Every machine in this OneMind.",
     "mimeType": "application/json"},
    {"uri": "onemind://audit/recent", "name": "audit-recent", "title": "My recent audit records",
     "description": "The last 100 audit records about this agent and its requests.", "mimeType": "application/json"},
]
RESOURCE_TEMPLATES = [
    {"uriTemplate": "onemind://catalog/{app_id}", "name": "app", "title": "One app", "mimeType": "application/json"},
    {"uriTemplate": "onemind://nodes/{node_id}", "name": "node", "title": "One node", "mimeType": "application/json"},
    {"uriTemplate": "onemind://actions/{action_id}", "name": "action", "title": "One of my requests",
     "mimeType": "application/json"},
]

# Where third-party text lives in each result (MCP.md §6.1).
APP_FIELDS = ["name", "description", "category", "source", "license", "links.*"]
NODE_FIELDS = ["hostname", "os.pretty"]
AUDIT_FIELDS = ["data.reason", "data.message"]
ACTION_FIELDS = ["result.message"]


def app_in_grant(p: Principal, app_id: str | None) -> bool:
    return not isinstance(p, JoinedAgent) or p.apps is None or app_id in p.apps


def tool_in_grant(p: Principal, name: str) -> bool:
    if not isinstance(p, JoinedAgent) or (p.apps is None and p.places is None):
        return True
    # Market and its lifecycle ledger have an app identity but no authoritative place.
    return p.places is None and bool(p.apps) and name in APP_BOUND_TOOLS


def resource_in_grant(p: Principal, uri: str) -> bool:
    name = {"catalog": "get_app", "actions": "get_action"}.get(uri.removeprefix("onemind://").split("/")[0], "")
    return tool_in_grant(p, name)
def requested_by_agent(action: dict, agent_id: str) -> bool:
    requester = action.get("requested_by") or {}
    return requester.get("kind") == "agent" and requester.get("id") == agent_id


def _under(prefix: str, fields: list[str]) -> list[str]:
    return [f"{prefix}.*.{f}" for f in fields] if prefix else list(fields)


def _source(structured: dict, coll: str, id_field: str, kind: str):
    """Name the wrapper source after the item's id: apps[2].description -> app:ntfy:description."""

    def name(path: str) -> str:
        if coll and path.startswith(coll + "["):
            idx = int(path[len(coll) + 1: path.index("]")])
            rest = path[path.index("]") + 2:]
            item = structured.get(coll, [])[idx]
            return f"{kind}:{item.get(id_field)}:{rest}"
        if not coll:
            return f"{kind}:{structured.get(id_field)}:{path}"
        return path

    return name


def result(structured: dict, patterns: list[str] | None = None, source=None, is_error: bool = False) -> dict:
    """structuredContent plus the same JSON as text; untrusted values marked when patterns are given."""
    if patterns:
        structured, text, paths = mark(structured, patterns, source)
    else:
        text, paths = json.dumps(structured, separators=(",", ":"), ensure_ascii=False), []
    out = {"content": [{"type": "text", "text": text}], "structuredContent": structured, "isError": is_error}
    if paths:
        out["_meta"] = {META_KEY: paths}
    return out


def refusal(error: str, message: str, **extra) -> dict:
    return result({"error": error, "message": message, "docs": f"onemind://docs/errors/{error}", **extra},
                  is_error=True)


def _args(args: dict, allowed: set[str]) -> dict:
    extra = set(args) - allowed
    if extra:
        raise RpcError(INVALID_PARAMS, f"unknown arguments: {sorted(extra)}")
    return args


def _str(args: dict, key: str, required: bool = False, max_len: int = 200) -> str | None:
    v = args.get(key)
    if v is None and not required:
        return None
    if not isinstance(v, str) or not v or len(v) > max_len:
        raise RpcError(INVALID_PARAMS, f"{key} must be a non-empty string of at most {max_len} characters")
    return v


def _int(args: dict, key: str, lo: int, hi: int | None) -> int | None:
    v = args.get(key)
    if v is None:
        return None
    if not isinstance(v, int) or isinstance(v, bool) or v < lo or (hi is not None and v > hi):
        raise RpcError(INVALID_PARAMS, f"{key} must be an integer in [{lo}, {hi if hi is not None else '∞'}]")
    return v


class Catalogue:
    def __init__(self, svc: Services, limits: Limits, *, route_enabled: Callable[[str], bool] = lambda _: True):
        self.svc = svc
        self.limits = limits
        self.route_enabled = route_enabled

    # ---- tools -----------------------------------------------------------------------------
    # ---- request-only tools from built-in descriptors (#603) ----------------------------------
    def builtin_tools(self) -> list[tuple[dict, str]]:
        """(tool, action type) for every switched-on built-in action declared with mcp: true."""
        out = []
        for name, (action_type, title, app_name) in sorted(self.svc.builtin_actions().items()):
            out.append(({
                "name": name, "title": f"{app_name}: {title}",
                "description": (
                    f"Files a request for {title} ({action_type}) in {app_name}. Nothing changes until "
                    "the owner approves it in the OneMind app; you cannot approve it yourself. The request "
                    "expires after 24 hours. Returns the action id and its state (awaiting_approval)."
                ),
                "inputSchema": _obj({
                    "params": {"type": "object", "description": f"The parameters of {action_type}."},
                    "reason": {"type": "string", "maxLength": MAX_REASON,
                               "description": "Why you ask; shown to the owner, marked as written by an agent."},
                }),
                "outputSchema": {
                    "type": "object",
                    "properties": {"action_id": {"type": "string"}, "state": {"type": "string"}},
                    "required": ["action_id", "state"],
                },
                "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False,
                                "openWorldHint": False},
            }, action_type))
        return out

    def builtin_type(self, name: object) -> str | None:
        found = self.svc.builtin_actions().get(name) if isinstance(name, str) else None
        return found[0] if found else None

    def core_tool_enabled(self, name: str) -> bool:
        return self.route_enabled(TOOL_ROUTES[name])

    def call(self, p: Principal, name: object, args: object) -> dict:
        if not isinstance(name, str):
            raise RpcError(INVALID_PARAMS, "tool name must be a string")
        builtin = None if name in TOOL_NAMES else self.builtin_type(name)
        if name not in TOOL_NAMES and builtin is None:
            raise RpcError(INVALID_PARAMS, f"unknown tool {name!r}")
        if not tool_in_grant(p, name):
            return refusal("permission_denied", "this tool is outside the agent's approved apps or places")
        if not isinstance(args, dict):
            raise RpcError(INVALID_PARAMS, "arguments must be an object")
        if builtin is not None:
            return self.t_builtin(p, builtin, args)
        if not self.core_tool_enabled(name):
            return refusal("app_disabled", "the app that serves this tool is switched off")
        if name in READ_TOOLS:
            wait = self.limits.reads.hit(p.id)
            if wait:
                return refusal("rate_limited", "too many read calls; slow down", retry_after_s=wait)
        if name in AREA_TOOL_NAMES:  # registration hook for the area read tools (#632)
            from .read_tools import call as area_call

            out = area_call(self.svc.area_reads, p, name, args)
        else:
            out = getattr(self, f"t_{name}")(p, args)
        # Area tools hand back logs, alert text and file names too: they taint like every other tool (AIG-04).
        self._taint(p, out, f"mcp:{name}")
        return out

    def _taint(self, p: Principal, out: dict, source: str) -> None:
        """An agent that was handed third-party text is tainted, whether or not it obeys it (AIG-04)."""
        if self.svc.mark_tainted is not None and not out.get("isError") and (out.get("_meta") or {}).get(META_KEY):
            self.svc.mark_tainted(p, source)

    def t_get_instance(self, p, args):
        _args(args, set())
        inst = dict(self.svc.instance())
        from .server import COMPATIBLE_VERSIONS
        from .versions import MODERN

        inst["mcp"] = {"revisions": [*COMPATIBLE_VERSIONS, MODERN], "catalog_version": CATALOG_VERSION}
        return result(inst)

    def t_list_nodes(self, p, args):
        _args(args, set())
        s = {"nodes": self.svc.list_nodes()}
        return result(s, _under("nodes", NODE_FIELDS), _source(s, "nodes", "node_id", "node"))

    def t_get_node(self, p, args):
        node_id = _str(_args(args, {"node_id"}), "node_id", True)
        node = self.svc.get_node(node_id)
        if node is None:
            return refusal("not_found", "no such node")
        return result(node, NODE_FIELDS, _source(node, "", "node_id", "node"))

    def t_get_oneradio(self, p, args):
        _args(args, set())
        if self.svc.oneradio is None:
            return refusal("unavailable", "OneRadio is not served by this gateway")
        s = self.svc.oneradio()
        # Machine names come from the machines' own heartbeats: untrusted text, marked like list_nodes marks them.
        return result(s, ["receivers.*.hostname", "radios.*.hostname"], _source(s, "", "node_id", "oneradio"))

    def _apps(self, p, category=None, installed=None) -> list[dict]:
        # Filter before pagination, wrapping or serialization (text AND structuredContent).
        rows = [a for a in self.svc.list_apps() if app_in_grant(p, a.get("id")) and catalog_visible_to_ai(a)]
        if category is not None:
            rows = [a for a in rows if a.get("category") == category]
        if installed is not None:
            rows = [a for a in rows if bool(a.get("installed")) is installed]
        # aiPolicy shown exactly as GET /v1/apps shows it (models.CatalogApp).
        return [{**a, "aiPolicy": shown_policy(a)} for a in rows]

    def t_list_apps(self, p, args):
        _args(args, {"category", "installed", "cursor"})
        installed = args.get("installed")
        if installed is not None and not isinstance(installed, bool):
            raise RpcError(INVALID_PARAMS, "installed must be a boolean")
        cursor = _str(args, "cursor", max_len=20)
        start = int(cursor) if cursor and cursor.isascii() and cursor.isdigit() else 0
        rows = self._apps(p, _str(args, "category", max_len=80), installed)
        page = rows[start: start + APPS_PAGE]
        s: dict[str, Any] = {"apps": page}
        if start + APPS_PAGE < len(rows):
            s["next_cursor"] = str(start + APPS_PAGE)
        return result(s, _under("apps", APP_FIELDS), _source(s, "apps", "id", "app"))

    def t_get_app(self, p, args):
        app_id = _str(_args(args, {"app_id"}), "app_id", True)
        app = next((a for a in self._apps(p) if a.get("id") == app_id), None)
        if app is None:
            return refusal("not_found", f"app {app_id!r} is not in the catalog")
        return result(app, APP_FIELDS, _source(app, "", "id", "app"))

    def t_list_actions(self, p, args):
        _args(args, {"state", "type", "limit"})
        state, type_ = _str(args, "state", max_len=40), _str(args, "type", max_len=40)
        limit = _int(args, "limit", 1, LIST_ACTIONS_MAX) or LIST_ACTIONS_MAX
        rows = [a for a in self.svc.own_actions(p.id)
                if self._action_in_grant(p, a) and (state is None or a["state"] == state)
                and (type_ is None or a["type"] == type_)]
        rows.sort(key=lambda a: a["created_at"], reverse=True)
        s = {"actions": self._for_agent(rows[:limit])}
        return result(s, _under("actions", ACTION_FIELDS), _source(s, "actions", "id", "action"))

    def _own_action(self, p: Principal, action_id: str) -> dict | None:
        """The agent's own action, already as the agent may see it (aiPolicy, #165): get_action,
        onemind://actions/{id} and the tasks extension (tasks/get) all read it through here."""
        try:
            a = self.svc.get_action(action_id)
        except ApiError:
            return None
        if not requested_by_agent(a, p.id) or not self._action_in_grant(p, a):
            return None
        return self._for_agent([a])[0]

    @staticmethod
    def _action_in_grant(p: Principal, action: dict) -> bool:
        if not isinstance(p, JoinedAgent) or (p.apps is None and p.places is None):
            return True
        return (p.places is None and action["type"] in APP_CLAIMS
                and app_in_grant(p, action["params"].get("app_id")))

    def t_get_action(self, p, args):
        action_id = _str(_args(args, {"action_id"}), "action_id", True)
        a = self._own_action(p, action_id)
        if a is None:  # someone else's action looks exactly like a missing one
            return refusal("not_found", "no such action among your requests")
        return result(a, ACTION_FIELDS, _source(a, "", "id", "action"))

    def _for_agent(self, rows: list[dict]) -> list[dict]:
        """aiPolicy (#165) before any action leaves: an app's tool output reaches the agent only when
        the app's catalog policy allows app data to go to an AI. An app outside the catalog has none."""
        return actions_for_agent(rows, self.svc.list_apps)  # the same call as the agent REST readers

    def t_search_audit(self, p, args):
        _args(args, {"event", "since", "until", "after_seq", "limit"})
        try:
            rows, more = self.svc.audit_list(
                p, event=_str(args, "event"), since=_str(args, "since", max_len=40),
                until=_str(args, "until", max_len=40),
                after_seq=_int(args, "after_seq", 0, None), limit=_int(args, "limit", 1, AUDIT_MAX) or AUDIT_MAX,
            )
        except ValueError as e:
            raise RpcError(INVALID_PARAMS, str(e)) from None
        s: dict[str, Any] = {"entries": rows}
        if more and rows:
            s["next_cursor"] = str(rows[-1]["seq"])
        return result(s, _under("entries", AUDIT_FIELDS), _source(s, "entries", "seq", "audit"))

    def t_request_action(self, p, args):
        _args(args, {"type", "app_id", "reason"})
        reason = args.get("reason")
        _check_reason(reason)
        if args.get("type") not in APP_CLAIMS:  # lifecycle types only; feature types (§12.22) are never an agent's
            raise RpcError(INVALID_PARAMS, f"invalid arguments: type: must be one of {sorted(APP_CLAIMS)}")
        try:
            req = ActionRequest(
                type=args.get("type"),
                params=ActionParams(app_id=args.get("app_id")),
                idempotency_key=f"mcp-{uuid.uuid4()}",
                expires_at=self.svc.clock() + REQUEST_TTL,
            )
        except ValidationError as exc:
            problems = "; ".join(f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}" for e in exc.errors())
            raise RpcError(INVALID_PARAMS, f"invalid arguments: {problems}") from exc
        if not app_in_grant(p, req.params.app_id):
            return refusal("permission_denied", "this app is outside the agent's approved apps")
        return self._file(p, req, reason, lambda a: a["params"].get("app_id") == req.params.app_id)

    def t_builtin(self, p, action_type: str, args: dict):
        """A built-in's declared action: files the request, exactly like request_action. The feature's
        own rules (who may request, its params model) decide; only a person ever approves."""
        _args(args, {"params", "reason"})
        reason, params = args.get("reason"), args.get("params", {})
        _check_reason(reason)
        if not isinstance(params, dict):
            raise RpcError(INVALID_PARAMS, "params must be an object")
        try:
            req = ActionRequest(type=action_type, params=params, idempotency_key=f"mcp-{uuid.uuid4()}",
                                expires_at=self.svc.clock() + REQUEST_TTL)
        except ValidationError as exc:
            raise RpcError(INVALID_PARAMS, f"invalid arguments: {exc.errors()[0]['msg']}") from exc
        return self._file(p, req, reason, lambda a: a["params"] == params)

    def _file(self, p, req: ActionRequest, reason: str | None, same_params: Callable[[dict], bool]) -> dict:
        pending = [a for a in self.svc.own_actions(p.id) if a["state"] in ("requested", "awaiting_approval")]
        same = next((a for a in pending if a["type"] == req.type and same_params(a)), None)
        if same is not None:  # no duplicate approval cards
            return result(self._filed(same) | {"duplicate": True})
        cap = self.limits.settings.pending_max
        if len(pending) >= cap:
            return refusal("rate_limited", f"{cap} requests already wait for the owner", reason="too_many_pending")
        wait = self.limits.requests.hit(p.id)
        if wait:
            return refusal("rate_limited", "too many requests this hour", retry_after_s=wait)
        clean_reason = None
        if reason:
            from .untrusted import clean

            clean_reason = clean(reason, "reason") or None
        try:
            body, _ = self.svc.request(p, req, clean_reason)
        except ApiError as e:
            # A refusal is a tool result the model can read and act on, not a protocol error.
            return refusal(e.error, e.message)
        return result(self._filed(body))

    @staticmethod
    def _filed(a: dict) -> dict:
        return {
            "action_id": a["id"], "state": a["state"], "expires_at": a.get("expires_at"),
            "poll_after_s": POLL_AFTER_S,
            "next": "The owner must approve this in the OneMind app. Check it with get_action.",
        }

    # ---- resources -------------------------------------------------------------------------
    def read_resource(self, p: Principal, uri: object) -> dict:
        if not isinstance(uri, str) or not uri.startswith("onemind://"):
            raise RpcError(INVALID_PARAMS, "uri must be an onemind:// resource")
        if not resource_in_grant(p, uri):
            raise RpcError(-32002, f"resource not found: {uri}")
        wait = self.limits.reads.hit(p.id)
        if wait:
            raise RpcError(-32000, f"rate_limited: retry after {wait} s")
        path = uri[len("onemind://"):]
        parts = path.split("/")
        if path == "catalog":
            s = {"apps": [{k: a.get(k) for k in ("id", "name", "version", "category", "tier", "scan", "status")}
                          for a in self._apps(p)]}
            r = result(s, _under("apps", ["name", "category"]), _source(s, "apps", "id", "app"))
        elif len(parts) == 2 and parts[0] == "catalog":
            r = self.t_get_app(p, {"app_id": parts[1]})
        elif path == "nodes":
            r = self.t_list_nodes(p, {})
        elif len(parts) == 2 and parts[0] == "nodes":
            r = self.t_get_node(p, {"node_id": parts[1]})
        elif len(parts) == 2 and parts[0] == "actions":
            r = self.t_get_action(p, {"action_id": parts[1]})
        elif path == "audit/recent":
            rows, _ = self.svc.audit_list(p, limit=100_000)
            s = {"entries": rows[-100:]}
            r = result(s, _under("entries", AUDIT_FIELDS), _source(s, "entries", "seq", "audit"))
        else:
            raise RpcError(-32002, f"resource not found: {uri}")
        if r["isError"]:
            raise RpcError(-32002, f"resource not found: {uri}")
        self._taint(p, r, f"mcp:resource:{parts[0]}")
        content = {"uri": uri, "mimeType": "application/json", "text": r["content"][0]["text"]}
        if "_meta" in r:
            content["_meta"] = r["_meta"]
        return {"contents": [content]}
