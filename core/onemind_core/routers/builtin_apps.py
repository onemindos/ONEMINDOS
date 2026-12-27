# SPDX-License-Identifier: Apache-2.0
"""REST entry point for the shared built-in app registry and records."""

from datetime import timedelta
from hashlib import sha256
from itertools import islice
from typing import Annotated
from urllib.parse import urlencode
from uuid import UUID

from fastapi import Depends, FastAPI, Header, Query, Request, Response, status
from pydantic import TypeAdapter

from ..actions import FeatureAction
from ..apimodels import Action
from ..auth import Principal
from ..builtin_apps import READ_SCOPE, REQUEST_SCOPE, BuiltinAppEntry, load_registry
from ..builtin_apps.notes.attachments import NoteAttachment, NoteAttachmentData, NoteUpload, load_attachment, save_attachment
from ..builtin_apps.listing import MAX_CURSOR, Order, RecordCounts, cursor_of
from ..builtin_apps.records import (
    BringBack, BuiltinRecord, ChangeAnswer, CreateRecordRequest, DeleteRecordRequest, LinkID, ManyChanges, RecordChange,
    RecordInput, RecordSettings, RecordUpdate, Records, RestoreRecordRequest, SmallText, UpdateRecordRequest, asked_version,
    atomic_write, managed_records, missing, private_records, stale, validate_record,
)
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..executors import ExecResult
from ..identity import ctx_of
from ..identity.scopes import has_any, register_route_scope
from ..ledger import TERMINAL
from ..mcp.authz import granted

ORDER = 136
BASE = "/v1/builtin-apps"
COLLECTION = BASE + "/{app_id}/records"
ITEM = COLLECTION + "/{record_id}"
REQUEST = BASE + "/{app_id}/record-requests"
COUNTS = BASE + "/{app_id}/record-counts"
MANY = BASE + "/{app_id}/record-changes"
DELETED = BASE + "/{app_id}/deleted-records"
PROPOSAL = REQUEST + "/{action_id}"
NOTE_ATTACHMENTS = BASE + "/notes/records/{record_id}/attachments"
SECURITY = {"security": [{"bearer": [READ_SCOPE]}]}
WRITE_SECURITY = {"security": [{"bearer": ["builtin-records:write"]}]}
RECORD_SCOPE = r"/v1/builtin-apps/[a-z][a-z0-9_]{0,39}/records(/.*)?"
CHANGE = TypeAdapter(RecordChange)
ACTION_TYPE = "builtin_record.change"
IdempotencyKey = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=200)]
Cursor = Annotated[str, Query(max_length=MAX_CURSOR, description="From the Link header of the page before; hand it back as it is")]
ORDERS = "The last change first, the newest made first, or by title from A to Z"
EXPIRY = timedelta(hours=24)
PAGE_HEADERS = {"Link": {"description": 'Next page (rel="next")', "schema": {"type": "string"}}}

register_route_scope("GET,HEAD", r"/v1/builtin-apps", ("apps:read",))
register_route_scope("GET,HEAD", RECORD_SCOPE, (READ_SCOPE,))
register_route_scope("POST,PUT,DELETE", RECORD_SCOPE, ("builtin-records:write",))
register_route_scope("GET,HEAD", r"/v1/builtin-apps/[a-z][a-z0-9_]{0,39}/(record-counts|deleted-records)", (READ_SCOPE,))
register_route_scope("POST,DELETE", r"/v1/builtin-apps/[a-z][a-z0-9_]{0,39}/(record-changes|deleted-records/[^/]+)",
                     ("builtin-records:write",))
register_route_scope("GET,HEAD", r"/v1/builtin-apps/[a-z][a-z0-9_]{0,39}/record-requests/[^/]+", ("actions:approve",))
register_route_scope("POST", r"/v1/builtin-apps/[a-z][a-z0-9_]{0,39}/record-requests",
                     ("actions:request", REQUEST_SCOPE))


