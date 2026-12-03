# SPDX-License-Identifier: Apache-2.0
"""Save a signed-in person's Files recording as a private Notes record."""

from datetime import timedelta
from hashlib import sha256
import os
import re
from pathlib import PurePosixPath
from typing import Annotated
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, Request, Response
from pydantic import StringConstraints

from ..actions import FeatureAction
from ..auth import Principal
from ..builtin_apps.records import CreateRecordRequest, RecordInput, atomic_write
from ..builtin_apps.recorder.whisper import MAX_AUDIO_BYTES, RecorderSettings, Transcriber
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..executors import ExecResult
from ..identity import ctx_of
from ..identity.scopes import has_any, register_route_scope
from ..jsonbody import JsonBody

ORDER = 138
PATH = "/v1/recorder"
PROPOSAL = PATH + "/requests/{action_id}"
ACTION = "recorder.save_note"
READ = "builtin-records:read"
WRITE = "builtin-records:write"
Filename = Annotated[str, StringConstraints(pattern=r"^recording-[a-f0-9-]{36}\.(m4a|webm|ogg|wav|mp4)$")]
Key = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=200)]

register_route_scope("GET,HEAD", PATH, (READ,))
register_route_scope("POST", PATH, (WRITE, "files:use"))
register_route_scope("GET,HEAD", PATH + r"/requests/[^/]+", ("actions:approve",))


class RecorderStatus(JsonBody):
    transcription_configured: bool


class SaveRecording(JsonBody):
    filename: Filename
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    transcribe: bool = False


class SavedRecording(JsonBody):
    note_id: str | None = None
    action_id: str | None = None


def is_audio(filename, head):
    suffix = PurePosixPath(filename).suffix
    return (
        suffix == ".webm" and head.startswith(b"\x1a\x45\xdf\xa3")
        or suffix in {".m4a", ".mp4"} and head[4:8] == b"ftyp"
        or suffix == ".ogg" and head.startswith(b"OggS")
        or suffix == ".wav" and head.startswith(b"RIFF") and head[8:12] == b"WAVE"
    )


