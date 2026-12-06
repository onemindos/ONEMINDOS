# SPDX-License-Identifier: Apache-2.0
"""Contract §11.3: POST /mcp, MCP Streamable HTTP for agent principals only."""

from __future__ import annotations

from dataclasses import replace
from urllib.parse import urlencode

from fastapi import Depends, FastAPI, Header, Path, Query, Request
from fastapi.responses import JSONResponse, Response

from ..apimodels import OneRadioView
from ..auth import Principal
from ..builtin_apps.mcp import RecordTools, current_request
from ..context import Gateway
from ..guard import reads_body
from ..errors import error_responses
from ..identity import ctx_of
from ..identity.scopes import register_route_scope
from .. import __version__
from ..auditread import AuditReader
from ..mcp import Catalogue, Limits, McpEndpoint, McpSettings, Services
from ..mcp.manage import TOOL_RE, McpCall, McpManager, McpOverview, McpToolSwitched
from ..mcp.read_tools import AreaReads
from ..mcp.server import INSTRUCTIONS
from ..apimodels import Action
from ..mcp.tools import requested_by_agent
from ..surfaces.core import CORE_TOOLS
from ..work.access import work_reader_context
from .apps import app_rows
from .builtin_apps import CHANGE
from .audit import owned_action_ids
from .notifications import _can_see as can_see_alert


# Route order in the app and in /openapi.json (routers/__init__.py).
ORDER = 140

# OneMCP (mcp/manage.py): the owner's console for this MCP server. Only an owner holds every scope.
register_route_scope("GET,HEAD", r"/v1/mcp/overview", ("*",))
register_route_scope("GET,HEAD", r"/v1/mcp/calls", ("*",))
register_route_scope("POST", r"/v1/mcp/tools/[^/]+/(disable|enable)", ("*",))

# Named from the one declaration of each tool (surfaces/core.py), not by hand.
READS = [t.name for t in CORE_TOOLS if t.effect == "read" and "mcp" in t.exposure]
REQUESTS = [t.name for t in CORE_TOOLS if t.effect != "read" and "mcp" in t.exposure]


def oneradio_view(state, gw: Gateway) -> dict:
    """The same view GET /v1/oneradio serves (routers/oneradio.py, ORDER 112, registered before this one)."""
    nodes = gw.registry.list()
    return OneRadioView.model_validate(state.oneradio.view(nodes, state.radios.cards(nodes))).model_dump(mode="json", by_alias=True)


