# SPDX-License-Identifier: Apache-2.0
"""Gateway-only Shared file rename and Undo. Both operations use the Files writer lock."""

from __future__ import annotations

import errno
import hashlib
import hmac
import logging
import os
from collections.abc import Callable
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import JSON, Boolean, DateTime, Index, String, UniqueConstraint, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Mapped, Session, mapped_column

from ..auth import Principal
from ..ledger import Base, iso
from . import index as file_index
from . import paths
from .access import Root, is_person
from .errors import FilesError, conflict, denied, not_found
from .index import IndexRow
from .shares import file_identity
from .store import SCHEMA, aware, new_id

if TYPE_CHECKING:
    from .index import FileIndex, Seen
    from .service import FilesService

log = logging.getLogger("onemind.files.rename")
SHARED = Root("shared", None)
TTL = timedelta(minutes=5)


class RenameRow(Base):
    __tablename__ = "files_renames"
    __table_args__ = (
        UniqueConstraint("person_id", "request_key"),
        Index("ix_files_renames_pending", "id", sqlite_where=text("pending"), postgresql_where=text("pending")),
    )
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    person_id: Mapped[str] = mapped_column(String(200))
    request_key: Mapped[str] = mapped_column(String(200))
    body_digest: Mapped[str] = mapped_column(String(64))
    original: Mapped[dict] = mapped_column(JSON)
    observation: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    renamed: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    undo_key: Mapped[str | None] = mapped_column(String(200), nullable=True)
    undone: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Reserved, and the index does not yet say where the file is. It says nothing about the receipt.
    pending: Mapped[bool] = mapped_column(Boolean, default=True)


@SCHEMA.step(5, "Shared file rename and Undo receipts")
def _files_v5(conn) -> None:
    RenameRow.__table__.create(conn, checkfirst=True)


def _settle_shared(index: FileIndex, db: Session, space: int, seen: Seen) -> None:
    """After an interrupted rename or Undo, decide whose the index row at the old name is.

    Runs in the transaction of every Shared index update, before any path is matched; `seen` is that update's walk.
    Two things prove the file: the old name still has the change time from before the operation, or the new name
    has the one saved right after it. Inode, size and modified time can all come back on another file. Without
    proof the row is retired and its id noted on the operation, so no file at either name inherits its history.
    While the folder is absent or unreadable the operation stays pending: only that same proof can bring the row back.
    It stays pending too when the walk looked at the proven name and saw something else, or nothing: the rest of
    this update records what the walk saw, which would give the row to that other file or drop it for good.
    Nothing on disk changes and the operation stays unconfirmed."""
    for op in db.scalars(select(RenameRow).where(text("files_renames.pending")).order_by(RenameRow.id)).all():
        kind, noted = ("undo" if op.undo_key is not None else "rename"), op.observation or {}
        source, destination = (paths.split_path(op.original[k]) for k in ("path", "destination"))
        if kind == "undo":
            source, destination = destination, source
        before = (op.renamed if kind == "undo" else op.original)["identity"]
        after = noted["identity"] if noted.get("operation") == kind else None
        inode, source_path = f"{before[0]}:{before[1]}", paths.join(source)
        file_id = noted.get("detached") or noted.get("file_id")
        row = db.get(IndexRow, file_id) if file_id else index._live(db, SHARED.id, source_path)
        if row is None or row.ino != inode or (not row.deleted and row.path != source_path):
            op.pending = False
            continue
        detached = row.deleted

        def proven(st: os.stat_result | None, identity: list[int] | None, row: IndexRow = row) -> bool:
            return (st is not None and identity is not None and file_identity(st) == identity
                    and (st.st_size, st.st_mtime_ns) == (row.size, row.mtime_ns))

        found, judged = None, True
        try:
            with paths.dir_at(space, source[:-1]) as parent:  # both names are in this folder
                for parts, identity in ((source, before), (destination, after)):
                    st = _look(parent, parts[-1])
                    if found is None and proven(st, identity):
                        found = parts, st
        except (FilesError, OSError) as exc:
            at_source = seen.get(source_path)
            judged = False
            if not isinstance(exc, FilesError) or exc.status != 404:
                if at_source is not None and proven(at_source[1], before):
                    continue
            elif not detached and at_source is None and not any(
                    file_index._ino(st) == inode and not proven(st, after) for _, st, _ in seen.values()):
                # The walk may retire this row in the same transaction. Pin its ID before it does.
                op.observation = {**noted, "file_id": row.file_id}
                continue
            found = None
        if found is not None and seen.covers(found[0]):
            walked = seen.get(paths.join(found[0]))
            if walked is None or file_identity(walked[1]) != file_identity(found[1]):
                found, judged = None, False
        if found is None:
            if noted.get("detached") != row.file_id:
                op.observation = {**noted, "detached": row.file_id}
            if not detached:
                index._tombstone(db, row)
        elif detached:
            index.restore_row(db, space, row, *found)
        elif found[0] == destination:
            index.record_shared_rename(db, space, source, *found)
        op.pending = not judged


def _look(parent: int, name: str) -> os.stat_result | None:
    try:
        return paths.lstat_at(parent, name)
    except FilesError as exc:
        if exc.status != 404:
            raise
        return None


