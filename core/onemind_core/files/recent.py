# SPDX-License-Identifier: Apache-2.0
"""A bounded newest-first view of changes in the existing sync index."""

import base64
import binascii
import hashlib
import hmac
import json
from datetime import datetime
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import Index, and_, literal_column, select, tuple_
from sqlalchemy.schema import CreateIndex

from ..auth import Principal
from ..ledger import iso, utc
from .errors import FilesError
from .index import FileIndex, IndexRootRow, IndexRow
from .visibility import SYSTEM_PATH_PATTERN

_LIVE_FILE = and_(IndexRow.deleted.is_(False), IndexRow.type == literal_column("'file'"))
_RECENT = Index("ix_files_index_recent", IndexRow.root, IndexRow.changed_at.desc(), IndexRow.file_id.desc(),
                sqlite_where=_LIVE_FILE, postgresql_where=_LIVE_FILE)


class File(BaseModel):
    id: str
    parent_id: str | None
    root: str
    path: str
    name: str
    type: Literal["file"]
    size: int
    mtime: str
    changed_at: str


def ensure_index(index: FileIndex) -> None:
    # An index changes no row format. Older gateways can keep using the same database and sync feed.
    with index.db.engine.begin() as connection:
        connection.execute(CreateIndex(_RECENT, if_not_exists=True))


def _tag(roots: list[IndexRootRow], p: Principal, data: bytes) -> bytes:
    key = hashlib.sha256(b"onemind-files-recent\0" + b"".join(bytes.fromhex(row.key) for row in roots)).digest()
    scope = json.dumps([p.kind, p.id, [row.root for row in roots]], separators=(",", ":")).encode()
    return hmac.digest(key, scope + b"\0" + data, "sha256")[:16]


def _cursor(roots: list[IndexRootRow], p: Principal, row: IndexRow) -> str:
    data = json.dumps([iso(row.changed_at), row.file_id], separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(_tag(roots, p, data) + data).decode().rstrip("=")


def _position(roots: list[IndexRootRow], p: Principal, cursor: str) -> tuple[datetime, str]:
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4))
        tag, data = raw[:16], raw[16:]
        if not roots or not hmac.compare_digest(tag, _tag(roots, p, data)):
            raise ValueError("wrong scope")
        # The first local preview included a cutoff. Accept its signed cursor and keep only its position.
        changed, file_id = json.loads(data)[-2:]
        return datetime.fromisoformat(changed), file_id
    except (ValueError, TypeError, binascii.Error):
        raise FilesError(422, "conflict", "invalid recent files cursor", reason="invalid_cursor") from None


def page(index: FileIndex, p: Principal, root_ids: list[str], limit: int,
         cursor: str | None) -> tuple[list[dict], str | None]:
    with index.db.session() as session:
        roots = list(session.scalars(select(IndexRootRow).where(IndexRootRow.root.in_(root_ids)).order_by(IndexRootRow.root)))
        before = _position(roots, p, cursor) if cursor is not None else None
        candidates: list[IndexRow] = []
        for root in roots:
            query = select(IndexRow).where(IndexRow.root == root.root, _LIVE_FILE,
                                           ~IndexRow.path.regexp_match(SYSTEM_PATH_PATTERN))
            if before is not None:
                query = query.where(tuple_(IndexRow.changed_at, IndexRow.file_id) < before)
            query = query.order_by(IndexRow.changed_at.desc(), IndexRow.file_id.desc()).limit(limit + 1)
            candidates.extend(session.scalars(query))
        newest = sorted(candidates, key=lambda row: (utc(row.changed_at), row.file_id), reverse=True)
        rows = newest[:limit]
        files = [dict(index.change_json(row), root=row.root, changed_at=iso(row.changed_at)) for row in rows]
        return files, _cursor(roots, p, rows[-1]) if len(newest) > limit else None