def register(app: FastAPI, gw: Gateway) -> None:
    actions = gw.actions
    principal = gw.principal
    reader = AuditReader(gw.settings.audit_path, gw.clock, owned_action_ids(gw))
    services = Services(
        instance=lambda: {"name": gw.settings.instance_name, "version": __version__,
                          "hub_node_id": gw.settings.node_id},
        list_nodes=gw.registry.list,
        get_node=gw.registry.get,
        list_apps=lambda: app_rows(gw),
        own_actions=lambda pid: [a for a in actions.owned_by(pid) if requested_by_agent(a, pid)],
        get_action=actions.get,
        request=lambda p, req, reason: actions.create(p, req, reason=reason),
        audit_list=reader.list,
        clock=gw.clock,
        mark_tainted=lambda p, source: actions.taint.mark(p.id, source),
        # Request-only tools of switched-on built-ins, from the surface registry (#605): read on every
        # call, so a switched-off app's tools leave tools/list at once; refused declarations never appear.
        builtin_actions=app.state.surfaces.mcp_actions,
        record_tools=RecordTools(app.state.builtin_apps, CHANGE),
        area_reads=AreaReads(app.state, gw, lambda: app_rows(gw), can_see_alert),  # backups, logs, ... (#632)
        oneradio=lambda: oneradio_view(app.state, gw),  # GET /v1/oneradio's view
    )
    limits = Limits(gw.settings.section(McpSettings), gw.clock)
    catalogue = Catalogue(services, limits, route_enabled=app.state.surfaces.route_enabled)
    manager = McpManager(gw, app.state, catalogue, INSTRUCTIONS)
    app.state.mcp_manager = manager

    def record_call(p: Principal, tool: str | None, outcome: str) -> None:
        gw.audit.append("mcp.call", p.as_dict(), None, {"tool": tool, "outcome": outcome})

    mcp = McpEndpoint(catalogue, limits, refuse=lambda p, what: actions._deny(p, what),
                      disabled=manager.disabled, record=record_call)

    app.state.mcp_endpoint = mcp

    # ---- OneMCP: the owner's console (owner only; no MCP tool reaches these routes) -------------------
    Tool = Path(pattern=TOOL_RE, max_length=128)
    OWNER_ONLY = {"security": [{"bearer": ["*"]}]}

    @app.get("/v1/mcp/overview", tags=["mcp"], operation_id="mcp.overview", response_model=McpOverview,
             responses=error_responses(401, 403), openapi_extra=OWNER_ONLY)
    def mcp_overview(request: Request, p: Principal = Depends(principal)):
        """The box's MCP server: where it listens, every tool it can serve with its scope and switch, and every agent
        credential that can reach it with the tools its scopes show it now. Owner only."""
        return manager.overview(ctx_of(request), p)

    @app.get("/v1/mcp/calls", tags=["mcp"], operation_id="mcp.calls",
             responses={200: {"model": list[McpCall], "headers": {"Link": {
                 "description": 'The next page: `<...?cursor=...>; rel="next"` (contract §12.1)', "schema": {"type": "string"}}}},
                 **error_responses(401, 403, 422)}, openapi_extra=OWNER_ONLY)
    def mcp_calls(request: Request, p: Principal = Depends(principal),
                  agent: str | None = Query(default=None, max_length=100),
                  limit: int = Query(default=100, ge=1, le=500),
                  cursor: str | None = Query(default=None, pattern=r"^[0-9]{1,18}$")):
        """Agents' MCP tool calls (tool and outcome, never arguments), refusals at the door and switch changes, newest
        first, from the hash-chained audit log. Owner only."""
        rows, more = manager.calls(p, agent=agent, limit=limit, before=int(cursor) if cursor else None)
        headers = {}
        if more and rows and isinstance(rows[-1]["seq"], int):
            q = {k: v for k, v in request.query_params.items() if k != "cursor"} | {"cursor": str(rows[-1]["seq"])}
            headers["Link"] = f'</v1/mcp/calls?{urlencode(q)}>; rel="next"'
        return JSONResponse(rows, headers=headers)

    @app.post("/v1/mcp/tools/{tool}/disable", tags=["mcp"], operation_id="mcp.tools.disable",
              response_model=McpToolSwitched, responses=error_responses(401, 403, 404, 422), openapi_extra=OWNER_ONLY)
    def mcp_tool_disable(tool: str = Tool, p: Principal = Depends(principal)):
        """Switch a tool off for every agent, at once. It only reduces what agents can do, so it needs no approval;
        audited as mcp.tool.disabled. Owner only."""
        return manager.disable(p, tool)

    @app.post("/v1/mcp/tools/{tool}/enable", tags=["mcp"], operation_id="mcp.tools.enable", status_code=202,
              response_model=Action, responses={200: {"model": Action, "description": "Idempotent replay"},
                                                **error_responses(401, 403, 404, 409, 422)}, openapi_extra=OWNER_ONLY)
    def mcp_tool_enable(tool: str = Tool, p: Principal = Depends(principal),
                        idem: str | None = Header(default=None, alias="Idempotency-Key", min_length=1, max_length=200)):
        """Ask to switch a tool back on: files mcp.tool.enable, which an owner approves in Approvals (it gives agents
        more). Owner only."""
        out, created = manager.request_enable(p, tool, idem)
        return JSONResponse(status_code=202 if created else 200, content=out, headers={"Location": f"/v1/actions/{out['id']}"})

    @app.post(
        "/mcp",
        tags=["mcp"],
        operation_id="mcp.post",
        summary="MCP Streamable HTTP endpoint (protocol 2025-06-18), agents only",
        description=(
            "One JSON-RPC 2.0 message per request: initialize, ping, tools/list, tools/call. "
            f"Read tools ({', '.join(READS)}), one request-only tool ({', '.join(REQUESTS)}) and onemind:// "
            "resources. No approve tool. Notifications get 202; over the per-agent message limit, 429."
        ),
        openapi_extra={"requestBody": {"required": True, "content": {"application/json": {"schema": {"type": "object"}}}}},
        responses={202: {"description": "Notification or response accepted"}, **error_responses(401, 403, 429)},
    )
    @reads_body
    async def mcp_post(request: Request, p: Principal = Depends(principal)):
        with work_reader_context(request, p):
            ctx = ctx_of(request)
            if p.kind == "agent" and ctx is not None:
                # An identity credential never inherits the static-token v0 bundle (design PR 4, gap 4): its MCP
                # scopes are rebuilt from the scopes it was minted with, every time. A broad scope covers its
                # narrowed forms (actions:request covers actions:request:app.install); a narrowed scope covers
                # only itself, so an actions:request:app.install token reaches /mcp for that one type.
                from ..auth import ALWAYS_GRANTED, MCP_FEATURE_SCOPES, MCP_SCOPES
                from ..identity.scopes import within

                p = replace(p, scopes=ALWAYS_GRANTED | frozenset(
                    scope for scope in (*MCP_SCOPES, *MCP_FEATURE_SCOPES) if within(scope, ctx.scopes)
                ))
            marker = current_request.set(request)
            try:
                return await mcp.handle(request, p)
            finally:
                current_request.reset(marker)

    @app.api_route("/mcp", methods=["GET", "DELETE"], include_in_schema=False)
    def mcp_other(_: Principal = Depends(principal)):
        # No server-initiated SSE stream and no sessions (Streamable HTTP allows 405 for both).
        return Response(status_code=405, headers={"Allow": "POST"})
