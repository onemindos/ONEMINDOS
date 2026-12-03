# SPDX-License-Identifier: Apache-2.0
"""Push-to-talk (I15): speech in, text out. The gateway never acts on what was said.

The dashboard records up to 15 s, posts it here, and gets the words back. It then resolves them
against the command palette it already shows, so a spoken line can only do what a typed one can:
open a screen, or file a request that waits in Approvals. Nothing here approves, and the audio
is held in memory for the one transcription and never written to disk.
"""

from base64 import b64decode
from binascii import Error as Base64Error
from io import BytesIO
import re
from typing import Annotated

from fastapi import Depends, FastAPI, Header, Request
from pydantic import Field, StringConstraints

from ..auth import Principal
from ..builtin_apps.recorder.whisper import Transcriber
from ..context import Gateway
from ..errors import ApiError, error_responses
from ..identity.scopes import register_route_scope
from ..jsonbody import JsonBody

ORDER = 139  # after the recorder router (138), whose Whisper client this shares
PATH = "/v1/voice/command"
MAX_AUDIO_BYTES = 2 * 1024 * 1024  # 15 s of speech is well under 200 KiB
MAX_PROMPT_CHARS = 600  # Whisper reads only the last ~224 tokens of a prompt
MAX_TEXT_CHARS = 300

register_route_scope("POST", PATH, ("actions:request",))

# Contract §12.1: every unsafe route takes the header. Transcribing keeps nothing, so a retry just transcribes again.
Key = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=200)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class VoiceCommandRequest(JsonBody):
    audio_base64: str = Field(min_length=8, max_length=MAX_AUDIO_BYTES * 4 // 3 + 8)
    # The titles the palette shows now, so Whisper hears "Nextcloud" and not "next cloud".
    labels: list[Label] = Field(default_factory=list, max_length=200)


class VoiceCommandResponse(JsonBody):
    text: str


def audio_name(head: bytes) -> str | None:
    """A file name Whisper can convert, chosen from the bytes (never from the client)."""
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "voice.webm"
    if head.startswith(b"OggS"):
        return "voice.ogg"
    if head.startswith(b"RIFF") and head[8:12] == b"WAVE":
        return "voice.wav"
    if head[4:8] == b"ftyp":
        return "voice.m4a"
    return None


def build_prompt(labels: list[str]) -> str:
    seen: dict[str, None] = {}
    for label in labels:
        seen[re.sub(r"[\x00-\x1f\x7f]+", " ", label)] = None
    return ("OneMind commands: " + ", ".join(seen))[:MAX_PROMPT_CHARS]


def register(app: FastAPI, gw: Gateway):
    errors = error_responses(401, 403, 413, 422, 429, 503)

    @app.post(PATH, operation_id="voice.command", tags=["voice"], response_model=VoiceCommandResponse,
              openapi_extra={"security": [{"bearer": ["actions:request"]}]}, responses=errors)
    def transcribe_command(body: VoiceCommandRequest, request: Request, idempotency_key: Key,
                           p: Principal = Depends(gw.principal)):
        if p.kind != "person":
            raise app.state.identity.deny(p, "use push-to-talk", reason="person_only", tell=True)
        try:
            audio = b64decode(body.audio_base64, validate=True)
        except (Base64Error, ValueError):
            raise ApiError(422, "conflict", "The audio is not valid base64", reason="invalid_audio") from None
        if len(audio) > MAX_AUDIO_BYTES:
            raise ApiError(413, "payload_too_large", "A spoken command is at most 2 MiB")
        name = audio_name(audio[:16])
        if name is None:
            raise ApiError(422, "conflict", "The recording does not have a supported audio format", reason="invalid_audio")
        transcriber: Transcriber = request.app.state.recorder_transcriber
        # BytesIO only: the clip is never written to disk, and is dropped when this call returns.
        text = transcriber.transcript(name, BytesIO(audio), build_prompt(body.labels))
        return VoiceCommandResponse(text=" ".join(text.split())[:MAX_TEXT_CHARS])