def register(app: FastAPI, gw: Gateway):
    transcriber = Transcriber(gw.settings.section(RecorderSettings))
    app.state.recorder_transcriber = transcriber
    principal = Depends(gw.principal)
    errors = error_responses(401, 403, 404, 409, 413, 422, 429, 503)

    def authorize(request, p, entry_id):
        registry = request.app.state.builtin_apps
        entry = registry.registry.get(entry_id)
        if p.kind != "person" or entry is None or not registry.allows(entry, request, p):
            raise app.state.identity.deny(p, "use Recorder", reason="app_access", tell=True)
        return entry

    @app.get(PATH, operation_id="recorder.status", tags=["recorder"],
             openapi_extra={"security": [{"bearer": [READ]}]}, response_model=RecorderStatus, responses=errors)
    def get_status(request: Request, p: Principal = principal):
        authorize(request, p, "recorder")
        return RecorderStatus(transcription_configured=transcriber.origin is not None)

    records = app.state.builtin_apps.records
    pending = gw.settings.audit_path.parent / "recorder-requests"

    def save_note(p, recorder, notes, body, idempotency_key):
        # One lock covers retries so a slow transcription cannot race a duplicate save.
        key = "recorder:" + sha256(idempotency_key.encode()).hexdigest()
        receipt_id = records.create_id(notes, p, key)
        with records.locked(recorder):
            try:
                prior = records.history(notes, receipt_id, p)
            except ApiError as exc:
                if exc.status != 404:
                    raise
                prior = []
            link = f"[Play recording](/apps/recorder?file={body.filename})"
            flag = "" if body.transcribe else "Saved without transcription.\n\n"
            tags = ["recording", "transcribed"] if body.transcribe else ["recording"]
            if prior:
                if prior[0].title != body.title or prior[0].tags != tags or not prior[0].body.endswith(flag + link):
                    raise ApiError(409, "conflict", "Idempotency key belongs to another recording")
                return SavedRecording(note_id=str(receipt_id))
            with app.state.files_service.open_file(p, f"home:{p.id}", f"/{body.filename}", "recorder") as (fd, stat, name):
                if not 0 < stat.st_size <= MAX_AUDIO_BYTES:
                    raise ApiError(413, "payload_too_large", "Recordings must be between 1 byte and 24 MiB")
                if not is_audio(name, os.pread(fd, 16, 0)):
                    raise ApiError(422, "conflict", "The recording does not have a supported audio format",
                                   reason="invalid_audio")
                with os.fdopen(os.dup(fd), "rb") as audio:
                    text = transcriber.transcript(name, audio) if body.transcribe else ""
            # A transcript is data. Quoting it prevents it from inserting an attachment link or Markdown image.
            escaped = re.sub(r"([\\`*_{}\[\]()<>])", r"\\\1", text)
            transcript = "\n".join("> " + line for line in escaped.splitlines()) if escaped else ""
            if len(transcript) > 65000:
                raise ApiError(422, "conflict", "The transcript is too large for a note", reason="transcript_too_large")
            content = (transcript + "\n\n" if transcript else "") + flag + link
            note, created = records.change(notes, p, CreateRecordRequest(change="create", record=RecordInput(
                kind="note", title=body.title, body=content, tags=tags,
            )), key)
            if created:
                gw.events.publish_event("recorder", "saved", {"note_id": str(note.id)})
            return SavedRecording(note_id=str(note.id))


    def draft(params):
        try:
            data = (pending / params["draft"]).read_text(encoding="utf-8")
        except FileNotFoundError:
            raise ApiError(409, "stale_precondition", "The Recorder proposal is unavailable") from None
        if sha256(data.encode()).hexdigest() != params["digest"]:
            raise ApiError(409, "stale_precondition", "The Recorder proposal has changed")
        return SaveRecording.model_validate_json(data.split("\n", maxsplit=1)[1])

    def apply(action, finish):
        approver = gw.actions.repo.get(action.id).decided_by
        apps = {"recorder", "notes", "files"}
        registry = app.state.builtin_apps.registry
        if not approver or approver["id"] != action.requested_by["id"] or apps & gw.disabled_apps() or not apps <= registry.keys():
            finish(ExecResult("failed", "Recorder requires approval from the requesting owner"))
            return
        p = Principal(**{k: approver[k] for k in ("id", "kind", "role")})
        if not p.is_owner:
            finish(ExecResult("failed", "Recorder requires owner approval"))
            return
        try:
            note = save_note(p, registry["recorder"], registry["notes"], draft(action.params), action.params["draft"])
        except ApiError as exc:
            finish(ExecResult("failed", exc.message))
            return
        finish(ExecResult("succeeded", f"Recording saved to Note {note.note_id}"))

    def release(action):
        (pending / action.params["draft"]).unlink(missing_ok=True)

    gw.actions.register_type(ACTION, FeatureAction("write", apply, release=release, background=True))

    def propose(p, recorder, body, key):
        if not p.is_owner:
            raise ApiError(403, "permission_denied", "Only the owner can request a CLI Recorder save")
        ledger_key = "recorder:" + sha256(f"{p.id}\0{key}".encode()).hexdigest()
        with records.locked(recorder):
            existing = gw.actions.repo.get_by_idempotency_key(ledger_key)
            if existing:
                if existing.state == "awaiting_approval" and draft(existing.params) != body:
                    raise ApiError(409, "conflict", "Idempotency key belongs to another Recorder request")
                params = existing.params
            else:
                data = f"{uuid4()}\n{body.model_dump_json()}"
                params = {"draft": str(uuid4()), "digest": sha256(data.encode()).hexdigest()}
                atomic_write(pending / params["draft"], data)
            try:
                action, _ = gw.actions.request_feature(p, ACTION, params, idempotency_key=ledger_key,
                                                      expires_at=gw.clock() + timedelta(hours=1), pending_cap=True)
            finally:
                if existing is None and gw.actions.repo.get_by_idempotency_key(ledger_key) is None:
                    (pending / params["draft"]).unlink(missing_ok=True)
        return SavedRecording(action_id=action["id"])

    @app.get(PROPOSAL, operation_id="recorder.proposal", tags=["recorder"],
             openapi_extra={"security": [{"bearer": ["actions:approve"]}]}, response_model=SaveRecording, responses=errors)
    def preview(action_id: str, request: Request, response: Response, p: Principal = principal):
        authorize(request, p, "recorder")
        if not p.is_owner:
            raise app.state.identity.deny(p, "review a Recorder proposal", reason="owner_required", tell=True)
        action = gw.actions.get(action_id)
        if action["type"] != ACTION or action["requested_by"]["id"] != p.id:
            raise ApiError(404, "not_found", "There is no Recorder proposal for this account")
        response.headers["Cache-Control"] = "no-store"
        return draft(action["params"])

    @app.post(PATH, operation_id="recorder.save", tags=["recorder"],
              openapi_extra={"security": [{"bearer": [WRITE, "files:use"]}]}, response_model=SavedRecording,
              responses=errors)
    def save(request: Request, response: Response, body: SaveRecording, idempotency_key: Key,
             p: Principal = principal, approval: bool = False):
        ctx = ctx_of(request)
        if ctx is not None and not all(has_any(ctx.scopes, (scope,)) for scope in (WRITE, "files:use")):
            raise app.state.identity.deny(p, "save a recording", reason="files_or_notes_access", tell=True)
        recorder = authorize(request, p, "recorder")
        notes = authorize(request, p, "notes")
        authorize(request, p, "files")
        response.headers["Cache-Control"] = "no-store"
        return propose(p, recorder, body, idempotency_key) if approval else save_note(p, recorder, notes, body, idempotency_key)
