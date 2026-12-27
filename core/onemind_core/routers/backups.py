# SPDX-License-Identifier: Apache-2.0
"""Contract §12.12: backups and restores (CORE-BACKUP-8, DEV-API-11).

Reads (status, runs, snapshots, verifications, restores) are open to owners, adults and agents
(`backups:read`); browsing a snapshot's files is owner-only and every read is audited. Every change
is an action: `backup.run` and `backup.verify` (owners and agents may request), `backup.restore`,
`backup.destination.add|remove` and `backup.kit.issue` (owners only). Agents never approve. An
owner may add `"approve": true` to approve their own request in the same call (the owner shortcut
of §12.1); a restore still lands in Approvals first unless the owner does that on purpose.
"""

from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime, timedelta
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, Header, Path, Query, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator

from ..apimodels import Action
from ..auth import Principal
from ..backups.copies import SovereignCopies
from ..backups.jobs import AgentError
from ..backups.service import BackupService, Unavailable
from ..backups.settings import BackupsSettings
from ..boxbundle.sovereign import KEY
from ..catalog import APP_ID_RE
from ..context import Gateway
from ..errors import ApiError, error_response, error_responses as _error_responses
from ..identity.scopes import register_route_scope
from ..identity.service import ctx_of
from ..jsonbody import JsonBody
from ..ledger import same_requester, utc

# What a scoped token needs for the content tier (BAK-03): reading the sizes is a backups read;
# switching the tier is owner-only, and `backups:admin` is a scope only the owner role holds.
register_route_scope("GET,HEAD", r"/v1/backups/content", ("backups:read",))
register_route_scope("GET,HEAD", r"/v1/backups/apps/[^/]+", ("backups:read",))  # one app's backup card
register_route_scope("POST", r"/v1/backups/content", ("backups:admin",))
register_route_scope("POST", r"/v1/backups/kit/(request|[^/]+/claim)", ("backups:admin",))
register_route_scope("POST", r"/v1/backups/copies", ("*",))
register_route_scope("POST", r"/v1/backups/kit/attach", ("*",))  # the printed owner key: owner credentials only


def error_responses(*statuses: int) -> dict[int, dict]:
    """The shared error entries plus 503: any backup route may answer it (feature off, agent down)."""
    return _error_responses(*statuses, 503)

SNAP_RE = r"^[0-9a-f]{8,64}$"
DEST_RE = r"^dst_[0-9a-f]{16}$"
USB_UUID_RE = re.compile(r"^[A-Za-z0-9-]{1,64}$")
USER_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


IdemHeader = Annotated[str | None, Header(alias="Idempotency-Key", min_length=1, max_length=200)]


class _Request(JsonBody):
    model_config = ConfigDict(extra="forbid")
    reason: str | None = Field(default=None, max_length=500)
    expires_at: AwareDatetime | None = None
    approve: bool = False


class AppBackupCard(BaseModel):
    """Market 3.0 task 10: where one app is backed up from, and what that machine last reported."""
    model_config = ConfigDict(extra="forbid")
    app_id: str
    where: Literal["hub", "machine"]
    node_id: str | None = Field(description="the worker machine whose disk holds the app's data; null on the hub")
    hostname: str | None
    machine: str | None = Field(description="that machine's presence: online | offline | unknown; null on the hub")
    registered_at: AwareDatetime | None
    last_job_sent_at: AwareDatetime | None = Field(description="when the gateway last asked the machine to back the app up")
    last_run_at: str | None = Field(description="the machine's own last backup run, from its heartbeat")
    last_result: str | None = Field(description="succeeded | partial | failed | none, as the machine reports it")
    state: Literal["hub", "ok", "partial", "failing", "none", "no_agent", "unreachable"]
    reason: str | None


class AppScope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    app_id: str = Field(min_length=1, max_length=59, pattern=APP_ID_RE.pattern)


# An absolute path of non-empty segments, none of them "." or "..", with optional trailing slashes. This is
# exactly what _plain accepts, so the published schema describes every path the server takes (and no other).
PATH_RE = r"^(?:/(?:[^/.][^/]*|\.[^/.][^/]*|\.\.[^/]+))+/*$"