file_index._SETTLE_SHARED = _settle_shared


def _stale() -> FilesError:
    return FilesError(409, "stale_precondition", "the selected file or its folder has changed")


def _unconfirmed() -> FilesError:
    return FilesError(503, "unavailable", "the rename result could not be confirmed; refresh Files before trying again",
                      reason="rename_unconfirmed")


def _folder(fd: int) -> list[int]:
    st = os.fstat(fd)
    return [st.st_dev, st.st_ino]


@contextmanager
def _without_db_parameters():
    try:
        yield
    except SQLAlchemyError:
        # SQL exceptions include bound parameters by default, including internal identities.
        raise _unconfirmed() from None


class SharedRenames:
    def __init__(self, files: FilesService):
        self.files = files
        self.db = files.repo.db

    def _authorize(self, p: Principal, root: str, path: str):
        if not is_person(p) or root != SHARED.id:
            raise denied("immediate rename is for a person with write access to Shared", "rename_scope")
        role = self.files.shares.current_role(p.id)
        if role is None:
            raise denied("this person no longer has access", "role")
        current = Principal(id=p.id, kind="person", role=role)
        target = self.files.target(current, root, path, "entry")
        if not target.parts:
            raise conflict("select a regular file", "not_a_file")
        return target

    def _mac(self, operation: str, p: Principal, fields: list) -> str:
        from .service import canonical

        key = self.files.index._key(SHARED.id).key
        body = canonical([operation, p.kind, p.id, SHARED.id, *fields]).encode()
        return hmac.digest(bytes.fromhex(key), body, "sha256").hex()

    def precondition(self, p: Principal, root: str, path: str) -> str:
        """Issue at selection/read time. A mutation must carry this exact observed identity."""
        with _without_db_parameters(), self.files._lock:
            target = self._authorize(p, root, path)
            with self.files._space(SHARED) as space, paths.dir_at(space, target.parts[:-1]) as parent:
                st = paths.lstat_at(parent, target.parts[-1])
                if paths.kind_of(st) != "file":
                    raise conflict("select a regular file", "not_a_file")
                expires = int((self.files.clock() + TTL).timestamp())
                mac = self._mac("rename-source", p, [target.path, _folder(parent), file_identity(st), expires])
                return f"{expires}.{mac}"

    def _validate_selection(self, p: Principal, token: str, original: dict) -> None:
        raw_expiry, _, supplied = token.partition(".")
        if len(raw_expiry) > 12 or not raw_expiry.isascii() or not raw_expiry.isdecimal():
            raise _stale()
        expires = int(raw_expiry)
        if self.files.clock().timestamp() >= expires or len(supplied) != 64 or not supplied.isascii():
            raise _stale()
        expected = self._mac("rename-source", p, [original["path"], original["folder"], original["identity"], expires])
        if not hmac.compare_digest(supplied, expected):
            raise _stale()

    def _receipt(self, p: Principal, row: RenameRow) -> str:
        mac = self._mac("rename-undo", p, [row.id, row.request_key, row.original, row.renamed, iso(aware(row.expires_at))])
        return f"{row.id}.{mac}"

    def _result(self, p: Principal, row: RenameRow) -> dict:
        if row.renamed is None:
            raise _unconfirmed()
        result = {"entry": row.renamed["entry"], "operation_id": row.id}
        if row.undo_key is None and self.files.clock() < aware(row.expires_at):
            result.update(undo_receipt=self._receipt(p, row), undo_expires_at=iso(aware(row.expires_at)))
        return result

    @contextmanager
    def _opened(self, parts: tuple[str, ...]):
        with self.files._space(SHARED) as space, paths.dir_at(space, parts[:-1]) as parent:
            fd, st = paths.open_file_at(parent, parts[-1])
            try:
                if st.st_dev != os.fstat(parent).st_dev or st.st_dev != os.fstat(space).st_dev:
                    raise conflict("the file is on a different mount", "rename_scope")
                yield space, parent, fd, st
            finally:
                os.close(fd)

    def _write(self, row_id: str, p: Principal, *, space: int, parent: int, fd: int, st: os.stat_result,
               source: tuple[str, ...], destination: tuple[str, ...], reserve: Callable[[Session], None],
               undo: bool = False) -> RenameRow:
        # The operation is reserved before the syscall, under the index lock: an index update in between
        # would settle it too early. An ambiguous failure keeps that
        # evidence and blocks replay. Only a known refusal can clear the reservation.
        src, dst = source[-1], destination[-1]
        with self.files.index.shared_rename():
            with self.db.session.begin() as db:
                reserve(db)
            try:
                if not paths.untouched(st, paths.lstat_at(parent, src)):
                    raise _stale()
                paths.rename_noreplace(parent, src, dst)
            except (FileExistsError, FilesError) as exc:
                self._refused(row_id, undo)
                if isinstance(exc, FilesError):
                    raise
                raise conflict("something with that name already exists", "exists") from None
            except OSError as exc:
                if exc.errno in {errno.ENOSYS, errno.EOPNOTSUPP, errno.EINVAL, errno.EXDEV}:
                    self._refused(row_id, undo)
                    raise FilesError(503, "unavailable", "this storage does not support safe rename",
                                     reason="rename_unsupported") from None
                log.error("Shared rename %s could not confirm the kernel outcome", row_id)
                raise _unconfirmed() from None
            try:
                after = paths.lstat_at(parent, dst)
                if paths.stamp(after) != paths.stamp(st) or not paths.untouched(after, os.fstat(fd)):
                    raise _unconfirmed()
                with self.db.session.begin() as db:
                    db.get(RenameRow, row_id).observation = {
                        "operation": "undo" if undo else "rename", "identity": file_identity(after),
                    }
                os.fsync(parent)
                with self.db.session.begin() as db:
                    row = db.get(RenameRow, row_id)
                    file_id = self.files.index.record_shared_rename(db, space, source, destination, after)
                    entry = self.files._entry(dst, destination[:-1], after) | {"root": SHARED.id, "id": file_id}
                    if undo:
                        row.undone = {"entry": entry, "operation_id": row_id}
                    else:
                        row.renamed = {"entry": entry, "identity": file_identity(after)}
                        row.expires_at = self.files.clock() + TTL
                    row.pending = False
            except Exception:
                log.error("Shared rename %s could not confirm the durable result", row_id)
                raise _unconfirmed() from None
        self.files.event("rename.undone" if undo else "rename.completed", p,
                         {"root": SHARED.id, "operation_id": row_id})
        return row

    def _refused(self, row_id: str, undo: bool) -> None:
        with self.db.session.begin() as db:
            row = db.get(RenameRow, row_id)
            row.pending = False
            if undo:
                row.undo_key = None
            else:
                row.renamed = {"refused": True}

    def rename(self, p: Principal, root: str, path: str, name: str, selection: str, key: str) -> dict:
        from .service import canonical

        name = paths.validate_name(name)
        with _without_db_parameters(), self.files._lock:
            target = self._authorize(p, root, path)
            source = target.parts
            destination = (*source[:-1], name)
            paths.split_path(paths.join(destination))
            digest = hashlib.sha256(canonical([target.path, name, selection]).encode()).hexdigest()
            with self.db.session() as db:
                existing = db.scalars(select(RenameRow).where(RenameRow.person_id == p.id,
                                                              RenameRow.request_key == key)).first()
            if existing is not None:
                if existing.body_digest != digest:
                    raise conflict("this request key names a different rename", "idempotency_mismatch")
                if existing.renamed and "refused" in existing.renamed:
                    raise conflict("this rename was refused; refresh Files to start another", "rename_refused")
                return self._result(p, existing)
            with self._opened(source) as (space, parent, fd, st):
                original = {"path": target.path, "destination": paths.join(destination),
                            "folder": _folder(parent), "identity": file_identity(st)}
                self._validate_selection(p, selection, original)
                # A save may have replaced this file before it was selected, with its index update still to come.
                # Do that update now, as any read of this path would, so the row that moves is this file's own.
                self.files.index.reconcile(space, SHARED.id, source, depth=0, hash_max=0)
                row_id = new_id("frn")
                reserved = RenameRow(id=row_id, person_id=p.id, request_key=key, body_digest=digest,
                                     original=original, expires_at=self.files.clock() + TTL)
                row = self._write(row_id, p, space=space, parent=parent, fd=fd, st=st,
                                  source=source, destination=destination, reserve=lambda db: db.add(reserved))
                return self._result(p, row)

    def undo(self, p: Principal, receipt: str, key: str) -> dict:
        row_id, _, signature = receipt.partition(".")
        if not is_person(p) or not row_id.startswith("frn_") or len(signature) != 64 or not receipt.isascii():
            raise not_found("no such Undo receipt")
        with _without_db_parameters(), self.files._lock:
            with self.db.session() as db:
                row = db.get(RenameRow, row_id)
            if (row is None or p.id != row.person_id or not row.renamed or "refused" in row.renamed
                    or not hmac.compare_digest(receipt, self._receipt(p, row))):
                raise not_found("no such Undo receipt")
            source = self._authorize(p, SHARED.id, row.renamed["entry"]["path"]).parts
            if row.undo_key is not None:
                if row.undo_key != key:
                    raise conflict("this receipt has already been used", "undo_used")
                if row.undone is None:
                    raise _unconfirmed()
                return row.undone
            if self.files.clock() >= aware(row.expires_at):
                raise FilesError(410, "expired", "the Undo receipt has expired", reason="undo_expired")
            destination = paths.split_path(row.original["path"])
            with self._opened(source) as (space, parent, fd, st):
                if (source[:-1] != destination[:-1] or row.original["folder"] != _folder(parent)
                        or row.renamed["identity"] != file_identity(st)):
                    raise _stale()

                def reserve(db: Session) -> None:
                    reserved = db.get(RenameRow, row_id)
                    reserved.undo_key, reserved.pending = key, True

                result = self._write(row_id, p, space=space, parent=parent, fd=fd, st=st,
                                     source=source, destination=destination, reserve=reserve, undo=True)
                return result.undone
