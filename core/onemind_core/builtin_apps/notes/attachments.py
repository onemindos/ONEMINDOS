# SPDX-License-Identifier: Apache-2.0
"""Bounded, immutable attachments with the note's access rules."""

from base64 import b64decode
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid5

from pydantic import Field, StringConstraints

from ...errors import ApiError
from ...jsonbody import JsonBody
from ..records import atomic_write

# Base64 and the JSON envelope must fit the gateway’s 256 KiB default body cap.
MAX_BYTES = 180 * 1024
MAX_ATTACHMENTS = 10


class NoteUpload(JsonBody):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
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
    if upload.name in {".", ".."} or not upload.name.isprintable() or any(c in upload.name for c in "/\\"):
        raise ApiError(422, "conflict", "give a plain attachment name")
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