class PathScope(AppScope):
    path: str = Field(min_length=1, max_length=4096, pattern=PATH_RE)

    @field_validator("path")
    @classmethod
    def _plain(cls, v: str) -> str:
        # The approval card shows this path; the agent cleans it. Refuse anything they would read
        # differently (`..`, `.`, `//`), so the owner approves exactly what is restored.
        parts = v.rstrip("/").split("/")[1:]
        if not parts or any(s in ("", ".", "..") for s in parts):
            raise ValueError("path must be an absolute path without '.', '..' or empty segments")
        return v


class RunBody(_Request):
    scope: Literal["box"] | AppScope = "box"
    destination_id: str | None = Field(default=None, pattern=DEST_RE)


class VerifyBody(_Request):
    mode: Literal["scratch_restore", "check"] = "scratch_restore"
    latest: bool = True
    units: list[str] | None = Field(default=None, max_length=100)


class RestoreBody(_Request):
    snapshot_id: str = Field(pattern=SNAP_RE)
    scope: Literal["box"] | PathScope | AppScope
    mode: Literal["portable", "exact"] = "portable"
    # new_folder (design 25b): a copy into a new folder of the requester's Files; nothing is overwritten (T1).
    target: Literal["in_place", "new_namespace", "new_folder"] = "in_place"


class DestinationBody(_Request):
    kind: Literal["usb", "box", "rest", "s3"]
    label: str = Field(min_length=1, max_length=80)
    primary: bool = False
    config: dict[str, str | bool]
    # Write-only: kept in memory until the owner approves, then written to the agent's 0600 files.
    # `sealed` (encrypted to GET /v1/secrets/public-key) replaces this once the secrets store lands.
    credentials: dict[str, str] | None = None


class BackupDestination(BaseModel):
    id: str
    kind: str
    label: str
    primary: bool
    append_only: bool
    config: dict[str, Any]
    action_id: str | None
    created_at: str | None


class BackupDestinationStatus(BackupDestination):
    status: Literal["none", "succeeded", "partial", "failed", "refused", "unavailable"]
    last_success_at: str | None


class BackupStatus(BaseModel):
    # The remaining existing status fields keep their existing dynamic shape.
    model_config = ConfigDict(extra="allow")
    destinations: list[BackupDestinationStatus]


class ContentBody(_Request):
    """Switch an app's content tier (BAK-03). Switching it on needs the size the owner was shown."""
    app_id: str = Field(min_length=1, max_length=59, pattern=APP_ID_RE.pattern)
    enabled: bool
    seen_size_bytes: int | None = Field(default=None, ge=0)


class KitIssueBody(JsonBody):
    model_config = ConfigDict(extra="forbid")
    approve: bool = Field(default=True, description="Set to false to file a request for separate approval; "
                          "the approving owner session then claims the page with POST /v1/backups/kit/{id}/claim.")


class KitConfirmBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answers: dict[str, str] = Field(max_length=4)
    fingerprint: str | None = Field(default=None, pattern=r"^[0-9a-f]{16}$")


class KitAttachBody(BaseModel):
    """The printed owner key, typed back: 13 groups of 4 letters and the check group. Held in memory only."""
    model_config = ConfigDict(extra="forbid")
    groups: list[Annotated[str, Field(min_length=4, max_length=4, pattern=r"^[A-Za-z2-7]{4}$")]] = Field(
        min_length=13, max_length=13, json_schema_extra={"writeOnly": True})
    check: str = Field(min_length=4, max_length=4, pattern=r"^[A-Za-z2-7]{4}$", json_schema_extra={"writeOnly": True})


class DiskKeyKit(BaseModel):
    fingerprint: str
    issued_at: str


class KitState(BaseModel):
    state: Literal["missing", "issued", "confirmed"]
    issued_at: str | None
    confirmed_at: str | None
    fingerprint: str | None
    positions: list[int]
    disk_key_included: bool
    uncovered_destinations: list[str]
    disk_key_kit: DiskKeyKit | None


class KitAttached(BaseModel):
    action: Action | None
    kit: KitState


class OneTimeKit(BaseModel):
    """The printable page and key material. Keep offline."""

    owner_key: str
    groups: list[str]
    check: str
    qr_payload: str
    text: str
    disk_recovery_key: str | None = Field(default=None,
        description="Present only while the disk key is available for printing.")


