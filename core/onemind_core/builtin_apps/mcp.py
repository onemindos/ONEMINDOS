# SPDX-License-Identifier: Apache-2.0
"""Scoped per-app MCP tools. Reads reuse the record ACL and writes file proposals."""

from contextvars import ContextVar
from itertools import islice
from uuid import UUID, uuid4

from fastapi import Request
from pydantic import ValidationError

from ..errors import ApiError
from ..mcp.read_tools import redact
from ..mcp.tools import INVALID_PARAMS, RpcError, refusal, result
from ..surfaces.core import obj
from . import READ_SCOPE, REQUEST_SCOPE
from .records import managed_records

MESSAGES_STATUS = "get_messages_status"

RECORDER_STATUS = "get_recorder_status"

current_request: ContextVar[Request | None] = ContextVar("builtin_app_mcp_request", default=None)


class RecordTools:
    def __init__(self, service, change_type):
        self.service = service
        self.change_type = change_type
        self.names = {
            name: (entry, verb)
            for entry in service.registry.values()
            if entry.state == "records"
            for name, verb in zip(entry.mcp_tools, ("list", "get", "request"))
        }
        if messages := service.registry.get("messages"):
            if MESSAGES_STATUS in messages.mcp_tools:
                self.names[MESSAGES_STATUS] = (messages, "status")
        if (recorder := service.registry.get("recorder")) and RECORDER_STATUS in recorder.mcp_tools:
            self.names[RECORDER_STATUS] = (recorder, "transcription_status")

    def _allowed(self, p, entry, verb):
        if verb == "request" and managed_records(entry):
            return False
        request = current_request.get()
        if verb in ("status", "transcription_status"):
            return (request is not None and READ_SCOPE in (p.scopes or ())
                    and entry.id not in self.service.gw.disabled_apps()
                    and request.app.state.family.app_filter(request, p, entry.id))
        scope = REQUEST_SCOPE if verb == "request" else READ_SCOPE
        return request is not None and self.service.allows(entry, request, p, scope=scope)

    def list(self, p):
        for name, (entry, verb) in self.names.items():
            if not self._allowed(p, entry, verb):
                continue
            if verb == "status":
                yield {"name": name, "title": "Messages setup status",
                       "description": "Read whether the hub is configured for local Messages.",
                       "inputSchema": obj({}),
                       "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}}
                continue
            if verb == "transcription_status":
                yield {"name": name, "title": "Recorder setup status",
                       "description": "Read whether the hub is configured for local transcription.",
                       "inputSchema": obj({}),
                       "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}}
                continue
            args = {
                "list": obj({"q": {"type": "string", "maxLength": 200},
                             "after": {"type": "string", "format": "uuid"}}),
                "get": obj({"id": {"type": "string", "format": "uuid"}}, ["id"]),
                "request": {"type": "object", **self.change_type.json_schema()},
            }
            yield {"name": name, "title": f"{verb.title()} {entry.name} records",
                   "description": f"{verb.title()} {entry.name} records" if verb != "request" else
                                  f"Propose a change to {entry.name}; an owner must approve it.",
                   "inputSchema": args[verb],
                   "annotations": {"readOnlyHint": verb != "request", "destructiveHint": verb == "request",
                                   "openWorldHint": False}}

    def call(self, p, name, args, limits):
        entry, verb = self.names[name]
        if not self._allowed(p, entry, verb):
            return refusal("permission_denied", "this token cannot use the tool")
        wait = (limits.requests if verb == "request" else limits.reads).hit(p.id)
        if wait:
            return refusal("rate_limited", "too many calls; slow down", retry_after_s=wait)
        if verb == "status":
            if args:
                raise RpcError(INVALID_PARAMS, "Messages setup status takes no arguments")
            settings = current_request.get().app.state.messages_matrix.settings
            return result({"state": "configured" if settings.origin else "not_set_up"})
        if verb == "transcription_status":
            if args:
                raise RpcError(INVALID_PARAMS, "Recorder status takes no arguments")
            transcriber = current_request.get().app.state.recorder_transcriber
            return result({"transcription_configured": transcriber.origin is not None})
        records = self.service.records
        try:
            if verb == "request":
                change = self.change_type.validate_python(args)
                action, _ = self.service.request_change(entry, p, change, str(uuid4()))
                return result({"action_id": action["id"], "state": action["state"]})
            if verb == "get":
                row = records.current(entry, UUID(args["id"]), p)
                return result(redact(row.model_dump(mode="json", exclude={"shared_roles", "shared_agents"})),
                              ["title", "body", "tags.*"])
            q = args.get("q", "")
            if not isinstance(q, str) or len(q) > 200:
                raise ValueError
            after = str(UUID(args["after"])) if "after" in args else ""
            rows = list(islice(records.list(entry, p, q, after), 21))
            items = [row.model_dump(mode="json", exclude={"body", "shared_roles", "shared_agents"}) for row in rows[:20]]
            return result({"items": redact(items), "after": str(rows[19].id) if len(rows) > 20 else None},
                          ["items.*.title", "items.*.tags.*"])
        except ApiError as exc:
            return refusal(exc.error, exc.message)
        except (ValidationError, AttributeError, ValueError, KeyError, TypeError):
            raise RpcError(INVALID_PARAMS, "invalid record tool arguments") from None
