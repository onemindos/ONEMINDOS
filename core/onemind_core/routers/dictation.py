# SPDX-License-Identifier: Apache-2.0
"""Dictation: the box's speech worker turns a short clip into text; each result is kept as a private Notes record.

Phones and the desktop app send audio here and get text back. The speech engine is the Whisper/Parakeet
worker the Recorder already uses (loopback only); models come from a speech kit, never the base image.
Nothing here pretends: with no engine the status says so and transcription answers 503 `engine_unavailable`.
"""

from base64 import b64decode
from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
import re
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, Query, Request, Response
from starlette.concurrency import run_in_threadpool
from pydantic import Field, StringConstraints

from ..auth import Principal
from ..builtin_apps.records import CreateRecordRequest, RecordInput, atomic_write
from ..builtin_apps.recorder.whisper import MAX_AUDIO_BYTES, RecorderSettings, Transcriber
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..identity import ctx_of
from ..identity.scopes import has_any, register_route_scope
from ..jsonbody import JsonBody
from ..sections import config_section
from .recorder import is_audio

ORDER = 139
PATH = "/v1/dictation"
READ = "builtin-records:read"
WRITE = "builtin-records:write"
TAG = "dictation"
KIT = "speech-kit"
# Public model facts (whisper.cpp ggml files, NVIDIA Parakeet). Sizes are approximate download sizes in MB.
CATALOG = (
    ("whisper-tiny.en", "Whisper tiny (English)", "whisper.cpp", 75, "ggml-tiny.en.bin"),
    ("whisper-base.en", "Whisper base (English)", "whisper.cpp", 142, "ggml-base.en.bin"),
    ("whisper-small.en", "Whisper small (English)", "whisper.cpp", 466, "ggml-small.en.bin"),
    ("whisper-large-v3-turbo", "Whisper large v3 turbo (many languages)", "whisper.cpp", 1620, "ggml-large-v3-turbo.bin"),
    ("parakeet-tdt-0.6b-v3", "Parakeet TDT 0.6B v3 (European languages)", "parakeet", 640, "parakeet-tdt-0.6b-v3"),
)


@config_section("dictation")
@dataclass(frozen=True)
class DictationSettings:
    models_dir: Path | None = None  # ONEMIND_DICTATION_MODELS_DIR, set by the speech kit


register_route_scope("GET,HEAD", PATH, (READ,))
register_route_scope("GET,HEAD", PATH + "/history", (READ,))
register_route_scope("PUT", PATH + "/model", (WRITE,))
register_route_scope("POST", PATH + "/transcribe", (WRITE,))


class DictationModel(JsonBody):
    id: str
    label: str
    engine: str
    size_mb: int
    installed: bool
    active: bool


class ModelChoice(JsonBody):
    available: bool
    reason: str | None = None


class DictationStatus(JsonBody):
    state: Literal["ready", "not_set_up", "no_model"]
    message: str
    engine_configured: bool
    active_model: str | None
    kit: str
    models: list[DictationModel]
    model_choice: ModelChoice = Field(description="Whether choosing a model here changes what transcribes (not yet)")


# The speech worker transcribes with the model its own setting names (ONEMIND_WHISPER_MODEL_NAME) and nothing reads
# the choice below, and no speech kit with selectable models ships yet: the chooser is not offered (alpha truth batch).
MODEL_CHOICE = ModelChoice(available=False, reason=(
    "Choosing a speech model is not available on this box yet, because the speech engine uses the one model it was "
    "set up with and OneMind does not ship a kit of models to choose from yet."))


class ChooseModel(JsonBody):
    id: Annotated[str, StringConstraints(min_length=1, max_length=80)]


