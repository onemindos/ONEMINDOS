# SPDX-License-Identifier: Apache-2.0
"""FILES routes: /v1/files/* (docs/leap/core/FILES.md is the client guide)."""

from __future__ import annotations

import base64
import email.utils
import os
import re
import urllib.parse
from datetime import datetime
from typing import Annotated, Literal

import anyio
from fastapi import Body, Depends, FastAPI, Header, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import AwareDatetime, BaseModel, BeforeValidator, ConfigDict, Field, StrictBool
from starlette.requests import ClientDisconnect

from ..auth import Principal
from ..context import Gateway
from ..errors import error_responses
from ..guard import reads_body
from ..identity.scopes import ALL, register_route_scope
from ..files import errors as ferrors, paths, recent
from ..files.access import parse_root
from ..files.errors import FilesError
from ..files.media import THUMB_MAX, MediaRefused, MediaUnavailable, can_thumbnail, refusal
from ..files.preview import INLINE_SAFE, MIME_HEADER_BYTES, Preview, guess_mime
from ..files.service import FilesService
from ..files.smaller_copies import MAX_SELECTION, SmallerCopies
from ..files.store import aware
from ..files.uploads import TUS_EXTENSIONS, TUS_VERSION, Uploads, parse_metadata, parse_repr_digest
from ..files.versions import VERSION_PATTERN
from ..files.watch import IndexWatcher
from .identity import PasswordTotpProof

TAG = ["files"]
STREAM_CHUNK = 256 * 1024

_ERR = {
    401: {"description": "Missing or unknown bearer token (unauthenticated)"},
    403: {"description": "Not allowed for this principal (permission_denied)"},
    404: {"description": "No such file, folder, request or upload (not_found)"},
    409: {"description": "conflict, stale_precondition or expired; `reason` says which case"},
    412: {"description": "Tus-Resumable version not supported"},
    413: {"description": "payload_too_large: quota_exceeded, insufficient_space, upload_too_large or chunk_too_large"},
    415: {"description": "PATCH needs Content-Type: application/offset+octet-stream; or there is no thumbnail for this kind of file"},
    416: {"description": "Range not satisfiable"},
    422: {"description": "Invalid root, path or body (conflict, reason invalid_path / invalid_root ...)"},
    429: {"description": "rate_limited: too many requests awaiting approval"},
    460: {"description": "tus checksum mismatch: the chunk was discarded"},
    503: {"description": "unavailable: the files storage is not usable, or the media sandbox is not running"},
}


def errs(*codes: int) -> dict:
    return {c: _ERR[c] for c in codes}


MAX_QUOTA_BYTES = 10**15  # 1 PB: far above any box, and exact as a JSON float


def _not_a_bool(v):
    # JSON Schema's integer is a number: not true, and not the string "0" that pydantic's lax mode coerces.
    if isinstance(v, (bool, str)):
        raise ValueError("expected an integer")
    return v


# ---- bodies -------------------------------------------------------------------------------
# Patterns here are published in the schema only (json_schema_extra): the server keeps answering a bad value with
# its own reason (invalid_root, invalid_cursor) instead of a generic validation error.
# A space: `shared`, or `home:<person_id>` (printable ASCII here; files.access.parse_root takes more).
ROOT_RE = r"^(?:shared|home:[ -~]{1,200})$"
Root = Annotated[str, Field(max_length=205, json_schema_extra={"pattern": ROOT_RE})]
# The cursors this API hands out are url-safe base64 (the Link header); what they decode to is opaque.
CURSOR_RE = r"^[A-Za-z0-9_-]{1,64}$"
RootQ = Annotated[str, Query(max_length=205, json_schema_extra={"pattern": ROOT_RE})]


