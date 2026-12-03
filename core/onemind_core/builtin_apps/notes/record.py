# SPDX-License-Identifier: Apache-2.0
"""Store the current note as Markdown with a portable front matter revision log."""

import json

from ..records import BuiltinRecord

STORAGE_SUFFIX = ".md"
FRONT_MATTER = "---\n"


def encode_revisions(rows: list[BuiltinRecord]) -> str:
    previous = [row.model_dump(mode="json") for row in rows[:-1]]
    current = rows[-1].model_dump(mode="json", exclude={"body"})
    metadata = json.dumps({"format": "onemind.note/v1", "record": current, "history": previous}, ensure_ascii=False)
    return FRONT_MATTER + metadata + "\n" + FRONT_MATTER + rows[-1].body


def decode_revisions(source: str) -> list[BuiltinRecord]:
    if not source.startswith(FRONT_MATTER):
        raise ValueError("note front matter is missing")
    header, separator, body = source[len(FRONT_MATTER):].partition("\n" + FRONT_MATTER)
    if not separator:
        raise ValueError("note front matter is incomplete")
    metadata = json.loads(header)
    if metadata["format"] != "onemind.note/v1":
        raise ValueError("unsupported note file format")
    return [BuiltinRecord.model_validate(row) for row in [*metadata["history"], {**metadata["record"], "body": body}]]