class Clip(JsonBody):
    """A short audio clip (WAV from the desktop, M4A from phones), base64 encoded (about 24 MiB at most)."""
    audio: Annotated[str, StringConstraints(min_length=1, max_length=MAX_AUDIO_BYTES * 4 // 3 + 8)]
    format: Literal["wav", "m4a", "mp4", "webm", "ogg"] = "wav"
    save: bool = True


class Dictated(JsonBody):
    text: str
    record_id: str | None = None


class DictationEntry(JsonBody):
    id: str
    created_at: datetime
    text: str


def unquote(body: str) -> str:
    lines = [line[2:] if line.startswith("> ") else line for line in body.splitlines()]
    return re.sub(r"\\([\\`*_{}\[\]()<>])", r"\1", "\n".join(lines))


def register(app: FastAPI, gw: Gateway):
    transcriber: Transcriber = app.state.recorder_transcriber
    models_dir = gw.settings.section(DictationSettings).models_dir
    choice = gw.settings.audit_path.parent / "dictation-model"
    records = app.state.builtin_apps.records
    principal = Depends(gw.principal)
    errors = error_responses(401, 403, 404, 413, 422, 429, 503)
    app.state.dictation_transcriber = transcriber

    def authorize(request, p, entry_id):
        registry = request.app.state.builtin_apps
        entry = registry.registry.get(entry_id)
        if p.kind != "person" or entry is None or not registry.allows(entry, request, p):
            raise app.state.identity.deny(p, "use Dictation", reason="app_access", tell=True)
        return entry

    def installed(file):
        return models_dir is not None and (models_dir / file).exists()

    def chosen():
        try:
            return choice.read_text(encoding="utf-8").strip()
        except OSError:
            return None

    @app.get(PATH, operation_id="dictation.status", tags=["dictation"],
             openapi_extra={"security": [{"bearer": [READ]}]}, response_model=DictationStatus, responses=errors)
    def status(request: Request, response: Response, p: Principal = principal):
        authorize(request, p, "recorder")
        response.headers["Cache-Control"] = "no-store"
        active = chosen()
        rows = [DictationModel(id=i, label=label, engine=engine, size_mb=size, installed=installed(file),
                               active=installed(file) and i == active)
                for i, label, engine, size, file in CATALOG]
        configured = transcriber.origin is not None
        if not configured:
            state, message = "not_set_up", "Dictation is not available on this box yet, because it has no speech engine running."
        else:  # the engine transcribes with its own model; the choice file does not gate it (MODEL_CHOICE)
            state, message = "ready", "Dictation is ready."
        return DictationStatus(state=state, message=message, engine_configured=configured,
                               active_model=next((r.id for r in rows if r.active), None), kit=KIT, models=rows,
                               model_choice=MODEL_CHOICE)

    @app.put(PATH + "/model", operation_id="dictation.choose_model", tags=["dictation"],
             openapi_extra={"security": [{"bearer": [WRITE]}]}, response_model=DictationStatus, responses=errors)
    def choose(request: Request, response: Response, body: ChooseModel, p: Principal = principal):
        authorize(request, p, "recorder")
        if not p.is_owner:
            raise app.state.identity.deny(p, "choose the dictation model", reason="owner_required", tell=True)
        row = next((r for r in CATALOG if r[0] == body.id), None)
        if row is None:
            raise ApiError(404, "not_found", "There is no such speech model")
        if not installed(row[4]):
            raise ApiError(409, "conflict", f"That model is not installed. Install it with the {KIT} from Market.",
                           reason="model_not_installed")
        atomic_write(choice, body.id)
        return status(request, response, p)

    @app.post(PATH + "/transcribe", operation_id="dictation.transcribe", tags=["dictation"],
              openapi_extra={"security": [{"bearer": [WRITE]}]}, response_model=Dictated, responses=errors)
    async def transcribe(request: Request, response: Response, body: Clip, p: Principal = principal,
                         idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key", min_length=1, max_length=200)] = None):
        ctx = ctx_of(request)
        if ctx is not None and not has_any(ctx.scopes, (WRITE,)):
            raise app.state.identity.deny(p, "dictate", reason="notes_access", tell=True)
        authorize(request, p, "recorder")
        notes = authorize(request, p, "notes") if body.save else None
        response.headers["Cache-Control"] = "no-store"
        # A retry with the same key after a lost reply returns the note already filed: no second note, no second run.
        note_key = "dictation:" + (idempotency_key or uuid4().hex)
        if body.save and idempotency_key:
            filed = records.read_revisions(records.path(notes, records.id_for_create(notes, p, note_key)))
            if filed and filed[0].author == p.id:
                response.headers["OneMind-Idempotent-Replay"] = "true"
                return Dictated(text=unquote(filed[0].body or ""), record_id=str(filed[0].id))
        name = f"dictation.{body.format}"
        try:
            audio = b64decode(body.audio, validate=True)
        except ValueError:
            raise ApiError(422, "conflict", "The clip is not valid base64", reason="invalid_audio") from None
        if not audio:
            raise ApiError(422, "conflict", "The clip is empty", reason="invalid_audio")
        if not is_audio(name, audio[:16]):
            raise ApiError(422, "conflict", "The clip is not a supported audio format", reason="invalid_audio")
        if transcriber.origin is None:
            raise ApiError(503, "unavailable", "Dictation is not set up on this box", reason="engine_unavailable")
        text = await run_in_threadpool(transcriber.transcript, name, BytesIO(audio))
        record_id = None
        if body.save and text:
            escaped = re.sub(r"([\\`*_{}\[\]()<>])", r"\\\1", text)
            quoted = "\n".join("> " + line for line in escaped.splitlines())[:65000]
            title = "Dictation " + gw.clock().strftime("%Y-%m-%d %H:%M")
            note, _ = records.change(notes, p, CreateRecordRequest(change="create", record=RecordInput(
                kind="note", title=title, body=quoted, tags=[TAG])), note_key)
            record_id = str(note.id)
        return Dictated(text=text, record_id=record_id)

    @app.get(PATH + "/history", operation_id="dictation.history", tags=["dictation"],
             openapi_extra={"security": [{"bearer": [READ]}]}, response_model=list[DictationEntry],
             responses={200: {"description": "Dictations, newest first",
                              "headers": {"Link": {"description": 'The next page: `<...?cursor=...>; rel="next"` (contract §12.1)',
                                                   "schema": {"type": "string"}}}},
                        **errors})
    def history(request: Request, response: Response, p: Principal = principal,
                limit: Annotated[int, Query(ge=1, le=200)] = 50,
                cursor: Annotated[str | None, Query(max_length=10)] = None):
        notes = authorize(request, p, "notes")
        response.headers["Cache-Control"] = "no-store"
        if cursor is not None and not cursor.isdigit():
            raise ApiError(422, "conflict", "bad cursor", reason="invalid_cursor")
        start = int(cursor or 0)
        everything = sorted(records.list(notes, p, "", "", tag=TAG), key=lambda r: r.created_at, reverse=True)
        rows = everything[start:start + limit]
        if start + limit < len(everything):
            response.headers["Link"] = f'<{request.url.path}?limit={limit}&cursor={start + limit}>; rel="next"'
        return [DictationEntry(id=str(r.id), created_at=r.created_at, text=unquote(r.body)) for r in rows]