class IssuedKit(BaseModel):
    action: Action
    kit: KitState
    one_time: OneTimeKit


class SovereignCopyBody(JsonBody):
    model_config = ConfigDict(extra="forbid")
    destination_id: str = Field(pattern=DEST_RE)
    recovery_key: str = Field(pattern=KEY, json_schema_extra={"writeOnly": True})
    reason: str | None = Field(default=None, max_length=500)


def _https_origin(value: str | bool) -> bool:
    # Match the whole authority before parsing the port or IPv6 literal.
    if not isinstance(value, str) or not re.fullmatch(
        r"https://(?:[A-Za-z0-9.-]+|\[[A-Fa-f0-9:.]+\])(?::[0-9]{1,5})?/?", value
    ):
        return False
    try:
        origin = urlsplit(value)
        port = origin.port
    except ValueError:
        return False
    host = origin.hostname
    if not host or port == 0:
        return False
    if ":" in host:
        return True  # urlsplit validated the IPv6 literal
    return len(host) <= 253 and all(
        re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
        for label in host.removesuffix(".").split(".")
    )


def _check_destination(b: DestinationBody) -> dict:
    c, creds = dict(b.config), b.credentials or {}
    sovereign = c.get("sovereign", False)
    if not isinstance(sovereign, bool) or (sovereign and b.kind not in ("usb", "s3")):
        raise ApiError(422, "conflict", "sovereign copies require a mounted destination or S3")
    problem = None
    if b.kind == "usb":
        if not USB_UUID_RE.match(str(c.get("usb_uuid", ""))):
            problem = "config.usb_uuid must be the disk's filesystem UUID"
        c = {"usb_uuid": c.get("usb_uuid")}
    elif b.kind in ("box", "rest"):
        if not str(c.get("url", "")).startswith("https://") or not USER_RE.match(str(c.get("user", ""))):
            problem = "config.url must be https:// and config.user a plain name"
        elif not creds.get("password"):
            problem = "credentials.password is required"
        c = {"url": c.get("url"), "user": c.get("user"), "append_only": bool(c.get("append_only", b.kind == "box"))}
    else:
        if sovereign and not _https_origin(c.get("endpoint", "")):
            problem = "config.endpoint must be an HTTPS origin (host with optional port and trailing slash)"
        elif not str(c.get("endpoint", "")).startswith("https://") or not c.get("bucket"):
            problem = "config.endpoint must be https:// and config.bucket is required"
        elif not creds.get("access_key") or not creds.get("secret_key"):
            problem = "credentials.access_key and credentials.secret_key are required"
        c = {k: c[k] for k in ("endpoint", "bucket", "prefix", "region") if c.get(k)}
    if set(creds) - {"password", "ca", "access_key", "secret_key"}:
        problem = "credentials may hold password, ca, access_key and secret_key only"
    if problem:
        raise ApiError(422, "conflict", problem)
    if sovereign:
        c["sovereign"] = True
    return c


# Route order in the app and in /openapi.json (routers/__init__.py).
ORDER = 200


