# SPDX-License-Identifier: Apache-2.0
"""Scope broker-authenticated MCP requests to the key's current OneMind grant."""

import json
import re

from starlette.requests import Request

from .agent_access import JoinedAgent
from .agent_discovery import active_join
from .auth import agent_principal
from .builtin_apps.mcp import current_request
from .errors import ApiError
from .mcp.tools import RpcError

REQUEST_PATTERN = re.compile(r"onemind\.request\.agent\.([a-z0-9][a-z0-9_-]{0,62})\.mcp")
MAX_REQUEST_BYTES = 24 * 1024
PENDING = -32003


def respond(identifier, *, result=None, error=None):
    fields = {"result": result} if error is None else {"error": {"code": error[0], "message": error[1]}}
    return json.dumps({"jsonrpc": "2.0", "id": identifier, **fields}, ensure_ascii=False).encode()


class AgentRpc:
    def __init__(self, app, gw):
        self.app, self.gw = app, gw

    def __call__(self, subject: str, payload: bytes) -> bytes:
        name = REQUEST_PATTERN.fullmatch(subject)
        if name is None or len(payload) > MAX_REQUEST_BYTES:
            return respond(None, error=(-32600, "Invalid agent request"))
        try:
            body = json.loads(payload)
        except ValueError:
            return respond(None, error=(-32700, "Request body is not JSON"))
        if not isinstance(body, dict):
            return respond(None, error=(-32600, "Expected one JSON-RPC request"))
        identifier = body.get("id")
        method = body.get("method")
        params = body.get("params", {})
        if (body.get("jsonrpc") != "2.0" or type(identifier) not in (str, int)
                or method not in ("tools/list", "tools/call") or not isinstance(params, dict)):
            return respond(None, error=(-32600, "Invalid agent request"))

        pid = f"agent:{name[1]}"
        mcp = self.app.state.mcp_endpoint
        if mcp.limits.messages.hit(pid):
            return respond(identifier, error=(-32029, "Slow down agent requests"))
        # Owner and session labels are not authentication. NATS pins the agent token itself
        # on the request subject, and the gateway rechecks its key registration for each call.
        grant = active_join(self.gw.db, pid)
        request = Request({"type": "http", "method": "POST", "path": "/mcp", "headers": []})
        try:
            self.app.state.agent_stop.refuse_agent_request(request, agent_principal(pid))
        except ApiError:
            return respond(identifier, error=(-32004, "The owner stopped this agent"))
        if grant is None:
            return respond(identifier, error=(PENDING, "Agent is awaiting approval"))
        principal = JoinedAgent.from_grant(grant)
        marker = current_request.set(request)
        try:
            result = mcp.dispatch(principal, method, params)
        except RpcError as error:
            return respond(identifier, error=(error.code, error.message))
        finally:
            current_request.reset(marker)
        if method == "tools/call":
            name = params.get("name")
            self.gw.audit.append("agent.tool_called", principal.as_dict(), None,
                                 {"tool": name if isinstance(name, str) else "", "is_error": bool(result.get("isError"))})
        return respond(identifier, result=result)