class _Op(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MkdirOp(_Op):
    op: Literal["mkdir"]
    root: Root
    path: str = Field(max_length=4096)


class MoveOp(_Op):
    op: Literal["move"]
    root: Root
    path: str = Field(max_length=4096)
    to_root: Root | None = None  # the same space when absent
    to_path: str = Field(max_length=4096)


class RenameOp(_Op):
    op: Literal["rename"]
    root: Root
    path: str = Field(max_length=4096)
    name: str = Field(min_length=1, max_length=255)


class TrashOp(_Op):
    op: Literal["trash"]
    root: Root
    path: str = Field(max_length=4096)


class RestoreTrashOp(_Op):
    op: Literal["restore_trash"]
    trash_id: str = Field(min_length=1, max_length=40)
    to_root: Root | None = None
    to_path: str | None = Field(default=None, max_length=4096)


class RestoreVersionOp(_Op):
    """Restore a local Files version as a new entry in the same space."""

    op: Literal["restore_version"]
    root: Root
    path: str = Field(max_length=4096)
    version: str = Field(max_length=52, json_schema_extra={"pattern": VERSION_PATTERN})
    to_path: str | None = Field(default=None, max_length=4096,
                                description="Choose a path in an existing folder if the original folder is gone.")


class SmallerCopyInput(_Op):
    path: str = Field(max_length=4096)
    changed_at: str = Field(max_length=40, description="The selected file's changed_at from the Files listing.")


class PrepareSmallerCopiesOp(_Op):
    op: Literal["prepare_smaller_copies"]
    root: Root
    folder: str = Field(max_length=4096, description="The folder containing the selected images and receiving the JPEG copies.")
    selection: list[SmallerCopyInput] = Field(min_length=1, max_length=MAX_SELECTION)


class RunSmallerCopyOp(_Op):
    op: Literal["run_smaller_copy"]
    plan_id: str = Field(min_length=1, max_length=40)
    index: int = Field(ge=0, lt=MAX_SELECTION, strict=True, description="Zero-based index in the confirmed copy plan.")


class CancelSmallerCopiesOp(_Op):
    op: Literal["cancel_smaller_copies"]
    plan_id: str = Field(min_length=1, max_length=40)


class FileVersion(BaseModel):
    version: str
    cadence: Literal["timeline"]
    taken_at: str
    size: int
    mtime: str


class FileVersions(BaseModel):
    root: str
    path: str
    enabled: bool
    exists: bool
    versions: list[FileVersion]


class FileListEntry(BaseModel):
    id: str | None
    name: str
    path: str
    type: Literal["file", "dir", "symlink", "other"]
    size: int | None
    mtime: str
    changed_at: str
    mime: str | None = None
    hash: str | None
    revision: int | None
    hidden: bool = Field(description="A dot-prefixed name or an OS or office artifact. Hidden entries remain readable.")


# One variant per op, each with the fields that op needs: the schema cannot offer a body the server refuses.
OpBody = Annotated[
    MkdirOp | MoveOp | RenameOp | TrashOp | RestoreTrashOp | RestoreVersionOp |
    PrepareSmallerCopiesOp | RunSmallerCopyOp | CancelSmallerCopiesOp, Field(discriminator="op"),
]


class Subject(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["app", "agent"]
    id: str = Field(min_length=1, max_length=200)


class RequestCommon(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str | None = Field(default=None, max_length=500)
    expires_at: AwareDatetime | None = None
    approve: StrictBool = False  # JSON true/false only: lax mode took 1, 0 and "yes" (found by api-fuzz)


class GrantBody(RequestCommon):
    subject: Subject
    root: Root
    path: str = Field(max_length=4096)
    access: Literal["r", "rw"]
    slot: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9-]{0,62}$")


class TrashEmptyBody(RequestCommon):
    trash: Literal["home", "shared"] = "home"


class ApproveBody(BaseModel):
    """§12.4: the plan the approver was shown, and the passkey assertion once step-up exists."""
    model_config = ConfigDict(extra="forbid")
    plan_sha256: str | None = Field(default=None, max_length=80)
    webauthn: dict | None = None
    password_totp: PasswordTotpProof | None = None
    box_code: str | None = Field(default=None, max_length=12)


class DenyBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str | None = Field(default=None, max_length=500)


class QuotaBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # JSON Schema's integer includes 5.0 but not true. The column is a signed 64-bit integer (2**63 was a 500);
    # the bound is a round number every JSON client reads exactly (a float cannot hold 2**63 - 1 or 2**53 - 1
    # at the edge, and Schemathesis generated the value just past it).
    # The bound sits before the validator: after a BeforeValidator, pydantic writes ge/le into the schema
    # as raw keys instead of minimum/maximum, and the fuzzer then sends values the server refuses.
    limit_bytes: Annotated[int, Field(ge=0, le=MAX_QUOTA_BYTES), BeforeValidator(_not_a_bool)] | None


IdemKey = Annotated[str | None, Header(alias="Idempotency-Key", max_length=200)]


# ---- helpers ------------------------------------------------------------------------------
def paginate(request: Request, items: list, limit: int, cursor: str | None) -> JSONResponse:
    """§12.1 lists: a JSON array, `?limit=&cursor=`, and an RFC 8288 Link rel=next when more remain."""
    start = 0
    if cursor:
        try:
            start = int(base64.urlsafe_b64decode(cursor.encode() + b"==").decode().removeprefix("o:"))
            if start < 0:
                raise ValueError(start)
        except (ValueError, UnicodeDecodeError):
            raise FilesError(422, "conflict", "invalid cursor", reason="invalid_cursor") from None
    page = items[start:start + limit]
    headers = {}
    if start + limit < len(items):
        nxt = base64.urlsafe_b64encode(f"o:{start + limit}".encode()).decode().rstrip("=")
        query = dict(request.query_params) | {"cursor": nxt, "limit": str(limit)}
        headers["Link"] = f'<{request.url.path}?{urllib.parse.urlencode(query)}>; rel="next"'
    return JSONResponse(page, headers=headers)


def parse_range(header: str | None, size: int) -> tuple[int, int] | None:
    """One `bytes=` range -> (start, end inclusive). None = send everything (absent or multi-range)."""
    if not header:
        return None
    m = re.fullmatch(r"\s*bytes\s*=\s*(\d*)\s*-\s*(\d*)\s*", header)
    if not m:  # several ranges, or a unit we do not serve: the whole file (RFC 9110 allows it)
        return None
    first, last = m.group(1), m.group(2)
    if first == "" and last == "":
        return None
    if first == "":
        n = int(last)
        if n == 0:
            raise _unsatisfiable(size)
        if size == 0:  # no byte range can describe an empty file: send it whole (RFC 9110 §14.2)
            return None
        return max(0, size - n), size - 1
    start = int(first)
    end = min(int(last), size - 1) if last else size - 1
    if start >= size or (last and int(last) < start):
        raise _unsatisfiable(size)
    return start, end


def _unsatisfiable(size: int) -> FilesError:
    return FilesError(416, "conflict", "range not satisfiable", reason="range", headers={"Content-Range": f"bytes */{size}"})


def content_disposition(name: str, inline: bool) -> str:
    ascii_name = re.sub(r'[^A-Za-z0-9._ -]', "_", name) or "download"
    return f"{'inline' if inline else 'attachment'}; filename=\"{ascii_name}\"; filename*=UTF-8''{urllib.parse.quote(name)}"


def file_response(request: Request, cm, inline: bool, cache: str = "private, no-cache",
                  *, etag: str | None = None) -> StreamingResponse:
    """Stream the (fd, stat, name) that context manager `cm` opens, honouring one Range; the fd closes
    when the body ends. Shared by /v1/files/download and the share links (/v1/share/...)."""
    fd, st, name = cm.__enter__()
    try:
        etag = etag or f'"{st.st_size:x}-{st.st_mtime_ns:x}"'
        rng = parse_range(request.headers.get("range"), st.st_size)
        if_range = request.headers.get("if-range")
        if rng is not None and if_range is not None and if_range.strip() != etag:
            rng = None  # the file changed since the client's partial copy: send it whole
        mime = guess_mime(name, os.pread(fd, MIME_HEADER_BYTES, 0)) if inline else None
        show_inline = inline and mime in INLINE_SAFE
        headers = {
            "Accept-Ranges": "bytes", "ETag": etag, "Cache-Control": cache,
            "Content-Disposition": content_disposition(name, show_inline),
            "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox; default-src 'none'",
        }
        start, end, status = 0, st.st_size - 1, 200
        if rng is not None:
            start, end = rng
            status = 206
            headers["Content-Range"] = f"bytes {start}-{end}/{st.st_size}"
        headers["Content-Length"] = str(max(0, end - start + 1))
    except BaseException:
        cm.__exit__(None, None, None)
        raise

    def body():
        try:
            pos, remaining = start, end - start + 1
            while remaining > 0:
                chunk = os.pread(fd, min(STREAM_CHUNK, remaining), pos)
                if not chunk:
                    break
                pos += len(chunk)
                remaining -= len(chunk)
                yield chunk
        finally:
            cm.__exit__(None, None, None)

    media = mime if show_inline else "application/octet-stream"
    return StreamingResponse(body(), status_code=status, media_type=media, headers=headers)


TusResumable = Annotated[Literal["1.0.0"], Header(description="The tus protocol version; anything else is 412.")]
UPLOAD_METADATA_RE = (
    r"^[A-Za-z0-9_.-]{1,64}(?: [A-Za-z0-9+/]*={0,2})?(?:,[A-Za-z0-9_.-]{1,64}(?: [A-Za-z0-9+/]*={0,2})?)*$"
)


def tus_headers(**extra: str) -> dict[str, str]:
    return {"Tus-Resumable": TUS_VERSION, "Cache-Control": "no-store", **extra}


def require_tus(tus: str | None) -> None:
    if tus != TUS_VERSION:
        raise FilesError(412, "conflict", f"send Tus-Resumable: {TUS_VERSION}", reason="tus_version",
                         headers={"Tus-Version": TUS_VERSION, "Tus-Resumable": TUS_VERSION})


def http_date(dt: datetime | None) -> str:
    return email.utils.format_datetime(dt, usegmt=True)


# ---- routes -------------------------------------------------------------------------------
# Route order in the app and in /openapi.json (routers/__init__.py).
# #1232: every person role reaches Files for their own data. The scope only opens the route: the handlers
# (files/access.py) give a person their own Home, the household folder by role, and never another Home.
# Owner-only routes (quota set, approve, deny) stay unregistered, so they ask for every scope.
register_route_scope("GET,HEAD", r"/v1/files/(roots|list|recent|stat|preview|thumbnail|details|download|versions|trash|requests|grants)", ("files:use",))
register_route_scope("GET,HEAD", r"/v1/files/requests/[^/]+", ("files:use",))
register_route_scope("POST", r"/v1/files/(ops|grants|requests/[^/]+/cancel)", ("files:use",))
# Keep filing owner-scoped until owner passkey approval works for Files requests.
register_route_scope("POST", r"/v1/files/trash/empty", (ALL,))
register_route_scope("DELETE", r"/v1/files/grants/[^/]+", ("files:use",))
register_route_scope("OPTIONS,POST", r"/v1/files/uploads", ("files:use",))
register_route_scope("GET,HEAD,PATCH,DELETE", r"/v1/files/uploads/[^/]+", ("files:use",))

ORDER = 300


def register(app: FastAPI, gw: Gateway) -> None:
    svc = FilesService(gw)
    recent.ensure_index(svc.index)
    # shared with search/providers.py (its index and grants) and routers/downloads.py
    # (one lock over every write into a space)
    app.state.files_service = svc
    if (backups := getattr(app.state, "backups", None)) is not None:  # registered earlier (ORDER 200)
        backups.files = svc  # design 25b: a restore copy goes into a new folder of the person's Home
    uploads = Uploads(svc)
    smaller_copies = SmallerCopies(svc)
    gw.requester_lookups.append(svc.requester)  # agent kill switch: an agent's frq_ cannot be approved
    gw.approval_lookups.append(svc.approval_request)
    principal = gw.principal
    app.add_exception_handler(FilesError, ferrors.handle)

    def tus_validation(request: Request, errors: list[dict]) -> JSONResponse | None:
        """The schema requires Tus-Resumable: 1.0.0 (and the PATCH content type); the protocol answers 412 / 415."""
        if not request.url.path.startswith("/v1/files/uploads"):
            return None
        bad = {tuple(e.get("loc", ())[:2]) for e in errors}
        exc = None
        if ("header", "tus-resumable") in bad:
            exc = FilesError(412, "conflict", f"send Tus-Resumable: {TUS_VERSION}", reason="tus_version",
                             headers={"Tus-Version": TUS_VERSION, "Tus-Resumable": TUS_VERSION})
        elif request.method == "PATCH" and ("header", "content-type") in bad:
            exc = FilesError(415, "conflict", "PATCH needs Content-Type: application/offset+octet-stream",
                             reason="content_type")
        return None if exc is None else JSONResponse(status_code=exc.status, content=exc.body(), headers=exc.headers or None)

    app.state.validation_overrides = [*getattr(app.state, "validation_overrides", []), tus_validation]

    def housekeeping() -> None:
        try:
            svc.versions.recover_stages()
        except FilesError as exc:
            svc.gw.audit.append("files.housekeeping.skipped", None, None,
                                {"reason": exc.reason or exc.error, "operation": "recover_version_stages"})
        try:
            svc.purge_expired()
            uploads.expire_due()
        except FilesError as exc:  # storage not mounted yet: the routes answer 503 until it is
            svc.gw.audit.append("files.housekeeping.skipped", None, None, {"reason": exc.reason or exc.error})

    gw.on_startup(housekeeping)
    # The sync index scanner and inotify watcher (files/watch.py): SMB and WebDAV writes reach the index.
    watcher = IndexWatcher(svc)
    gw.on_startup(watcher.start)
    gw.on_shutdown(watcher.stop)
    app.state.files_index_watcher = watcher

    # -- browse --
    @app.get("/v1/files/roots", operation_id="files.roots.list", tags=TAG, responses=errs(401, 503))
    def roots(p: Principal = Depends(principal)):
        return svc.roots(p)

    @app.get("/v1/files/recent", operation_id="files.recent", tags=TAG, response_model=list[recent.File],
             responses={200: {"headers": {"Link": {"schema": {"type": "string"},
                                                  "description": 'When more results remain, contains rel="next"'}}},
                        **error_responses(401, 403, 422, 503)},
             openapi_extra={"security": [{"bearer": ["files:use"]}]})
    def recent_files(request: Request, response: Response, limit: int = Query(50, ge=1, le=100),
                     cursor: str | None = Query(None, max_length=256, pattern=r"^[A-Za-z0-9_-]+$"),
                     p: Principal = Depends(principal)):
        """Newest added or changed files from the caller's readable roots."""
        files, next_cursor = recent.page(svc.index, p, svc.readable_roots(p), limit, cursor)
        if p.kind != "person":
            svc.event("read", p, {"op": "recent", "count": len(files)})
        if next_cursor is not None:
            next_query = urllib.parse.urlencode({"limit": limit, "cursor": next_cursor})
            response.headers["Link"] = f'<{request.url.path}?{next_query}>; rel="next"'
        return files

    @app.get("/v1/files/list", operation_id="files.list", tags=TAG, response_model=list[FileListEntry],
             responses=errs(401, 403, 404, 409, 422, 503))
    def list_folder(request: Request, root: RootQ, path: str = Query("/", max_length=4096),
                    limit: int = Query(100, ge=1, le=500), cursor: str | None = Query(None, max_length=64, json_schema_extra={"pattern": CURSOR_RE}),
                    p: Principal = Depends(principal)):
        return paginate(request, svc.list(p, root, path), limit, cursor)

    @app.get("/v1/files/stat", operation_id="files.stat", tags=TAG, responses=errs(401, 403, 404, 409, 422, 503))
    def stat(root: RootQ, path: str = Query("/", max_length=4096), p: Principal = Depends(principal)):
        return svc.stat(p, root, path)

    @app.get("/v1/files/preview", operation_id="files.preview", tags=TAG, response_model=Preview,
             response_model_exclude_unset=True, responses=errs(401, 403, 404, 409, 422, 503))
    def preview(root: RootQ, path: str = Query(max_length=4096), p: Principal = Depends(principal)):
        return svc.preview(p, root, path)

    @app.get("/v1/files/thumbnail", operation_id="files.thumbnail", tags=TAG,
             responses={200: {"description": "A JPEG thumbnail", "content": {"image/jpeg": {}}}, **error_responses(401, 403, 404, 409, 415, 422, 503)})
    def thumbnail(root: RootQ, path: str = Query(max_length=4096), size: int = Query(256, ge=64, le=THUMB_MAX),
                  p: Principal = Depends(principal)):
        """A small JPEG of a photo, made in a sandbox (libvips, no network, no access to other files)."""
        with svc.open_file(p, root, path, "thumbnail") as (fd, st, name):
            if not can_thumbnail(name) and guess_mime(name, os.pread(fd, MIME_HEADER_BYTES, 0)) != "image/heic":
                raise FilesError(415, "conflict", "there is no thumbnail for this kind of file", reason="no_thumbnail")
            try:
                jpeg = svc.media.thumbnail(fd, st.st_size, size)
            except (MediaUnavailable, MediaRefused) as exc:
                code, error, message = refusal(exc)
                raise FilesError(code, error, message) from None
        return Response(jpeg, media_type="image/jpeg", headers={
            "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox; default-src 'none'",
            "Cache-Control": "private, no-cache"})

    @app.get("/v1/files/details", operation_id="files.details", tags=TAG, responses=error_responses(401, 403, 404, 409, 422, 503))
    def details(root: RootQ, path: str = Query(max_length=4096), p: Principal = Depends(principal)):
        """Photo details (taken date, camera, GPS) or video details (length, size, codecs); both null for other files."""
        with svc.open_file(p, root, path, "details") as (fd, st, name):
            try:
                found = svc.media.details(fd, st.st_size, name)
            except (MediaUnavailable, MediaRefused) as exc:
                code, error, message = refusal(exc)
                raise FilesError(code, error, message) from None
        return {"root": parse_root(root).id, "path": paths.join(paths.split_path(path)), "name": name, **found}

    @app.get("/v1/files/download", operation_id="files.download", tags=TAG, responses={206: {"description": "Partial content (Range)"},
                                                         **errs(401, 403, 404, 409, 416, 422, 503)})
    def download(request: Request, root: RootQ, path: str = Query(max_length=4096),
                 inline: bool = False, p: Principal = Depends(principal)):
        return file_response(request, svc.open_file(p, root, path), inline)

    @app.get("/v1/files/versions", operation_id="files.versions.list", tags=TAG,
             response_model=FileVersions, responses=error_responses(401, 403, 404, 409, 422, 503),
             openapi_extra={"security": [{"bearer": ["files:use"]}]})
    def versions(root: RootQ, path: str = Query(max_length=4096), p: Principal = Depends(principal)):
        """List earlier copies of a file from local snapshots on the same disk (BAK-04)."""
        return svc.versions.list(p, root, path)

    # -- data-plane writes --
    @app.post("/v1/files/ops", operation_id="files.ops", tags=TAG,
              responses={202: {"description": "Person's rename awaiting owner approval"},
                         **errs(401, 403, 404, 409, 413, 422, 429, 503)})
    def ops(body: OpBody, request: Request, p: Principal = Depends(principal)):
        if isinstance(body, PrepareSmallerCopiesOp):
            return smaller_copies.prepare(p, body.root, body.folder, [(i.path, i.changed_at) for i in body.selection])
        if isinstance(body, RunSmallerCopyOp):
            return smaller_copies.run(p, body.plan_id, body.index, lambda: principal(request))
        if isinstance(body, CancelSmallerCopiesOp):
            return smaller_copies.cancel(p, body.plan_id)
        if isinstance(body, MkdirOp):
            return svc.mkdir(p, body.root, body.path)
        if isinstance(body, MoveOp):
            if p.kind == "person" and (body.to_root or body.root) == body.root:
                source, destination = paths.split_path(body.path), paths.split_path(body.to_path)
                if source and destination and source[:-1] == destination[:-1] and source != destination:
                    return filed(svc.request_rename(p, body.root, body.path, destination[-1]))
            return svc.move(p, body.root, body.path, body.to_root, body.to_path)
        if isinstance(body, RenameOp):
            if p.kind == "agent":
                return svc.rename(p, body.root, body.path, body.name)
            return filed(svc.request_rename(p, body.root, body.path, body.name))
        if isinstance(body, TrashOp):
            return svc.trash(p, body.root, body.path)
        if isinstance(body, RestoreVersionOp):
            return svc.versions.restore(p, body.root, body.path, body.version, body.to_path)
        return svc.restore_trash(p, body.trash_id, body.to_root, body.to_path)

    @app.get("/v1/files/trash", operation_id="files.trash.list", tags=TAG, responses=errs(401, 403, 503))
    def trash(request: Request, trash: Literal["home", "shared"] = "home", limit: int = Query(100, ge=1, le=500),
              cursor: str | None = Query(None, pattern=CURSOR_RE, max_length=64), p: Principal = Depends(principal)):
        return paginate(request, svc.list_trash(p, trash), limit, cursor)

    # -- quotas --
    @app.get("/v1/files/quotas", operation_id="files.quotas.list", tags=TAG, responses=errs(401, 403, 503))
    def quotas(p: Principal = Depends(principal)):
        return svc.list_quotas(p)

    @app.put("/v1/files/quotas/{person_id}", operation_id="files.quotas.set", tags=TAG, responses=errs(401, 403, 422, 503))
    def set_quota(person_id: str, body: QuotaBody, p: Principal = Depends(principal)):
        return svc.set_quota(p, person_id, body.limit_bytes)

    # -- requests that need an owner approval --
    def filed(result: tuple[dict, bool]) -> JSONResponse:
        req, created = result
        headers = {"Location": f"/v1/files/requests/{req['id']}"}
        if not created:
            headers["OneMind-Idempotent-Replay"] = "true"
        return JSONResponse(req, status_code=202, headers=headers)

    @app.post("/v1/files/grants", operation_id="files.grants.request", tags=TAG, status_code=202, responses=errs(401, 403, 404, 409, 422, 429, 503))
    def request_grant(request: Request, body: GrantBody, idem: IdemKey = None, p: Principal = Depends(principal)):
        params = {"subject": body.subject.model_dump(), "root": body.root, "path": body.path,
                  "access": body.access, "slot": body.slot}
        return filed(svc.create_request(p, "files.grant.create", params, reason=body.reason, expires_at=body.expires_at,
                                        approve=body.approve, idempotency_key=idem, http_request=request))

    @app.post("/v1/files/trash/empty", operation_id="files.trash.empty", tags=TAG, status_code=202, responses=errs(401, 403, 409, 422, 429, 503))
    def request_trash_empty(request: Request, body: TrashEmptyBody = Body(default_factory=TrashEmptyBody),
                            idem: IdemKey = None, p: Principal = Depends(principal)):
        return filed(svc.create_request(p, "files.trash.empty", {"trash": body.trash}, reason=body.reason,
                                        expires_at=body.expires_at, approve=body.approve, idempotency_key=idem,
                                        http_request=request))

    @app.get("/v1/files/requests", operation_id="files.requests.list", tags=TAG, responses=errs(401))
    def list_requests(request: Request, state: str | None = Query(None, max_length=100),
                      limit: int = Query(100, ge=1, le=500), cursor: str | None = Query(None, pattern=CURSOR_RE, max_length=64),
                      p: Principal = Depends(principal)):
        return paginate(request, svc.list_requests(p, state), limit, cursor)

    @app.get("/v1/files/requests/{request_id}", operation_id="files.requests.get", tags=TAG, responses=errs(401, 404))
    def get_request(request_id: str, p: Principal = Depends(principal)):
        return svc.get_request(p, request_id)

    @app.post("/v1/files/requests/{request_id}/approve", operation_id="files.requests.approve", tags=TAG, responses=errs(401, 403, 404, 409))
    def approve(request: Request, request_id: str, body: ApproveBody = Body(default_factory=ApproveBody),
                p: Principal = Depends(principal)):
        return svc.approve(p, request_id, body=body.model_dump(exclude_none=True), http_request=request)

    @app.post("/v1/files/requests/{request_id}/deny", operation_id="files.requests.deny", tags=TAG, responses=errs(401, 403, 404, 409))
    def deny(request_id: str, body: DenyBody = Body(default_factory=DenyBody), p: Principal = Depends(principal)):
        return svc.deny(p, request_id, body.reason)

    @app.post("/v1/files/requests/{request_id}/cancel", operation_id="files.requests.cancel", tags=TAG, responses=errs(401, 404, 409))
    def cancel(request_id: str, p: Principal = Depends(principal)):
        return svc.cancel(p, request_id)

    @app.get("/v1/files/grants", operation_id="files.grants.list", tags=TAG, responses=errs(401))
    def list_grants(include_revoked: bool = False, p: Principal = Depends(principal)):
        return svc.list_grants(p, include_revoked)

    @app.delete("/v1/files/grants/{grant_id}", operation_id="files.grants.revoke", tags=TAG, responses=errs(401, 404, 409))
    def revoke_grant(grant_id: str, p: Principal = Depends(principal)):
        return svc.revoke_grant(p, grant_id)

    # -- resumable uploads (tus 1.0.0) --
    @app.options("/v1/files/uploads", operation_id="files.uploads.options", tags=TAG, status_code=204,
                 responses={204: {"description": "The tus capabilities, in the Tus-* response headers"}, **errs(401)})
    def tus_options():
        return Response(status_code=204, headers=tus_headers(**{
            "Tus-Version": TUS_VERSION, "Tus-Extension": TUS_EXTENSIONS, "Tus-Checksum-Algorithm": "sha256",
            "Tus-Max-Size": str(svc.settings.upload_max_bytes),
        }))

    @app.post("/v1/files/uploads", operation_id="files.uploads.create", tags=TAG, status_code=201, responses=errs(401, 403, 404, 409, 412, 413, 422, 503))
    def tus_create(tus_resumable: TusResumable,
                   upload_length: Annotated[int, Header(ge=0, description="The whole file's size (deferred length is not supported)")],
                   upload_metadata: Annotated[str, Header(max_length=8192, pattern=UPLOAD_METADATA_RE,
                                                          description="`filename` (base64) at least; also root, path, sha256, overwrite")],
                   repr_digest: Annotated[str | None, Header(max_length=300)] = None,
                   p: Principal = Depends(principal)):
        require_tus(tus_resumable)
        row = uploads.create(p, upload_length, parse_metadata(upload_metadata), parse_repr_digest(repr_digest))
        return JSONResponse(uploads.json(row), status_code=201, headers=tus_headers(**{
            "Location": f"/v1/files/uploads/{row.id}", "Upload-Offset": str(row.received),
            "Upload-Expires": http_date(aware(row.expires_at)),
        }))

    @app.head("/v1/files/uploads/{upload_id}", operation_id="files.uploads.head", tags=TAG, responses=errs(401, 404, 412))
    def tus_head(upload_id: str, tus_resumable: TusResumable, p: Principal = Depends(principal)):
        require_tus(tus_resumable)
        row = uploads.get(p, upload_id)
        return Response(status_code=200, headers=tus_headers(**{
            "Upload-Offset": str(row.received), "Upload-Length": str(row.length),
            "Upload-Expires": http_date(aware(row.expires_at)),
        }))

    @app.get("/v1/files/uploads/{upload_id}", operation_id="files.uploads.status", tags=TAG, responses=errs(401, 404))
    def upload_status(upload_id: str, p: Principal = Depends(principal)):
        return uploads.json(uploads.get(p, upload_id))

    @app.patch("/v1/files/uploads/{upload_id}", operation_id="files.uploads.patch", tags=TAG, status_code=204,
               responses=errs(401, 404, 409, 412, 413, 415, 460, 503))
    @reads_body
    async def tus_patch(request: Request, upload_id: str, tus_resumable: TusResumable,
                        upload_offset: Annotated[int, Header(ge=0)],
                        content_type: Annotated[str, Header(pattern=r"(?i)^application/offset\+octet-stream(?:\s*;.*)?$")],
                        upload_checksum: Annotated[str | None, Header(max_length=200)] = None,
                        p: Principal = Depends(principal)):
        require_tus(tus_resumable)
        if (content_type or "").split(";")[0].strip().lower() != "application/offset+octet-stream":
            raise FilesError(415, "conflict", "PATCH needs Content-Type: application/offset+octet-stream",
                             reason="content_type")
        cl = request.headers.get("content-length")
        patch = await run_in_threadpool(uploads.begin_patch, p, upload_id, upload_offset, upload_checksum,
                                        int(cl) if cl and cl.isascii() and cl.isdigit() else None)
        interrupted = False
        try:
            async for chunk in request.stream():
                if chunk:
                    # Disk writes block: keep them off the event loop. The chunks of one request are
                    # awaited one at a time, and the upload's busy mark (Uploads.begin_patch) keeps any
                    # other PATCH of this upload out, so nothing else touches `patch` meanwhile.
                    await run_in_threadpool(uploads.write, patch, chunk)
        except ClientDisconnect:
            interrupted = True
        except BaseException:
            # Even when this request is being cancelled, roll the partial chunk back and free the busy mark.
            with anyio.CancelScope(shield=True):
                await run_in_threadpool(uploads.abort, patch)
            raise
        row = await run_in_threadpool(uploads.finish, p, patch, interrupted=interrupted)
        return Response(status_code=204, headers=tus_headers(**{
            "Upload-Offset": str(row.received), "Upload-Expires": http_date(aware(row.expires_at)),
            **({"OneMind-File-Sha256": row.sha256} if row.state == "done" and row.sha256 else {}),
        }))

    @app.delete("/v1/files/uploads/{upload_id}", operation_id="files.uploads.delete", tags=TAG, status_code=204, responses=errs(401, 404, 409, 412))
    def tus_delete(upload_id: str, tus_resumable: TusResumable, p: Principal = Depends(principal)):
        require_tus(tus_resumable)
        uploads.terminate(p, upload_id)
        return Response(status_code=204, headers=tus_headers())

