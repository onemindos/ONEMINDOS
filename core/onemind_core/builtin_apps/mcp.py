# SPDX-License-Identifier: Apache-2.0
"""Scoped per-app MCP tools. Reads reuse the record ACL and writes file proposals."""

from contextvars import ContextVar
from itertools import islice
from typing import get_args
from uuid import UUID, uuid4

from fastapi import Request
from pydantic import ValidationError

from ..agent_access import JoinedAgent
from ..errors import ApiError
from ..mcp.read_tools import redact
from ..mcp.tools import INVALID_PARAMS, RpcError, app_in_grant, refusal, result
from ..surfaces.core import obj
from . import READ_SCOPE, REQUEST_SCOPE
from .listing import MAX_CURSOR, Order, cursor_of
from .records import asked_version, managed_records, missing, stale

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
            return (request is not None and READ_SCOPE in (p.scopes or ()) and app_in_grant(p, entry.id)
                    and entry.id not in self.service.gw.disabled_apps()
                    and request.app.state.family.app_filter(request, p, entry.id))
        scope = REQUEST_SCOPE if verb == "request" else READ_SCOPE
        return (request is not None and app_in_grant(p, entry.id)
                and (not isinstance(p, JoinedAgent) or p.places is None or bool(p.places))
                and self.service.allows(entry, request, p, scope=scope))

    @staticmethod
    def _place_in_grant(p, row):
        return not isinstance(p, JoinedAgent) or p.places is None or row.place_id in p.places

    def _check_change(self, p, entry, change):
        if not isinstance(p, JoinedAgent) or p.places is None:
            return
        if change.change == "restore":
            # Both the item as it is and what would come back must lie in a place the agent may see.
            if not all(self._place_in_grant(p, row) for row in self.service.records.restorable(entry, p, change)):
                raise missing()
        elif change.change != "create":
            current = self.service.records.current(entry, change.record_id, p)
            if not self._place_in_grant(p, current):
                raise missing()
            # Bind the check to the version that request_change verifies again under the record lock.
            if asked_version(change) != current.version:
                raise stale()
        if change.change in ("create", "update") and not self._place_in_grant(p, change.record):
            raise ApiError(403, "permission_denied", "this place is outside the agent's approved places")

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
                             "order": {"enum": list(get_args(Order)), "description": "Default: the last change first"},
                             "kind": {"enum": entry.kinds},
                             "counts": {"type": "boolean",
                                        "description": "Also give the numbers: all, each kind, tag and place"},
                             "after": {"type": "string", "maxLength": MAX_CURSOR,
                                       "description": "The `after` of the page before, handed back as it is"}}),
                "get": obj({"id": {"type": "string", "format": "uuid"}}, ["id"]),
                "request": {"type": "object", **self.change_type.json_schema()},
            }
            yield {"name": name, "title": f"{verb.title()} {entry.name} records",
                   "description": f"{verb.title()} {entry.name} records" if verb != "request" else
                                  f"Propose a change to {entry.name}; an owner must approve it. `restore` brings back "
                                  "an item you deleted, or makes an earlier version the newest one.",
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
                self._check_change(p, entry, change)
                action, _ = self.service.request_change(entry, p, change, str(uuid4()))
                return result({"action_id": action["id"], "state": action["state"]})
            if verb == "get":
                row = records.current(entry, UUID(args["id"]), p)
                if not self._place_in_grant(p, row):
                    raise missing()
                return result(redact(row.model_dump(mode="json", exclude={"shared_roles", "shared_agents"})),
                              ["title", "body", "tags.*"])
            q = args.get("q", "")
            if not isinstance(q, str) or len(q) > 200:
                raise ValueError
            after, order, kind, counts = (args.get(name, default) for name, default in
                                          (("after", ""), ("order", "changed"), ("kind", None), ("counts", False)))
            if (not isinstance(after, str) or order not in get_args(Order) or kind not in (None, *entry.kinds)
                    or not isinstance(counts, bool)):
                raise ValueError
            matches = (row for row in records.list(entry, p, q, after, order=order, kind=kind) if self._place_in_grant(p, row))
            rows = list(islice(matches, 21))
            items = [row.model_dump(mode="json", exclude={"body", "shared_roles", "shared_agents"}) for row in rows[:20]]
            out = {"items": redact(items), "after": cursor_of(order, rows[19], True) if len(rows) > 20 else None}
            if counts:
                numbers = records.counts(entry, p, lambda row: self._place_in_grant(p, row))
                out["counts"] = redact(numbers.model_dump(mode="json", include={"all", "kinds", "tags", "places"}))
            return result(out, ["items.*.title", "items.*.tags.*", "counts.tags.*.id"])
        except ApiError as exc:
            return refusal(exc.error, exc.message)
        except (ValidationError, AttributeError, ValueError, KeyError, TypeError):
            raise RpcError(INVALID_PARAMS, "invalid record tool arguments") from None
