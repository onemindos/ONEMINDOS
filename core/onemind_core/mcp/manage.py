# SPDX-License-Identifier: Apache-2.0
"""OneMCP: the owner's view and switches for the box's own MCP server (founder app list, 2026-12-06).

What it shows (owner only, GET /v1/mcp/overview):
- the server: where it listens (POST /mcp, the `onemind mcp` stdio bridge, NATS) and the protocol revisions;
- every tool the gateway can serve on /mcp (core, built-in request tools, app tools), with its scope, whether it
  reads or files a request, and whether the owner switched it off;
- every agent credential that can reach /mcp (static-file agents and agent tokens), its scopes and the tools those
  scopes let it see. This is computed with the same checks /mcp runs (mcp/authz.py), never a second rule.

What it changes:
- Switch a tool off: at once, audited (`mcp.tool.disabled`). Like taking a device off the mesh, it only reduces
  what agents can do, so it needs no approval; tools/list drops it and a call gets the tool error `tool_disabled`.
- Switch it back on: files `mcp.tool.enable`, which waits for an owner's approval like every other change that
  gives an agent more. Nothing here can approve, and no MCP tool reaches these routes (they are owner-only REST).

The audit of calls (GET /v1/mcp/calls) reads the hash-chained audit log: one `mcp.call` line per tools/call (tool
name and outcome only, never arguments or results) and the `authz.denied` lines /mcp writes on refusals.

Outside MCP servers: the gateway does not proxy agents to outside MCP servers (docs/leap/dev/MCP.md §1 non-goal;
token passthrough is forbidden). The approved way to add outside tools is a Market app or plugin that declares
them: installing it is an owner-approved app.install, and its tools then appear in this list under the app.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import DateTime, String, select
from sqlalchemy.orm import Mapped, mapped_column

from ..auditread import iter_records
from ..auth import ALWAYS_GRANTED, MCP_FEATURE_SCOPES, MCP_SCOPES, Principal
from ..errors import ApiError
from ..executors import ExecResult
from ..ledger import Base, iso
from ..store import FeatureSchema
from . import authz, versions

SCHEMA = FeatureSchema("mcp_switches")
ENABLE_ACTION = "mcp.tool.enable"
TOOL_RE = r"^[a-z][a-z0-9_.:-]{0,127}$"
CALL_EVENTS = ("mcp.call", "mcp.tool.disabled", "mcp.tool.enabled")
DENIED_PREFIXES = ("call tool ", "read resource ", "use the MCP endpoint", "use tasks/")
MAX_CALLS = 500


class ToolSwitchRow(Base):
    __tablename__ = "mcp_tool_switches"
    tool: Mapped[str] = mapped_column(String(128), primary_key=True)
    disabled_by: Mapped[str] = mapped_column(String(100))
    disabled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ToolEnableParams(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool: str = Field(pattern=TOOL_RE)


class McpTool(BaseModel):
    name: str
    title: str
    source: Literal["core", "builtin", "app", "records"]
    app_id: str | None = None
    effect: str = Field(description="read, or write: it only files a request an owner approves")
    scope: str = Field(description="the scope an agent token needs; actions:request:* means the requested type's own")
    available: bool = Field(description="false: the app that owns the tool's route is switched off")
    enabled: bool = Field(description="false: the owner switched this tool off for every agent")
    disabled_at: str | None = None
    disabled_by: str | None = None


class McpAgent(BaseModel):
    id: str = Field(description="the principal id the gateway records, e.g. hermes or agent:claude")
    source: Literal["file", "token"]
    names: list[str] = Field(description="the names of this principal's live tokens")
    scopes: list[str]
    tools: list[str] = Field(description="the tools tools/list shows this agent now")
    last_used_at: str | None = None


class McpServerInfo(BaseModel):
    endpoint: str
    protocol_versions: list[str]
    transports: list[str]
    instructions: str


class McpOverview(BaseModel):
    """GET /v1/mcp/overview."""

    server: McpServerInfo
    tools: list[McpTool]
    agents: list[McpAgent]
    kill_switch: bool | None = Field(description="true: every agent is refused (GET /v1/agents/kill-switch); null: unknown")


class McpToolSwitched(BaseModel):
    tool: str
    enabled: bool


class McpCall(BaseModel):
    seq: int | None
    ts: str | None
    event: str
    agent: str | None
    tool: str | None
    outcome: str | None = Field(description="ok | refused | error for mcp.call; denied for a refusal at the door")


class McpManager:
    def __init__(self, gw: Any, state: Any, catalogue: Any, instructions: str):
        self.gw, self.state, self.catalogue, self.instructions = gw, state, catalogue, instructions
        gw.actions.register_type(ENABLE_ACTION, self._action())

    # ---- switches -----------------------------------------------------------------------------
    def disabled(self) -> frozenset[str]:
        with self.gw.db.session() as s:
            return frozenset(s.scalars(select(ToolSwitchRow.tool)))

    def _rows(self) -> dict[str, ToolSwitchRow]:
        with self.gw.db.session() as s:
            return {r.tool: r for r in s.scalars(select(ToolSwitchRow))}

    def _known(self) -> dict[str, McpTool]:
        return {t.name: t for t in self.tools()}

    def _owner(self, p: Principal, what: str) -> None:
        if not (p.kind == "person" and p.is_owner):
            raise self.gw.actions._deny(p, what)

    def disable(self, p: Principal, tool: str) -> dict:
        self._owner(p, "switch an MCP tool off")
        if tool not in self._known():
            raise ApiError(404, "not_found", f"There is no MCP tool {tool}.")
        with self.gw.db.session.begin() as s:
            if s.get(ToolSwitchRow, tool) is None:
                s.add(ToolSwitchRow(tool=tool, disabled_by=p.id, disabled_at=self.gw.clock()))
                fresh = True
            else:
                fresh = False
        if fresh:
            self.gw.audit.append("mcp.tool.disabled", p.as_dict(), None, {"tool": tool})
        return {"tool": tool, "enabled": False}

    def request_enable(self, p: Principal, tool: str, idempotency_key: str | None) -> tuple[dict, bool]:
        self._owner(p, "switch an MCP tool on")
        self._enable_problem({"tool": tool}, p)
        from datetime import timedelta

        return self.gw.actions.request_feature(
            p, ENABLE_ACTION, {"tool": tool}, idempotency_key=idempotency_key or f"mcp-tool-enable:{tool}:{iso(self.gw.clock())}",
            expires_at=self.gw.clock() + timedelta(hours=24))

    def _enable_problem(self, params: dict, _p: Principal | None = None) -> None:
        tool = params["tool"]
        if tool not in self._known():
            raise ApiError(404, "not_found", f"There is no MCP tool {tool}.")
        if tool not in self.disabled():
            raise ApiError(409, "conflict", f"The MCP tool {tool} is already on.", reason="already_on")

    def _action(self):
        from ..actions import FeatureAction

        def check(a) -> str | None:  # at approval: the tool must still be off and still exist
            tool = a.params.get("tool")
            if tool not in self.disabled():
                return f"The MCP tool {tool} is already on."
            return None

        def run(a, finish) -> None:
            with self.gw.db.session.begin() as s:
                row = s.get(ToolSwitchRow, a.params["tool"])
                if row is not None:
                    s.delete(row)
            self.gw.audit.append("mcp.tool.enabled", None, a.id, {"tool": a.params["tool"]})
            finish(ExecResult("succeeded", f"The MCP tool {a.params['tool']} is on again.",
                              steps=[{"step": "switch", "result": "on"}]))

        # sensitive: it gives agents more (contract §12.3). Only an owner files it; an owner approves it.
        return FeatureAction("sensitive", run, frozenset(), check=check, params_model=ToolEnableParams,
                             check_request=self._enable_problem)

    # ---- the catalogue ------------------------------------------------------------------------
    def tools(self) -> list[McpTool]:
        rows = self._rows()

        def make(name: str, title: str, source: str, effect: str, scope: str, available: bool,
                 app_id: str | None = None) -> McpTool:
            row = rows.get(name)
            return McpTool(name=name, title=title, source=source, app_id=app_id, effect=effect, scope=scope,
                           available=available, enabled=row is None,
                           disabled_at=iso(row.disabled_at) if row else None, disabled_by=row.disabled_by if row else None)

        from .tools import TOOLS

        out = [make(t["name"], t.get("title") or t["name"], "core",
                    "read" if (t.get("annotations") or {}).get("readOnlyHint") else "write",
                    authz.TOOL_SCOPES.get(t["name"], "instance:read"), self.catalogue.core_tool_enabled(t["name"]))
               for t in TOOLS]
        for tool, action_type in self.catalogue.builtin_tools():
            out.append(make(tool["name"], tool.get("title") or tool["name"], "builtin", "write",
                            authz.request_scope(action_type), True))
        records = self.catalogue.svc.record_tools
        if records is not None:
            from ..builtin_apps import READ_SCOPE, REQUEST_SCOPE

            for name, (entry, verb) in sorted(records.names.items()):
                out.append(make(name, f"{entry.name}: {verb}", "records", "write" if verb == "request" else "read",
                                REQUEST_SCOPE if verb == "request" else READ_SCOPE,
                                entry.id not in self.gw.disabled_apps(), entry.id))
        surfaces = getattr(self.state, "surfaces", None)
        if surfaces is not None:
            seen = {t.name for t in out}
            try:
                listed = surfaces.view(lambda _app: True).get("tools", [])
            except Exception:  # noqa: BLE001 - the app list is advisory here; core tools still show
                listed = []
            for t in listed:
                if t.get("app_id") and t["name"] not in seen:
                    out.append(make(t["name"], t.get("title") or t["name"], "app", t.get("effect") or "read",
                                    t.get("scope") or "", True, t["app_id"]))
        return out

    # ---- agents -------------------------------------------------------------------------------
    def _granted_for_token(self, scopes: list[str]) -> frozenset[str]:
        from ..identity.scopes import within

        return ALWAYS_GRANTED | frozenset(s for s in (*MCP_SCOPES, *MCP_FEATURE_SCOPES) if within(s, scopes))

    def _visible(self, granted: frozenset[str], tools: list[McpTool]) -> list[str]:
        out = []
        for t in tools:
            if not (t.enabled and t.available):
                continue
            if t.scope == "actions:request:*":
                ok = any(x.startswith("actions:request:") for x in granted)
            else:
                ok = t.scope in granted
            if ok:
                out.append(t.name)
        return out

    def agents(self, ctx: Any, p: Principal, tools: list[McpTool]) -> list[McpAgent]:
        found: dict[str, dict] = {}
        for pr in self.gw.tokens.principals():
            if pr.kind != "agent":
                continue
            g = authz.granted(pr)
            found[pr.id] = {"id": pr.id, "source": "file", "names": [pr.id], "granted": set(g), "last_used_at": None}
        identity = getattr(self.state, "identity", None)
        if identity is not None:
            try:
                rows = identity.list_tokens(ctx, p)
            except ApiError:
                rows = []
            for r in rows:
                if r.get("kind") != "agent" or r.get("source") == "file":
                    continue
                item = found.setdefault(r["principal_id"], {"id": r["principal_id"], "source": "token", "names": [],
                                                            "granted": set(), "last_used_at": None})
                item["names"].append(r.get("name") or r["principal_id"])
                item["granted"] |= self._granted_for_token(r.get("scopes") or [])
                if r.get("last_used_at") and (item["last_used_at"] or "") < r["last_used_at"]:
                    item["last_used_at"] = r["last_used_at"]
        return [McpAgent(id=a["id"], source=a["source"], names=sorted(set(a["names"])),
                         scopes=sorted(a["granted"]), tools=self._visible(frozenset(a["granted"]), tools),
                         last_used_at=a["last_used_at"]) for a in sorted(found.values(), key=lambda x: x["id"])]

    def overview(self, ctx: Any, p: Principal) -> dict:
        self._owner(p, "read the MCP overview")
        tools = self.tools()
        stop = getattr(self.state, "agent_stop", None)
        kill = None
        if stop is not None:
            try:
                kill = bool(stop.on)
            except Exception:  # noqa: BLE001 - shown as unknown, never as off
                kill = None
        return McpOverview(
            server=McpServerInfo(endpoint="/mcp", protocol_versions=list(versions.SUPPORTED),
                                 transports=["Streamable HTTP (POST /mcp)", "stdio: onemind mcp",
                                             "NATS: onemind mcp --nats"],
                                 instructions=self.instructions),
            tools=tools, agents=self.agents(ctx, p, tools), kill_switch=kill,
        ).model_dump(mode="json")

    # ---- the audit of calls -------------------------------------------------------------------
    def calls(self, p: Principal, *, agent: str | None = None, limit: int = 100,
              before: int | None = None) -> tuple[list[dict], bool]:
        """Newest first. `before`: only records with a smaller seq (the cursor of the next page)."""
        self._owner(p, "read the MCP call log")
        out: list[dict] = []
        for _, rec in iter_records(self.gw.audit.path):
            event = rec.get("event")
            data = rec.get("data") or {}
            who = (rec.get("principal") or {})
            seq = rec.get("seq")
            if before is not None and not (isinstance(seq, int) and seq < before):
                continue
            if event in CALL_EVENTS:
                row = {"tool": data.get("tool"), "outcome": data.get("outcome")}
            elif event == "authz.denied" and who.get("kind") == "agent" and \
                    str(data.get("attempted", "")).startswith(DENIED_PREFIXES):
                attempted = str(data["attempted"])
                tool = attempted.removeprefix("call tool ") if attempted.startswith("call tool ") else None
                row = {"tool": tool, "outcome": "denied"}
            else:
                continue
            if agent and who.get("id") != agent:
                continue
            out.append({"seq": seq, "ts": rec.get("ts"), "event": event,
                        "agent": who.get("id") if who.get("kind") == "agent" else None, **row})
        out.reverse()
        limit = max(1, min(limit, MAX_CALLS))
        return out[:limit], len(out) > limit