def register(app: FastAPI, gw: Gateway) -> None:
    settings = gw.settings.section(BackupsSettings)
    svc = BackupService(gw, settings, pg=getattr(app.state, "databases", None))
    app.state.backups = svc
    # The storage router registers later (ORDER 310), so the disk-key source looks the service up when asked (D-028).
    svc.disk_key_source = lambda: getattr(app.state, "storage").peek_recovery_key_for_kit() \
        if getattr(app.state, "storage", None) else None
    svc.disk_key_forget = lambda: getattr(app.state, "storage").forget_recovery_key_for_kit() \
        if getattr(app.state, "storage", None) else None
    copies = app.state.sovereign_copies = SovereignCopies(svc)
    svc.builtins = getattr(app.state, "builtins", None)  # registered earlier (ORDER 135): the backup set, #616
    gw.on_startup(svc.startup)
    gw.on_shutdown(svc.shutdown)
    principal = gw.principal

    def observe_kit_approval(request: Request, p: Principal, action: dict) -> None:
        if p.is_owner and action["type"] == "backup.kit.issue" and action["state"] == "succeeded":
            ctx = ctx_of(request)
            if ctx and ctx.session:
                svc.bind_kit_approval(action["id"], ctx.session.id)

    gw.approval_observers.append(observe_kit_approval)

    @app.exception_handler(Unavailable)
    async def _unavailable(_: Request, exc: Unavailable):
        return JSONResponse(status_code=503, headers={"Retry-After": "30"},
                            content={"error": "unavailable", "message": exc.message, "reason": exc.reason, "retry_after_s": 30})

    @app.exception_handler(AgentError)
    async def _agent_error(_: Request, exc: AgentError):
        # The agent answered but refused or failed a read (no destination yet, a key mismatch):
        # a dependency problem (§12.2 `unavailable`), not a gateway crash.
        reason = "agent_refused" if exc.reason.startswith("refused") else "agent_failed"
        return JSONResponse(status_code=503, headers={"Retry-After": "30"},
                            content={"error": "unavailable", "message": str(exc)[:500], "reason": reason, "retry_after_s": 30})

    def deny(p: Principal, what: str) -> ApiError:
        gw.audit.append("authz.denied", p.as_dict(), None, {"attempted": what, "reason": "permission_denied"})
        return ApiError(403, "permission_denied", f"{p.kind}/{p.role} may not {what}")

    def reader(p: Principal = Depends(principal)) -> Principal:
        if not (p.is_owner or p.role in ("adult", "agent")):
            raise deny(p, "read backups")
        return p

    def owner(p: Principal = Depends(principal)) -> Principal:
        if not p.is_owner:
            raise deny(p, "do this (owner only)")
        return p

    def window(body: _Request) -> datetime:
        now = gw.clock()
        exp = utc(body.expires_at) if body.expires_at else now + timedelta(hours=24)
        if exp > now + timedelta(days=7):
            raise ApiError(422, "conflict", "expires_at may be at most 7 days ahead", reason="expiry_too_far")
        return exp

    def shortcut(p: Principal, body: _Request) -> None:
        """§12.1: `"approve": true` from anyone but an owner is refused before anything is filed."""
        if body.approve and not p.is_owner:
            raise deny(p, "approve (owner shortcut)")

    def approve_as_owner(p: Principal, action_id: str, request: Request) -> dict:
        """The owner shortcut passes the same gates as POST /v1/actions/{id}/approve (D-034 verification levels,
        destructive storage guard). The shortcut carries no proof, so once the box has a household account it is
        refused (401 step_up_required) unless the session itself meets the level, and the action stays
        awaiting_approval for the normal approve route. Before any account exists, the install owner token may
        use it (#1124)."""
        for guard in gw.approval_guards:
            guard(p, action_id, {}, request)
        return gw.actions.approve(p, action_id)

    def filed(p: Principal, body: _Request, action: dict, created: bool, request: Request,
              extra: dict | None = None) -> JSONResponse:
        if body.approve and created:
            shortcut(p, body)
            action = approve_as_owner(p, action["id"], request)
        headers = {"Location": f"/v1/actions/{action['id']}"}
        if not created:
            headers["OneMind-Idempotent-Replay"] = "true"
        return JSONResponse(status_code=202, content={**action, **(extra or {})}, headers=headers)

    def key(header: str | None) -> str:
        return header or "auto:" + secrets.token_hex(16)

    tags = ["backups"]

    @app.post("/v1/backups/copies", operation_id="backups.copies.request", tags=tags, status_code=202,
              openapi_extra={"security": [{"bearer": ["*"]}]}, responses=error_responses(401, 403, 404, 409, 422))
    def request_copy(body: SovereignCopyBody, p: Principal = Depends(owner), idem: IdemHeader = None):
        """File an owner approval for a sovereign copy of the destination's latest whole-box backup."""
        action, created = copies.request(p, body.destination_id, body.recovery_key, key(idem), body.reason)
        headers = {"Location": f"/v1/actions/{action['id']}", "Cache-Control": "no-store"}
        if not created:
            headers["OneMind-Idempotent-Replay"] = "true"
        return JSONResponse(status_code=202, content=action, headers=headers)

    @app.get("/v1/backups/status", operation_id="backups.status", tags=tags,
             response_model=BackupStatus, responses=error_responses(401, 403))
    def status(_: Principal = Depends(reader)):
        return svc.status()

    @app.get("/v1/backups/apps/{app_id}", operation_id="backups.apps.get", tags=tags,
             response_model=AppBackupCard, responses=error_responses(401, 403, 404),
             openapi_extra={"security": [{"bearer": ["backups:read"]}]})
    def app_backup(app_id: str = Path(pattern=APP_ID_RE.pattern), _: Principal = Depends(reader)):
        """The app's backup card: from the hub, or from the worker machine it runs on (its own last report)."""
        if app_id not in gw.catalog.load():
            raise ApiError(404, "not_found", f"{app_id} is not in the catalogue")
        return svc.nodes.card(app_id)

    @app.get("/v1/backups/destinations", operation_id="backups.destinations.list", tags=tags,
             response_model=list[BackupDestination], responses=error_responses(401, 403))
    def destinations(p: Principal = Depends(principal)):
        if not (p.is_owner or p.role == "adult"):
            raise deny(p, "list backup destinations")
        return svc.destinations()

    @app.post("/v1/backups/destinations", operation_id="backups.destinations.add", tags=tags, status_code=202, responses=error_responses(401, 403, 409, 422))
    def add_destination(request: Request, body: DestinationBody, p: Principal = Depends(owner),
                        idem: IdemHeader = None):
        b = body.model_dump()
        b["config"] = _check_destination(body)
        action, created = svc.request_destination(p, b, idempotency_key=key(idem), expires_at=window(body), reason=body.reason)
        return filed(p, body, action, created, request)

    @app.delete("/v1/backups/destinations/{dest_id}", operation_id="backups.destinations.remove", tags=tags, status_code=202, responses=error_responses(401, 403, 404))
    def remove_destination(request: Request, dest_id: str, p: Principal = Depends(owner),
                           idem: IdemHeader = None):
        if not any(d.id == dest_id for d in svc.repo.destinations()):
            raise ApiError(404, "not_found", "no such destination")
        body = _Request()
        action, created = gw.actions.request_feature(p, "backup.destination.remove", {"destination_id": dest_id},
                                                     idempotency_key=key(idem), expires_at=window(body))
        return filed(p, body, action, created, request)

    @app.post("/v1/backups/runs", operation_id="backups.runs.request", tags=tags, status_code=202, responses=error_responses(401, 403, 409, 422))
    def request_run(request: Request, body: RunBody, p: Principal = Depends(principal),
                    idem: IdemHeader = None):
        shortcut(p, body)
        if not svc.enabled:
            raise Unavailable("backups are not switched on (ONEMIND_BACKUPS_ENABLED=1)", "backups_disabled")
        scope = body.scope if body.scope == "box" else body.scope.model_dump()
        params = {"scope": scope, **({"destination_id": body.destination_id} if body.destination_id else {})}
        action, created = gw.actions.request_feature(p, "backup.run", params, idempotency_key=key(idem),
                                                     expires_at=window(body), reason=body.reason)
        return filed(p, body, action, created, request)

    @app.get("/v1/backups/runs", operation_id="backups.runs.list", tags=tags, responses=error_responses(401, 403))
    def runs(_: Principal = Depends(reader)):
        return svc.runs()

    @app.get("/v1/backups/runs/{run_id}", operation_id="backups.runs.get", tags=tags, responses=error_responses(401, 403, 404))
    def run(run_id: str, _: Principal = Depends(reader)):
        return svc.run(run_id)

    @app.get("/v1/backups/snapshots", operation_id="backups.snapshots.list", tags=tags, responses={**error_responses(401, 403), 200: {"headers": {"OneMind-Reason": {
                 "description": "Set to 'no backup destination yet' when the list is empty because no destination exists.",
                 "schema": {"type": "string"}}}}})
    def snapshots(response: Response, app_id: str | None = Query(default=None, pattern=APP_ID_RE.pattern),
                  unit: str | None = Query(default=None, max_length=128), _: Principal = Depends(reader)):
        """An empty list when there is nothing to restore. With no backup destination yet the list is empty
        and `OneMind-Reason` says why; this is not an error."""
        out, reason = svc.snapshot_listing(app_id=app_id, unit=unit)
        if reason is not None:
            response.headers["OneMind-Reason"] = reason
        return out

    @app.get("/v1/backups/snapshots/{snapshot_id}", operation_id="backups.snapshots.get", tags=tags, responses=error_responses(401, 403, 404))
    def snapshot(snapshot_id: str, _: Principal = Depends(reader)):
        return svc.snapshot(snapshot_id)

    @app.get("/v1/backups/snapshots/{snapshot_id}/tree", operation_id="backups.snapshots.tree", tags=tags, responses=error_responses(401, 403, 404))
    def tree(snapshot_id: str, path: str = Query(default="/", max_length=4096), p: Principal = Depends(owner)):
        gw.audit.append("backup.browse", p.as_dict(), None, {"snapshot_id": snapshot_id, "path": path})
        return svc.tree(snapshot_id, path)

    @app.get("/v1/backups/snapshots/{snapshot_id}/file", operation_id="backups.snapshots.file", tags=tags, responses=error_responses(401, 403, 404))
    def file(snapshot_id: str, path: str = Query(min_length=2, max_length=4096), p: Principal = Depends(owner)):
        gw.audit.append("backup.download", p.as_dict(), None, {"snapshot_id": snapshot_id, "path": path})
        body, headers = svc.file(snapshot_id, path)
        name = re.sub(r'[^A-Za-z0-9._ -]', "_", headers["name"])[:200] or "file"
        return StreamingResponse(body, media_type="application/octet-stream", headers={
            "Content-Length": headers["Content-Length"], "Content-Disposition": f'attachment; filename="{name}"'})

    @app.post("/v1/backups/verify", operation_id="backups.verify", tags=tags, status_code=202, responses=error_responses(401, 403, 409, 422))
    def verify(request: Request, body: VerifyBody, p: Principal = Depends(principal),
               idem: IdemHeader = None):
        shortcut(p, body)
        if not svc.enabled:
            raise Unavailable("backups are not switched on (ONEMIND_BACKUPS_ENABLED=1)", "backups_disabled")
        params = {"mode": body.mode, "latest": body.latest, **({"units": body.units} if body.units else {})}
        action, created = gw.actions.request_feature(p, "backup.verify", params, idempotency_key=key(idem),
                                                     expires_at=window(body), reason=body.reason)
        return filed(p, body, action, created, request)

    @app.get("/v1/backups/content", operation_id="backups.content.list", tags=tags, responses=error_responses(401, 403))
    def content(_: Principal = Depends(reader)):
        """Apps with large re-downloadable content (spec.backup.content): whether the optional content
        tier is on, and what it weighs now, so the size is shown before anyone switches it on."""
        if not svc.enabled:
            raise Unavailable("backups are not switched on (ONEMIND_BACKUPS_ENABLED=1)", "backups_disabled")
        return svc.content()

    @app.post("/v1/backups/content", operation_id="backups.content.set", tags=tags, status_code=202,
              responses=error_responses(401, 403, 404, 409, 422))
    def set_content(request: Request, body: ContentBody, p: Principal = Depends(owner), idem: IdemHeader = None):
        if not svc.enabled:
            raise Unavailable("backups are not switched on (ONEMIND_BACKUPS_ENABLED=1)", "backups_disabled")
        action, created = svc.request_content(p, body.model_dump(), idempotency_key=key(idem),
                                              expires_at=window(body), reason=body.reason)
        return filed(p, body, action, created, request)

    @app.get("/v1/backups/verifications", operation_id="backups.verifications.list", tags=tags, responses=error_responses(401, 403))
    def verifications(_: Principal = Depends(reader)):
        return svc.verifications()

    @app.post("/v1/restores", operation_id="restores.request", tags=["restores"], status_code=202, responses=error_responses(401, 403, 404, 409, 422))
    def request_restore(request: Request, body: RestoreBody, p: Principal = Depends(principal),
                        idem: IdemHeader = None):
        if not p.is_owner:  # agents need the explicit grant actions:request:backup.restore (not in v0)
            raise deny(p, "request backup.restore")
        if body.scope == "box":
            raise ApiError(409, "stale_precondition",
                           "a whole-box restore runs at onboarding on a fresh box (onemind init --restore), not on a running one")
        if body.target == "new_folder" and body.mode == "portable":
            b = {"snapshot_id": body.snapshot_id, "scope": body.scope.model_dump()}
            action, created = svc.request_restore_copy(p, b, idempotency_key=key(idem), expires_at=window(body),
                                                       reason=body.reason)
            restore = next((r for r in svc.restores() if r["action_id"] == action["id"]), None)
            return filed(p, body, action, created, request, {"restore": restore})
        if body.target != "in_place" or body.mode != "portable":
            raise ApiError(409, "stale_precondition", "v0 restores in place or into a new folder, portable mode only")
        b = {"snapshot_id": body.snapshot_id, "scope": body.scope.model_dump(), "mode": body.mode, "target": body.target}
        action, created = svc.request_restore(p, b, idempotency_key=key(idem), expires_at=window(body), reason=body.reason)
        restore = next((r for r in svc.restores() if r["action_id"] == action["id"]), None)
        return filed(p, body, action, created, request, {"restore": restore})

    @app.get("/v1/restores", operation_id="restores.list", tags=["restores"], responses=error_responses(401, 403))
    def restores(_: Principal = Depends(reader)):
        return svc.restores()

    @app.get("/v1/restores/{restore_id}", operation_id="restores.get", tags=["restores"], responses=error_responses(401, 403, 404))
    def restore(restore_id: str, _: Principal = Depends(reader)):
        return svc.restore(restore_id)

    @app.get("/v1/backups/kit", operation_id="backups.kit.get", tags=tags, response_model=KitState,
             responses=error_responses(401, 403))
    def kit(_: Principal = Depends(owner)):
        return svc.kit_state()

    # The emergency kit hand-over (founder decision 2026-11-28, option A): one flow. The one-time page goes either
    # to the owner request that filed and approved the kit in the same call (the shortcut), or, after a separate
    # approval, only to the signed-in owner session that approved it (POST /v1/backups/kit/{id}/claim). There is
    # no token-only fetch: no delivery token, and repeating a filed request never returns the page.
    def file_kit(p: Principal, idem: str | None) -> tuple[dict, bool]:
        if not svc.enabled and svc.repo.destinations():  # with no destination the kit needs no agent (D-028)
            raise Unavailable("backups are not switched on (ONEMIND_BACKUPS_ENABLED=1)", "backups_disabled")
        request_key = key(idem)
        # The action service enforces that a replay belongs to the same requester.
        action, created = gw.actions.request_feature(p, "backup.kit.issue", {}, idempotency_key=request_key,
                                                     expires_at=gw.clock() + timedelta(minutes=10))
        if action["type"] != "backup.kit.issue" or action["params"] != {} or not same_requester(action["requested_by"], p):
            raise ApiError(409, "conflict", "idempotency_key was already used for a different request")
        return action, created

    def deliver_kit(action: dict, session_id: str | None, status_code: int) -> JSONResponse:
        issued = svc.take_one_time(action["id"], session_id)
        if issued is None:
            raise ApiError(409, "stale_precondition", "this kit page is no longer available; request a new kit",
                           reason="kit_unavailable")
        kit, one_time = issued
        return JSONResponse(status_code=status_code, headers={"Cache-Control": "no-store"},
                            content={"action": action, "kit": kit, "one_time": one_time})

    @app.post("/v1/backups/kit", operation_id="backups.kit.issue", tags=tags, status_code=201,
              response_model=IssuedKit, responses={
                  201: {"description": "Page delivered once",
                        "headers": {"Cache-Control": {"schema": {"type": "string", "const": "no-store"}}}},
                  202: {"model": Action, "description": "Request awaiting the owner's approval"},
                  **error_responses(401, 403, 409, 422),
              })
    def issue_kit(request: Request, body: KitIssueBody | None = None, p: Principal = Depends(owner),
                  idem: IdemHeader = None):
        """File and approve an issuance on a box without step-up; the page is in this response only.

        With approve=false the request is filed for separate approval (202), the same as POST
        /v1/backups/kit/request. After POST /v1/actions/{id}/approve, only the signed-in owner session that
        approved it can collect the page, once, with POST /v1/backups/kit/{id}/claim. Repeating this request
        never returns the page. If delivery fails, file a new issuance.
        """
        body = body or KitIssueBody()
        action, created = file_kit(p, idem)
        if not created:
            if action["state"] == "awaiting_approval":  # a replay of a filed request: still pending, no page
                return filed(p, _Request(), action, False, request)
            raise ApiError(409, "conflict", "this kit was already issued; it is never shown twice")
        if not body.approve:
            return filed(p, _Request(), action, created, request)
        action = approve_as_owner(p, action["id"], request)
        if action["state"] != "succeeded":
            raise ApiError(409, "stale_precondition", (action.get("result") or {}).get("message") or "the kit was not issued")
        return deliver_kit(action, None, 201)

    @app.post("/v1/backups/kit/request", operation_id="backups.kit.request", tags=tags, status_code=202,
              response_model=Action, responses=error_responses(401, 403, 409),
              openapi_extra={"security": [{"bearer": ["backups:admin"]}]})
    def request_kit(request: Request, p: Principal = Depends(owner), idem: IdemHeader = None):
        """File the kit issue for normal approval, or resume a kit already approved by this session."""
        ctx = ctx_of(request)
        if idem is None and ctx and ctx.session and (action_id := svc.claimable_kit(ctx.session.id)):
            action = gw.actions.get(action_id)
            if action["state"] == "succeeded" and action["decided_by"]["id"] == p.id:
                return filed(p, _Request(), action, False, request)
        action, created = file_kit(p, idem)
        return filed(p, _Request(), action, created, request)

    @app.post("/v1/backups/kit/{action_id}/claim", operation_id="backups.kit.claim", tags=tags,
              response_model=IssuedKit, responses=error_responses(401, 403, 404, 409),
              openapi_extra={"security": [{"bearer": ["backups:admin"]}]})
    def claim_kit(action_id: str, request: Request, p: Principal = Depends(owner)):
        """Show the page once, to the signed-in owner session that approved the exact action."""
        action = gw.actions.get(action_id)
        if action["type"] != "backup.kit.issue":
            raise ApiError(404, "not_found", "no such backup kit issuance")
        if action["state"] != "succeeded":
            raise ApiError(409, "stale_precondition", (action.get("result") or {}).get("message") or
                           "approve the backup kit request before claiming the key")
        ctx = ctx_of(request)
        if action["decided_by"]["id"] != p.id or ctx is None or ctx.session is None:
            raise deny(p, "claim this backup kit")
        if svc.approved_without_session(action_id):
            raise ApiError(409, "stale_precondition", "this kit was approved without a signed-in session, so no "
                           "session can claim it; request a new kit and approve it from this session",
                           reason="approved_without_session")
        return deliver_kit(action, ctx.session.id, 200)

    @app.post("/v1/backups/kit/attach", operation_id="backups.kit.attach", tags=tags, response_model=KitAttached,
              responses=error_responses(401, 403, 404, 409, 422),
              openapi_extra={"security": [{"bearer": ["*"]}]})  # owner credentials only, as its route scope says
    def attach_kit(body: KitAttachBody, request: Request, p: Principal = Depends(owner), idem: IdemHeader = None):
        """Add the owner key from the printed kit to the destinations added after it was issued
        (`uncovered_destinations` in GET /v1/backups/kit), so a new destination does not need a new kit (design 25a).

        The key must be this box's current kit; it is held in memory for the approval only, never stored or logged.
        Files backup.kit.attach and approves it as the owner in the same call when this session meets the level;
        otherwise (401 step_up_required) the request waits in Approvals with the key held until it ends."""
        if not svc.enabled:
            raise Unavailable("backups are not switched on (ONEMIND_BACKUPS_ENABLED=1)", "backups_disabled")
        password = svc.check_kit_key(body.groups, body.check)
        if not svc.kit_state()["uncovered_destinations"]:
            return {"action": None, "kit": svc.kit_state()}
        action, created = gw.actions.request_feature(p, "backup.kit.attach", {}, idempotency_key=key(idem),
                                                     expires_at=gw.clock() + timedelta(minutes=10))
        if action["type"] != "backup.kit.attach" or not same_requester(action["requested_by"], p):
            raise ApiError(409, "conflict", "idempotency_key was already used for a different request")
        if created:
            svc.hold_attach_key(action["id"], password)
            action = approve_as_owner(p, action["id"], request)
        return {"action": action, "kit": svc.kit_state()}

    @app.post("/v1/backups/kit/confirm", operation_id="backups.kit.confirm", tags=tags, response_model=KitState,
              responses=error_responses(401, 403, 404, 409, 422))
    def confirm_kit(body: KitConfirmBody, p: Principal = Depends(owner)):
        return svc.confirm_kit(p, body.answers, body.fingerprint)