class BuiltinApps:
    def __init__(self, app: FastAPI, gw: Gateway):
        self.app = app
        self.gw = gw
        schema = gw.settings.app_schema_path
        self.registry = load_registry(schema.parent if schema else None)
        root = gw.settings.section(RecordSettings).root or gw.settings.audit_path.parent / "storage" / "apps"
        self.records = Records(root, gw)
        self.pending = gw.settings.audit_path.parent / "builtin-record-requests"

    def allows(self, entry: BuiltinAppEntry, request: Request, p: Principal, *, scope: str = READ_SCOPE) -> bool:
        if entry.id in self.gw.disabled_apps():
            return False
        if p.kind == "person":
            return p.role in entry.roles and all(g(request, p, entry.id) for g in self.gw.app_filters)
        if p.kind != "agent" or entry.state != "records":
            return False
        # Market agent catalogue policy covers Market manifests. Built-ins require a named record
        # scope, per-record sharing for reads, and the owning person's family policy.
        ctx = ctx_of(request)
        scopes = ctx.scopes if ctx is not None else granted(p)
        return has_any(scopes, (scope,)) and self.app.state.family.app_filter(request, p, entry.id)

    def entry(self, id: str, request: Request, p: Principal, *, scope: str = READ_SCOPE) -> BuiltinAppEntry:
        entry = self.registry.get(id)
        if entry is None or not self.allows(entry, request, p, scope=scope):
            raise missing()
        if entry.state != "records":
            raise ApiError(409, "stale_precondition", f"{entry.name} does not use this record store", reason="engine_unavailable")
        return entry

    def refuse(self, p: Principal, what: str, message: str) -> ApiError:
        """A 403 that is also written to the audit trail (contract §3: every refusal is audited)."""
        self.gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": what, "reason": "permission_denied"})
        return ApiError(403, "permission_denied", message)

    def person_entry(self, id: str, request: Request, p: Principal, what: str) -> BuiltinAppEntry:
        """What a person does with their own items and no agent ever may, not even as a request."""
        entry = self.entry(id, request, p)
        if p.kind != "person":
            raise self.refuse(p, what, "only a person can do this")
        return entry

    def writable(self, id: str, request: Request, p: Principal) -> BuiltinAppEntry:
        entry = self.entry(id, request, p)
        if p.kind != "person" or p.role == "guest":
            raise self.refuse(p, "edit built-in app records", "this principal cannot edit built-in app records")
        if managed_records(entry):
            raise ApiError(403, "permission_denied", "this app's records are managed by its engine")
        return entry

    def draft_path(self, params):
        return self.pending / f"{params['proposal']}.{params['draft']}"

    def read_draft(self, params):
        try:
            draft = self.draft_path(params).read_text(encoding="utf-8")
        except FileNotFoundError:
            raise ApiError(409, "stale_precondition", "the record proposal is missing") from None
        if sha256(draft.encode()).hexdigest() != params["draft"]:
            raise ApiError(409, "stale_precondition", "the record proposal has changed")
        return CHANGE.validate_json(draft)

    def request_change(self, entry: BuiltinAppEntry, p: Principal, change: RecordChange, key: str) -> tuple[dict, bool]:
        if managed_records(entry):
            raise ApiError(403, "permission_denied", "this app's records are managed by its engine")
        if not p.is_owner and p.kind != "agent":
            raise self.refuse(p, "request built-in app record changes", "an owner or a scoped agent may request record changes")
        draft = change.model_dump_json()
        ref = sha256(draft.encode()).hexdigest()
        nonce = sha256(f"{entry.id}\0{p.kind}\0{p.id}\0{key}".encode()).hexdigest()
        params = {"app_id": entry.id, "change": change.change, "draft": ref, "proposal": nonce}
        if change.change != "create":
            params["record_id"] = str(change.record_id)
        ledger_key = f"builtin-record:{nonce}"
        gw = self.gw
        with self.records.locked(entry):
            existing = gw.actions.repo.get_by_idempotency_key(ledger_key)
            if existing is None:
                if change.change == "restore":
                    self.records.restorable(entry, p, change)
                elif change.change != "create":
                    current = self.records.current(entry, change.record_id, p)
                    if p.is_owner and current.author != p.id:
                        raise missing()
                    if asked_version(change) != current.version:
                        raise stale()
                if change.change in ("create", "update"):
                    validate_record(entry, change.record)
                    if p.kind == "agent" and (change.record.shared_roles or change.record.shared_agents):
                        raise ApiError(403, "permission_denied", "an agent request cannot grant sharing")
                atomic_write(self.draft_path(params), draft)
            try:
                return gw.actions.request_feature(p, ACTION_TYPE, params, idempotency_key=ledger_key,
                                                  expires_at=gw.clock() + EXPIRY, pending_cap=True)
            finally:
                if existing is None and gw.actions.repo.get_by_idempotency_key(ledger_key) is None:
                    self.draft_path(params).unlink(missing_ok=True)

    def _run(self, action, finish) -> None:
        params = action.params
        entry = self.registry.get(params["app_id"])
        approved = self.gw.actions.repo.get(action.id).decided_by
        if entry is None or entry.state != "records" or entry.id in self.gw.disabled_apps() or not approved:
            finish(ExecResult("failed", "the app is unavailable"))
            return
        try:
            change = self.read_draft(params)
            p = Principal(**{k: approved[k] for k in ("id", "kind", "role")})
            asker = action.requested_by
            agent = asker["id"] if asker["kind"] == "agent" else None
            if not p.is_owner or p.role not in entry.roles or (agent is None and p.id != asker["id"]):
                finish(ExecResult("failed", "the record author must approve"))
                return
            row, _ = self.records.change(entry, p, change, action.id, agent_id=agent)
        except ApiError as exc:
            finish(ExecResult("failed", exc.message))
            return
        finish(ExecResult("succeeded", f"Record {row.id} saved"))

    def _release(self, action) -> None:
        saved = self.gw.actions.repo.get(action.id)
        if saved and saved.state in TERMINAL:
            self.draft_path(action.params).unlink(missing_ok=True)

    def action(self) -> FeatureAction:
        return FeatureAction("write", self._run, requesters=frozenset({"agent"}),
                             risk_for=lambda p: "destructive" if p["change"] == "delete" else "write",
                             release=self._release)


