# SPDX-License-Identifier: Apache-2.0
"""Bounded, immutable attachments with the note's access rules."""

import unicodedata
from base64 import b64decode
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid5

from pydantic import AfterValidator, Field

from ...errors import ApiError
from ...jsonbody import JsonBody
from ..records import atomic_write

# Base64 and the JSON envelope must fit the gateway’s 256 KiB default body cap.
MAX_BYTES = 180 * 1024
MAX_ATTACHMENTS = 10
MAX_NAME = 255                     # letters kept; a longer name is cut before its ending
MAX_ENDING = 16
JOINERS = "\u200c\u200d"           # between two letters or signs they decide how these are drawn
JOINED = {"Lo", "Mn", "Mc", "So", "Sk"}   # letters of scripts without capitals, their marks, emoji and skin tones


def plain_name(raw: str) -> str:
    """The name a file is kept under: what a person reads in it stays, what they cannot see goes. No name is refused.

    Every kind of space becomes a normal one (a Mac writes U+202F before AM and PM). Control, direction and other
    invisible characters go, and with them a name that shows another ending than it has. A joiner stays only where it
    does its work, as in a family emoji or in Persian. The name is a label: the file itself stands under its own id."""
    kept: list[str] = []
    for i, ch in enumerate(raw):
        if ch in "/\\":
            kept.append("-")
        elif ch.isspace():
            kept.append(" ")
        elif ch in JOINERS:
            after = raw[i + 1:i + 2]
            if kept and after and unicodedata.category(kept[-1]) in JOINED and unicodedata.category(after) in JOINED:
                kept.append(ch)
        elif unicodedata.category(ch) not in ("Cc", "Cf", "Cs", "Co"):
            kept.append(ch)
    name = "".join(kept).strip()
    if not name.strip("."):
        return "File"
    if name.startswith(".") and not raw.startswith("."):   # nothing but the ending is left; .gitignore is a name
        name = "File" + name
    if len(name) > MAX_NAME:
        stem, dot, ending = name.rpartition(".")
        if not stem or len(ending) > MAX_ENDING:
            stem, dot, ending = name, "", ""
        name = stem[:MAX_NAME - len(dot + ending)].rstrip(" " + JOINERS) + dot + ending
    return name


class NoteUpload(JsonBody):
    name: Annotated[str, Field(max_length=1024, description=(
        "Any name. The answer has the name as kept: plain spaces, no invisible characters, - for a slash, 255 letters at most"
    )), AfterValidator(plain_name)]
    content_b64: str = Field(min_length=4, max_length=4 * ((MAX_BYTES + 2) // 3))


class NoteAttachment(JsonBody):
    id: UUID
    name: str
    size: int


class NoteAttachmentData(NoteAttachment):
    content_b64: str

    def metadata(self) -> NoteAttachment:
        return NoteAttachment(id=self.id, name=self.name, size=self.size)


def load_attachment(path: Path) -> NoteAttachmentData:
    try:
        return NoteAttachmentData.model_validate_json(path.read_bytes())
    except FileNotFoundError:
        raise ApiError(404, "not_found", "no such note attachment") from None


def save_attachment(folder: Path, note_id: UUID, key: str, upload: NoteUpload) -> tuple[NoteAttachment, bool]:
    try:
        content = b64decode(upload.content_b64, validate=True)
    except ValueError:
        raise ApiError(422, "conflict", "attachment content must be base64") from None
    if not 0 < len(content) <= MAX_BYTES:
        raise ApiError(422, "conflict", "attachment must contain 1 to 184320 bytes")
    file = NoteAttachmentData(id=uuid5(note_id, key), name=upload.name, size=len(content), content_b64=upload.content_b64)
    path = folder / f"{file.id}.json"
    if path.is_file():
        if load_attachment(path) != file:
            raise ApiError(409, "conflict", "idempotency key belongs to a different attachment")
        return file.metadata(), False
    if sum(1 for _ in folder.glob("*.json")) >= MAX_ATTACHMENTS:
        raise ApiError(409, "conflict", "this note already has ten attachments")
    atomic_write(path, file.model_dump_json())
    return file.metadata(), True