def page(request: Request, response: Response, rows, limit: int, key):
    result = list(islice(rows, limit + 1))
    if len(result) > limit:
        query = dict(request.query_params) | {"cursor": key(result[limit - 1]), "limit": limit}
        response.headers["Link"] = f'<{request.url.path}?{urlencode(query)}>; rel="next"'
    return result[:limit]


def register(app: FastAPI, gw: Gateway) -> None:
    svc = BuiltinApps(app, gw)
    app.state.builtin_apps = svc
    gw.actions.register_type(ACTION_TYPE, svc.action())
    principal = Depends(gw.principal)
    errors = error_responses(401, 403, 404, 409, 422, 503)
    paging = {200: {"headers": PAGE_HEADERS}, **errors}

    @app.get(BASE, operation_id="builtinapps.list", tags=["apps"],
             openapi_extra={"security": [{"bearer": ["apps:read"]}]}, response_model=list[BuiltinAppEntry],
             responses=error_responses(401, 403))
    def list_apps(request: Request, p: Principal = principal):
        return [app for app in svc.registry.values() if svc.allows(app, request, p)]

    @app.get(COLLECTION, operation_id="builtinapps.list_records", tags=["apps"], openapi_extra=SECURITY,
             response_model=list[BuiltinRecord], responses=paging)
    def list_records(app_id: str, request: Request, response: Response, p: Principal = principal,
                     q: str = Query("", max_length=200), limit: int = Query(50, ge=1, le=100), cursor: Cursor = "",
                     order: Order = Query("changed", description=ORDERS), kind: SmallText | None = None,
                     shared_with_me: bool = Query(False, description="Only items someone else wrote and shared with the caller"),
                     place_id: LinkID | None = None, tag: SmallText | None = None):
        entry = svc.entry(app_id, request, p)
        if private_records(entry):
            response.headers["Cache-Control"] = "no-store"
        rows = svc.records.list(entry, p, q, cursor, order=order, kind=kind, shared_with_me=shared_with_me,
                                place_id=place_id, tag=tag)
        return page(request, response, rows, limit, lambda r: cursor_of(order, r, p.kind != "person"))

    @app.get(COUNTS, operation_id="builtinapps.record_counts", tags=["apps"], openapi_extra=SECURITY,
             response_model=RecordCounts, responses=errors)
    def record_counts(app_id: str, request: Request, response: Response, p: Principal = principal):
        entry = svc.entry(app_id, request, p)
        if private_records(entry):
            response.headers["Cache-Control"] = "no-store"
        return svc.records.counts(entry, p)

    @app.post(MANY, operation_id="builtinapps.change_records", tags=["apps"], openapi_extra=WRITE_SECURITY,
              response_model=list[ChangeAnswer], responses=errors)
    def change_records(app_id: str, request: Request, body: ManyChanges, p: Principal = principal):
        """Delete, bring back or tag up to 100 items. The answers come in the order of the changes, one for each;
        a change that is refused stops none of the others."""
        return svc.records.change_many(svc.writable(app_id, request, p), p, body.changes)

    @app.get(DELETED, operation_id="builtinapps.list_deleted_records", tags=["apps"], openapi_extra=SECURITY,
             response_model=list[BuiltinRecord], responses=paging)
    def list_deleted(app_id: str, request: Request, response: Response, p: Principal = principal,
                     q: str = Query("", max_length=200), limit: int = Query(50, ge=1, le=100), cursor: Cursor = "",
                     order: Order = Query("changed", description=ORDERS)):
        """The caller's own deleted items, the last deleted first. They stay until the person deletes them for good."""
        entry = svc.person_entry(app_id, request, p, "see deleted items")
        response.headers["Cache-Control"] = "no-store"
        rows = svc.records.list(entry, p, q, cursor, order=order, deleted=True)
        return page(request, response, rows, limit, lambda r: cursor_of(order, r, p.kind != "person"))

    @app.delete(DELETED + "/{record_id}", operation_id="builtinapps.purge_record", tags=["apps"],
                openapi_extra=WRITE_SECURITY, status_code=204, responses=errors)
    def purge_record(app_id: str, record_id: UUID, request: Request, version: Annotated[int, Query(ge=1)],
                     p: Principal = principal):
        """Delete one of the caller's own deleted items for good, with its history and its files. The box cannot bring
        it back afterwards; a backup made before keeps its copy."""
        svc.records.purge(svc.writable(app_id, request, p), p, record_id, version)

    @app.post(COLLECTION, operation_id="builtinapps.create_record", tags=["apps"], openapi_extra=WRITE_SECURITY, response_model=BuiltinRecord,
              status_code=201, responses={200: {"model": BuiltinRecord}, **errors})
    def create_record(app_id: str, request: Request, response: Response, body: RecordInput,
                      idempotency_key: IdempotencyKey, p: Principal = principal):
        row, created = svc.records.change(svc.writable(app_id, request, p), p,
                                          CreateRecordRequest(change="create", record=body), idempotency_key)
        if not created:
            response.status_code = status.HTTP_200_OK
        return row

    @app.get(ITEM, operation_id="builtinapps.get_record", tags=["apps"], openapi_extra=SECURITY, response_model=BuiltinRecord, responses=errors)
    def get_record(app_id: str, record_id: UUID, request: Request, response: Response, p: Principal = principal):
        entry = svc.entry(app_id, request, p)
        if private_records(entry):
            response.headers["Cache-Control"] = "no-store"
        return svc.records.current(entry, record_id, p)

    @app.put(ITEM, operation_id="builtinapps.update_record", tags=["apps"], openapi_extra=WRITE_SECURITY, response_model=BuiltinRecord, responses=errors)
    def update_record(app_id: str, record_id: UUID, request: Request, body: RecordUpdate, p: Principal = principal):
        return svc.records.change(svc.writable(app_id, request, p), p,
                                  UpdateRecordRequest(change="update", record_id=record_id, record=body))[0]

    @app.delete(ITEM, operation_id="builtinapps.delete_record", tags=["apps"], openapi_extra=WRITE_SECURITY, status_code=204, responses=errors)
    def delete_record(app_id: str, record_id: UUID, request: Request, version: Annotated[int, Query(ge=1)],
                      p: Principal = principal):
        svc.records.change(svc.writable(app_id, request, p), p,
                           DeleteRecordRequest(change="delete", record_id=record_id, version=version))

    @app.post(ITEM + "/restore", operation_id="builtinapps.restore_record", tags=["apps"], openapi_extra=WRITE_SECURITY,
              response_model=BuiltinRecord, responses=errors)
    def restore_record(app_id: str, record_id: UUID, request: Request, body: BringBack, p: Principal = principal):
        """Bring a deleted item back, or make an earlier version of an item its newest one."""
        change = RestoreRecordRequest(change="restore", record_id=record_id, **body.model_dump())
        return svc.records.change(svc.writable(app_id, request, p), p, change)[0]

    @app.get(ITEM + "/history", operation_id="builtinapps.record_history", tags=["apps"], openapi_extra=SECURITY,
             response_model=list[BuiltinRecord], responses=paging)
    def history(app_id: str, record_id: UUID, request: Request, response: Response, p: Principal = principal,
                limit: int = Query(50, ge=1, le=100), cursor: int = Query(0, ge=0)):
        entry = svc.entry(app_id, request, p)
        if private_records(entry):
            response.headers["Cache-Control"] = "no-store"
        rows = svc.records.history(entry, record_id, p)
        return page(request, response, (r for r in rows if r.version > cursor), limit, lambda r: r.version)

    @app.get(NOTE_ATTACHMENTS, operation_id="notes.list_attachments", tags=["apps"], openapi_extra=SECURITY,
             response_model=list[NoteAttachment], responses=errors)
    def note_attachments(record_id: UUID, request: Request, p: Principal = principal):
        entry = svc.entry("notes", request, p)
        svc.records.current(entry, record_id, p)
        folder = svc.records.app_dir(entry) / "attachments" / str(record_id)
        return [load_attachment(path).metadata() for path in sorted(folder.glob("*.json"))]

    @app.get(NOTE_ATTACHMENTS + "/{attachment_id}", operation_id="notes.get_attachment", tags=["apps"],
             openapi_extra=SECURITY, response_model=NoteAttachmentData, responses=errors)
    def note_attachment(record_id: UUID, attachment_id: UUID, request: Request, response: Response, p: Principal = principal):
        entry = svc.entry("notes", request, p)
        svc.records.current(entry, record_id, p)
        response.headers["Cache-Control"] = "no-store"
        return load_attachment(svc.records.app_dir(entry) / "attachments" / str(record_id) / f"{attachment_id}.json")

    @app.post(NOTE_ATTACHMENTS, operation_id="notes.add_attachment", tags=["apps"], openapi_extra=WRITE_SECURITY,
              status_code=201, response_model=NoteAttachment, responses={200: {"model": NoteAttachment}, **errors})
    def add_note_attachment(record_id: UUID, request: Request, response: Response, body: NoteUpload,
                            idempotency_key: IdempotencyKey, p: Principal = principal):
        entry = svc.entry("notes", request, p)
        with svc.records.locked(entry):
            row = svc.records.current(entry, record_id, p)
            if p.kind != "person" or p.role == "guest" or row.author != p.id:
                raise missing()
            folder = svc.records.app_dir(entry) / "attachments" / str(record_id)
            attachment, created = save_attachment(folder, record_id, idempotency_key, body)
            if created:
                gw.events.publish_event(entry.id, "attachment_added", {"record_id": str(record_id), "attachment_id": str(attachment.id)},
                                        principal=p.as_dict(), resource={"kind": "record", "id": str(record_id)})
            else:
                response.status_code = status.HTTP_200_OK
            return attachment

    @app.post(REQUEST, operation_id="builtinapps.request_record_change", tags=["apps"],
              openapi_extra={"security": [{"bearer": ["actions:request"]}, {"bearer": [REQUEST_SCOPE]}]}, response_model=Action,
              status_code=201, responses={200: {"model": Action}, **errors})
    def request_change(app_id: str, request: Request, response: Response, body: RecordChange,
                       idempotency_key: IdempotencyKey, p: Principal = principal):
        row, created = svc.request_change(svc.entry(app_id, request, p, scope=REQUEST_SCOPE),
                                          p, body, idempotency_key)
        if not created:
            response.status_code = status.HTTP_200_OK
        return row

    @app.get(PROPOSAL, operation_id="builtinapps.get_record_request", tags=["apps"],
             openapi_extra={"security": [{"bearer": ["actions:approve"]}]},
             response_model=RecordChange, responses=errors)
    def get_record_request(app_id: str, action_id: str, request: Request, p: Principal = principal):
        if not p.is_owner:
            raise svc.refuse(p, "read a record proposal", "only an owner may read the record proposal")
        svc.entry(app_id, request, p)
        action = gw.actions.get(action_id)
        if action["type"] != ACTION_TYPE or action["params"]["app_id"] != app_id:
            raise missing()
        return svc.read_draft(action["params"])
